"""
PLC通信服务模块 - HTTP代理版（智能IP发现）+ 汇川H5U Modbus TCP 信号控制器
自动发现PC代理服务地址，无需手动配置IP；
H5U 侧采用"单写者"信号控制器: 所有 D 寄存器写入只经 _commit_worker 一个线程,
带防抖确认/写前读避冗余/写后读回校验/周期对账补写, 根治信号卡死在 1 或 0。
"""
import json
import queue
import urllib.request
import logging
import threading
import time
import socket
import subprocess
from typing import Optional, List, Tuple
from dataclasses import dataclass, field

from ..config import (
    PLC_ENABLED, PLC_MODBUS_IP, PLC_MODBUS_PORT, PLC_MODBUS_UNIT,
    PLC_REG_SMOKING, PLC_REG_FIRE, PLC_REG_TOOL_BACK,
    PLC_DEBOUNCE_ON_FRAMES, PLC_DEBOUNCE_OFF_FRAMES,
    PLC_WRITE_RETRIES, PLC_SYNC_INTERVAL,
    PLC_MAINTAIN_INTERVAL, PLC_SIGNAL_STALE_TIMEOUT,
)

logger = logging.getLogger(__name__)
# 让 [PLC-Sig] 信号读写/看门狗/重试日志在 INFO 级也可见(journalctl), 便于现场核实时时 1/0 行为;
# 无 handler 时 Python 仅经 lastResort 输出 WARNING+, 关键写回确认(INFO)会被吞。
if not logger.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))
    logger.addHandler(_h)
    logger.setLevel(logging.INFO)
    logger.propagate = False

@dataclass
class PLCConfig:
    """PLC配置"""
    enabled: bool = PLC_ENABLED
    # 多个可能的代理地址（按优先级排序）
    proxy_hosts: List[str] = field(default_factory=lambda: [
        "192.168.10.102",  # PC WLAN (优先)
        "192.168.10.33",   # PC 以太网
        "192.168.10.107",  # 备用地址
    ])
    proxy_port: int = 5000
    db_number: int = 18
    # 汇川H5U Modbus TCP 直写 (与板子同子网, 无需PC代理)
    modbus_enabled: bool = True
    modbus_ip: str = PLC_MODBUS_IP
    modbus_port: int = PLC_MODBUS_PORT
    modbus_unit: int = PLC_MODBUS_UNIT
    # 信号控制器参数 (防抖/重试/对账, 含义见 config.py)
    debounce_on: int = PLC_DEBOUNCE_ON_FRAMES
    debounce_off: int = PLC_DEBOUNCE_OFF_FRAMES
    write_retries: int = PLC_WRITE_RETRIES
    sync_interval: float = PLC_SYNC_INTERVAL
    maintain_interval: float = PLC_MAINTAIN_INTERVAL
    stale_timeout: float = PLC_SIGNAL_STALE_TIMEOUT
    # 自动发现配置
    auto_discover: bool = True
    discover_timeout: float = 2.0  # 探测超时（秒）
    cache_valid_time: float = 300.0  # 缓存有效期（秒）
    # ARP扫描网段（自动扫描整个子网）
    scan_subnet: bool = True
    subnet_prefix: str = "192.168.10"  # 子网前缀
    scan_start: int = 1  # 扫描起始IP
    scan_end: int = 254  # 扫描结束IP
    
    @property
    def proxy_url(self) -> str:
        """获取当前可用的代理URL"""
        return f"http://{self._active_host}:{self.proxy_port}" if hasattr(self, '_active_host') and self._active_host else ""
    
    def get_all_possible_urls(self) -> List[str]:
        """获取所有可能的代理URL"""
        return [f"http://{host}:{self.proxy_port}" for host in self.proxy_hosts]

# 告警类型对应的偏移量
ALARM_OFFSETS = {
    1: 0,   # 火焰 → DBW0
    2: 2,   # 跌倒 → DBW2
    3: 4,   # 吸烟 → DBW4
    4: 6,   # 安全着装 → DBW6
    5: 8,   # 工具超时 → DBW8
}

# 汇川H5U: 信号名 → D寄存器 (0基址, 对应PLC用户变量表)
# smoking=吸烟检测 D680; fire=着火检测 D681(flame/smoke共用); tool_back=工具归位 D682(在区域=1报警)
SIGNAL_REGS = {
    'smoking': PLC_REG_SMOKING,
    'fire': PLC_REG_FIRE,
    'tool_back': PLC_REG_TOOL_BACK,
}

# 旧 alarm_type → 信号名 (send_alarm 兼容入口; 1=火灾 3=吸烟 5=工具)
ALARM_TYPE_TO_SIGNAL = {1: 'fire', 3: 'smoking', 5: 'tool_back'}

# 保留: 旧PC代理路径的字节偏移量 (仅 legacy proxy 使用)
ALARM_TO_DREG = {
    1: PLC_REG_FIRE,
    3: PLC_REG_SMOKING,
}

class PLCService:
    """PLC通信服务 - HTTP代理版（智能IP发现）"""

    _instance = None
    _lock = threading.Lock()

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self, config: Optional[PLCConfig] = None):
        if hasattr(self, '_initialized') and self._initialized:
            return
        
        self.config = config or PLCConfig()
        self._initialized = True
        
        # 当前活跃的代理地址
        self._active_host: Optional[str] = None
        self._last_discovery_time: float = 0
        self._discovery_lock = threading.Lock()
        
        # 启动后台发现线程
        self._discovery_thread: Optional[threading.Thread] = None
        self._stop_discovery = False
        
        # ---- H5U 信号控制器状态 (单写者模型): 每信号独立防抖状态机 ----
        # confirmed=已确认状态(寄存器期望值); pending/pending_n=防抖计数; last_written=最近一次读回校验成功的值(None=未同步)
        self._sig_lock = threading.Lock()
        self._signals = {
            name: {'confirmed': False, 'pending': None, 'pending_n': 0,
                   'last_written': None, 'last_feed': 0.0}
            for name in SIGNAL_REGS
        }
        self._commit_q: "queue.Queue" = queue.Queue()  # 写提交队列: 检测线程只入队, IO 全在写线程
        self._queued = set()  # 已在队列中的信号名: 去重, 避免链路故障时重试项堆积
        
        if self.config.modbus_enabled:
            threading.Thread(target=self._commit_worker, daemon=True,
                             name="plc-commit").start()
            threading.Thread(target=self._signal_sync_loop, daemon=True,
                             name="plc-sync").start()
            threading.Thread(target=self._signal_maintain_loop, daemon=True,
                             name="plc-maintain").start()
            logger.info(f"PLC信号控制器已启动: {SIGNAL_REGS} @ {self.config.modbus_ip}:{self.config.modbus_port} "
                        f"(防抖on={self.config.debounce_on}/off={self.config.debounce_off}, "
                        f"看门狗停摆={self.config.stale_timeout}s, 维护={self.config.maintain_interval}s)")
        
        if self.config.auto_discover:
            self._start_discovery_thread()
            # 立即执行一次发现
            threading.Thread(target=self._discover_proxy, daemon=True).start()
            logger.info("PLC自动发现已启动")

    def init_app(self, config: PLCConfig):
        self.config = config
        logger.info(f"PLC配置: enabled={config.enabled}, auto_discover={config.auto_discover}")
        if config.auto_discover:
            # 立即执行一次发现
            self._discover_proxy()

    def _start_discovery_thread(self):
        """启动后台发现线程"""
        if self._discovery_thread and self._discovery_thread.is_alive():
            return
        
        self._stop_discovery = False
        self._discovery_thread = threading.Thread(target=self._discovery_loop, daemon=True)
        self._discovery_thread.start()
        logger.info("启动代理IP自动发现线程")

    def _discovery_loop(self):
        """后台发现循环"""
        while not self._stop_discovery:
            try:
                # 每30秒检查一次
                time.sleep(30)
                
                # 如果没有活跃地址或缓存过期，重新发现
                if (not self._active_host or 
                    time.time() - self._last_discovery_time > self.config.cache_valid_time):
                    self._discover_proxy()
                else:
                    # 验证当前地址是否仍然可用
                    if not self._check_proxy_available(self._active_host):
                        logger.warning(f"代理地址 {self._active_host} 不可用，重新发现...")
                        self._discover_proxy()
                        
            except Exception as e:
                logger.error(f"代理发现循环错误: {e}")

    def _discover_proxy(self) -> Optional[str]:
        """
        自动发现可用的代理地址
        返回第一个可用的代理地址
        """
        with self._discovery_lock:
            logger.info("开始自动发现代理地址...")
            
            # 1. 先检查预设列表
            for host in self.config.proxy_hosts:
                if self._check_proxy_available(host):
                    self._active_host = host
                    self._last_discovery_time = time.time()
                    logger.info(f"发现可用代理（预设列表）: {host}:{self.config.proxy_port}")
                    return host
            
            # 2. 预设列表都失败，扫描ARP缓存
            arp_hosts = self._scan_arp_cache()
            if arp_hosts:
                logger.info(f"从ARP缓存发现 {len(arp_hosts)} 个IP，开始探测...")
                for host in arp_hosts:
                    if self._check_proxy_available(host):
                        self._active_host = host
                        self._last_discovery_time = time.time()
                        logger.info(f"发现可用代理（ARP缓存）: {host}:{self.config.proxy_port}")
                        return host
            
            # 3. 扫描整个子网
            if self.config.scan_subnet:
                logger.info("ARP缓存未找到，开始扫描子网...")
                subnet_hosts = self._scan_subnet()
                for host in subnet_hosts:
                    if self._check_proxy_available(host):
                        self._active_host = host
                        self._last_discovery_time = time.time()
                        logger.info(f"发现可用代理（子网扫描）: {host}:{self.config.proxy_port}")
                        return host
            
            logger.warning("未找到可用的代理地址")
            self._active_host = None
            return None

    def _check_proxy_available(self, host: str) -> bool:
        """
        检查代理地址是否可用
        """
        try:
            url = f"http://{host}:{self.config.proxy_port}/plc/status"
            req = urllib.request.Request(url)
            with urllib.request.urlopen(req, timeout=self.config.discover_timeout) as response:
                if response.status == 200:
                    result = json.loads(response.read().decode('utf-8'))
                    return result.get('connected', False)
        except Exception as e:
            logger.debug(f"代理 {host} 不可用: {e}")
        return False

    def _scan_arp_cache(self) -> List[str]:
        """
        从ARP缓存中获取同一子网的IP列表
        """
        hosts = []
        try:
            # 读取 /proc/net/arp 或使用 arp 命令
            result = subprocess.run(['arp', '-n'], capture_output=True, text=True, timeout=5)
            for line in result.stdout.split('\n'):
                # 提取IP地址
                parts = line.split()
                if parts and '.' in parts[0] and parts[0].startswith(self.config.subnet_prefix):
                    hosts.append(parts[0])
        except Exception as e:
            logger.debug(f"ARP缓存扫描失败: {e}")
        return hosts

    def _scan_subnet(self) -> List[str]:
        """
        扫描整个子网，使用多线程并发探测
        返回可能运行代理的IP列表
        """
        hosts = []
        prefix = self.config.subnet_prefix
        
        # 使用并发快速扫描
        import concurrent.futures
        
        def check_port(ip):
            """快速检查端口是否开放"""
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(0.5)
                result = sock.connect_ex((ip, self.config.proxy_port))
                sock.close()
                if result == 0:
                    return ip
            except:
                pass
            return None
        
        # 并发扫描
        with concurrent.futures.ThreadPoolExecutor(max_workers=50) as executor:
            futures = []
            for i in range(self.config.scan_start, self.config.scan_end + 1):
                ip = f"{prefix}.{i}"
                futures.append(executor.submit(check_port, ip))
            
            for future in concurrent.futures.as_completed(futures):
                result = future.result()
                if result:
                    hosts.append(result)
        
        logger.info(f"子网扫描完成，发现 {len(hosts)} 个开放{self.config.proxy_port}端口的IP: {hosts}")
        return hosts

    def _get_working_proxy_url(self) -> Optional[str]:
        """
        获取一个可用的代理URL
        如果当前地址不可用，自动尝试其他地址
        """
        # 如果有活跃地址且缓存有效，直接使用
        if (self._active_host and 
            time.time() - self._last_discovery_time < self.config.cache_valid_time):
            return f"http://{self._active_host}:{self.config.proxy_port}"
        
        # 否则重新发现
        if self._discover_proxy():
            return f"http://{self._active_host}:{self.config.proxy_port}"
        
        return None

    def send_alarm(self, alarm_type: int, alarm_value: int = 1) -> bool:
        """
        发送告警到PLC
        alarm_type: 1=火焰, 2=跌倒, 3=吸烟, 4=安全着装, 5=工具超时
        alarm_value: 1=触发报警, 0=停止报警
        """
        if not self.config.enabled:
            logger.debug("PLC通信未启用")
            return False

        # 汇川H5U: 火焰/吸烟/工具走信号控制器即时提交; 其余类型回落PC代理
        if self.config.modbus_enabled and alarm_type in ALARM_TYPE_TO_SIGNAL:
            return self.set_signal(ALARM_TYPE_TO_SIGNAL[alarm_type], alarm_value != 0, sync=True)

        proxy_url = self._get_working_proxy_url()
        if not proxy_url:
            logger.error("无可用的代理地址")
            return False

        try:
            data = json.dumps({
                "alarm_type": alarm_type,
                "alarm_value": alarm_value
            }).encode('utf-8')

            req = urllib.request.Request(
                f"{proxy_url}/plc/alarm",
                data=data,
                headers={'Content-Type': 'application/json'}
            )

            with urllib.request.urlopen(req, timeout=5) as response:
                result = json.loads(response.read().decode('utf-8'))
                if result.get('success'):
                    logger.info(f"PLC告警发送成功: 类型={alarm_type}, 值={alarm_value}")
                    return True
                else:
                    logger.error(f"PLC告警发送失败: {result.get('error')}")
                    return False

        except Exception as e:
            logger.error(f"PLC通信错误: {e}")
            # 标记当前地址可能失效
            self._last_discovery_time = 0
            return False

    def stop_alarm(self, alarm_type: int) -> bool:
        """停止告警"""
        return self.send_alarm(alarm_type, 0)

    # ==================== 汇川 H5U Modbus TCP 直写 ====================
    def _modbus_write_register(self, reg: int, value: int) -> bool:
        """Modbus TCP FC06 写单个保持寄存器 (0基址)"""
        try:
            with socket.create_connection(
                    (self.config.modbus_ip, self.config.modbus_port), timeout=2) as s:
                self._mb_tid = (getattr(self, '_mb_tid', 0) + 1) & 0xFFFF
                pdu = bytes([self.config.modbus_unit, 0x06]) \
                    + reg.to_bytes(2, 'big') + (value & 0xFFFF).to_bytes(2, 'big')
                adu = self._mb_tid.to_bytes(2, 'big') + b'\x00\x00' \
                    + len(pdu).to_bytes(2, 'big') + pdu
                s.sendall(adu)
                resp = s.recv(256)
                if len(resp) >= 12 and resp[7] == 0x06:
                    return True
                logger.error(f"Modbus写响应异常: {resp.hex()}")
                return False
        except Exception as e:
            logger.error(f"Modbus写失败 reg={reg}: {e}")
            return False

    def _modbus_read_register(self, reg: int):
        """Modbus TCP FC03 读单个保持寄存器, 失败返回 None"""
        try:
            with socket.create_connection(
                    (self.config.modbus_ip, self.config.modbus_port), timeout=2) as s:
                self._mb_tid = (getattr(self, '_mb_tid', 0) + 1) & 0xFFFF
                pdu = bytes([self.config.modbus_unit, 0x03]) \
                    + reg.to_bytes(2, 'big') + (1).to_bytes(2, 'big')
                adu = self._mb_tid.to_bytes(2, 'big') + b'\x00\x00' \
                    + len(pdu).to_bytes(2, 'big') + pdu
                s.sendall(adu)
                resp = s.recv(256)
                if len(resp) >= 11 and resp[7] == 0x03:
                    return int.from_bytes(resp[9:11], 'big')
                return None
        except Exception as e:
            logger.error(f"Modbus读失败 reg={reg}: {e}")
            return None

    def _modbus_send_alarm(self, alarm_type: int, alarm_value: int) -> bool:
        """写汇川 D 寄存器并读回校验 (legacy 入口, 现由信号控制器接管)"""
        reg = ALARM_TO_DREG[alarm_type]
        if not self._modbus_write_register(reg, alarm_value):
            return False
        back = self._modbus_read_register(reg)
        logger.info(f"Modbus写 D{reg}={alarm_value} 读回={back}")
        return back == alarm_value

    # ==================== 汇川 H5U 信号控制器 (防抖 + 读回校验 + 周期对账) ====================
    def update_signal(self, name: str, active: bool) -> None:
        """每检测周期电平式喂入(带防抖): 新状态连续 N 周期才确认翻转并提交写。

        检测循环/工具区域循环每周期调用一次; 写提交异步入队, 不阻塞推理线程。
        """
        if name not in SIGNAL_REGS or not (self.config.enabled and self.config.modbus_enabled):
            return
        flip = False
        with self._sig_lock:
            st = self._signals[name]
            st['last_feed'] = time.time()  # 记录喂电平时刻: 看门狗据此判定"检测停摆"并强制清零
            if active == st['confirmed']:
                st['pending'], st['pending_n'] = None, 0
            else:
                if active == st['pending']:
                    st['pending_n'] += 1
                else:
                    st['pending'], st['pending_n'] = active, 1
                need = self.config.debounce_on if active else self.config.debounce_off
                if st['pending_n'] >= max(1, need):
                    st['confirmed'] = active
                    st['pending'], st['pending_n'] = None, 0
                    flip = True
        if flip:
            self._enqueue_commit(name)

    def update_from_detections(self, detections) -> None:
        """由一帧检测结果喂火灾/吸烟信号; 工具信号由工具区域循环单独喂入, 两者完全解耦。"""
        names = set(getattr(d, 'class_name', None) for d in detections)
        self.update_signal('fire', bool(names & {'flame', 'smoke'}))
        self.update_signal('smoking', 'smoking' in names)

    def set_signal(self, name: str, active: bool, sync: bool = False) -> bool:
        """即时置位(跳过防抖): 手动/测试/legacy 事件调用; sync=True 同步写并返回读回校验结果。"""
        if name not in SIGNAL_REGS:
            return False
        with self._sig_lock:
            st = self._signals[name]
            st['confirmed'] = bool(active)
            st['pending'], st['pending_n'] = None, 0
            st['last_feed'] = time.time()  # 手动/看门狗置位同样刷新喂入时刻
        if sync:
            return self._commit_signal(name)
        self._enqueue_commit(name)
        return True

    def _commit_signal(self, name: str) -> bool:
        """提交一次写: 写前先读避冗余 → FC06 写 → 读回校验(重试);
        全部失败则 last_written=None, 下周期/对账自动补写 → 信号不会卡死。"""
        reg = SIGNAL_REGS[name]
        with self._sig_lock:
            target = 1 if self._signals[name]['confirmed'] else 0
        cur = self._modbus_read_register(reg)
        if cur is None:
            with self._sig_lock:
                self._signals[name]['last_written'] = None
            logger.warning(f"[PLC-Sig] {name} D{reg} 链路不可达, 标记未同步待重试")
            return False
        if cur == target:
            with self._sig_lock:
                self._signals[name]['last_written'] = target
            logger.debug(f"[PLC-Sig] {name} D{reg} 已={target}, 跳过冗余写")
            return True
        for attempt in range(1, max(1, self.config.write_retries) + 1):
            if not self._modbus_write_register(reg, target):
                continue
            back = self._modbus_read_register(reg)
            if back == target:
                with self._sig_lock:
                    self._signals[name]['last_written'] = target
                logger.info(f"[PLC-Sig] {name} D{reg}={target} 读回={back} (第{attempt}次)")
                return True
            logger.warning(f"[PLC-Sig] {name} D{reg} 写={target} 读回={back} 不符, 重试")
        with self._sig_lock:
            self._signals[name]['last_written'] = None
        logger.error(f"[PLC-Sig] {name} D{reg} 写失败(目标={target}), 等待下周期/对账自动补写")
        return False

    def _commit_worker(self):
        """单写者线程: 串行消费写提交队列, 所有 Modbus IO 集中于此, 检测线程零阻塞。"""
        while not self._stop_discovery:
            try:
                name = self._commit_q.get(timeout=1.0)
            except queue.Empty:
                continue
            try:
                self._commit_signal(name)
            except Exception as e:
                logger.error(f"[PLC-Sig] 提交异常 {name}: {e}")
            finally:
                with self._sig_lock:  # 处理完毕才解锁去重, 允许下一轮按需重新入队
                    self._queued.discard(name)

    def _signal_sync_loop(self):
        """周期对账: 读回全部信号寄存器, 与确认状态漂移(PLC掉电重启/丢写/外部覆写)即补写 → 根治卡死。"""
        while not self._stop_discovery:
            time.sleep(self.config.sync_interval)
            if self._stop_discovery:
                break  # 睡醒复查停止标志, 避免 stop() 在睡眠期间被调用后仍摸一次 PLC
            if not (self.config.enabled and self.config.modbus_enabled):
                continue
            with self._sig_lock:
                snapshot = {n: (s['confirmed'], s['last_written']) for n, s in self._signals.items()}
            for name, (confirmed, last_written) in snapshot.items():
                want = 1 if confirmed else 0
                cur = self._modbus_read_register(SIGNAL_REGS[name])
                if cur is None:
                    continue  # 链路暂不可达, 下轮再对
                if cur != want or last_written is None:
                    logger.warning(f"[PLC-Sig] 对账: {name} D{SIGNAL_REGS[name]} 现={cur} 期望={want}, 补写")
                    self._enqueue_commit(name)

    def _enqueue_commit(self, name: str) -> None:
        """写提交入队(去重): 同一信号已在队列中则跳过, 避免链路故障时重试项无限堆积。"""
        with self._sig_lock:
            if name in self._queued:
                return
            self._queued.add(name)
        self._commit_q.put(name)

    def _signal_maintain_loop(self):
        """1s 维护循环(比 5s 对账更快), 两道根治"卡死在1"的防线:
        (a) 看门狗: 任何检测驱动信号(fire/smoking/tool_back)超 stale_timeout 秒无任何喂入
            (相机断流/无观看/工具页关闭/检测线程退出)
            → 判定"无检测", 立即强制清 0(跳防抖), 不依赖任何超时缓冲;
        (b) 快速重试: 上次写失败(last_written=None)的信号下一周期即补写, 绝不因单次失败放弃。
        重启后首轮还会把 last_written=None 的信号全部对账到 confirmed 期望值(默认0), 自动清残留。
        """
        while not self._stop_discovery:
            time.sleep(self.config.maintain_interval)
            if self._stop_discovery:
                break  # 睡醒复查停止标志, 避免 stop() 在睡眠期间被调用后仍摸一次 PLC
            if not (self.config.enabled and self.config.modbus_enabled):
                continue
            now = time.time()
            with self._sig_lock:
                snap = {n: (s['confirmed'], s['last_written'], s.get('last_feed', 0.0))
                        for n, s in self._signals.items()}
            for name, (confirmed, last_written, last_feed) in snap.items():
                # (a) 检测驱动信号(fire/smoking/tool_back): 喂电平停摆即视为"无检测", 强制清0
                #     tool_back 喂入间隔=工具WS每2新帧(~0.2s), 远小于停摆阈值, 开着页面不会误清;
                #     页面关闭/WS断开/断流即停喂 → 超阈值强制清0, 根治 D682 卡死
                if confirmed and (now - last_feed) > self.config.stale_timeout:
                    logger.warning(
                        f"[PLC-Sig] 看门狗: {name} 喂电平停摆 {now - last_feed:.1f}s "
                        f"> {self.config.stale_timeout}s, 强制清0 (根治卡死)")
                    self.set_signal(name, False)
                    continue
                # (b) 上次写失败/从未同步成功 → 快速补写(不等5s对账)
                if last_written is None:
                    logger.info(f"[PLC-Sig] 快速重试未同步信号: {name} "
                                f"D{SIGNAL_REGS[name]} 目标={1 if confirmed else 0}")
                    self._enqueue_commit(name)

    def get_signal_states(self) -> dict:
        """各信号当前状态 (诊断/API 展示)"""
        with self._sig_lock:
            return {n: dict(s) for n, s in self._signals.items()}

    def get_status(self) -> dict:
        """获取PLC状态"""
        proxy_url = self._get_working_proxy_url()
        if not proxy_url:
            return {'connected': False, 'error': '无可用的代理地址'}
        
        try:
            req = urllib.request.Request(f"{proxy_url}/plc/status")
            with urllib.request.urlopen(req, timeout=5) as response:
                result = json.loads(response.read().decode('utf-8'))
                result['proxy_host'] = self._active_host
                return result
        except Exception as e:
            return {'connected': False, 'error': str(e)}

    def add_proxy_host(self, host: str, priority: int = 0):
        """
        添加新的代理地址
        priority: 优先级，0为最高（插入到列表开头）
        """
        if host not in self.config.proxy_hosts:
            if priority == 0:
                self.config.proxy_hosts.insert(0, host)
            else:
                self.config.proxy_hosts.append(host)
            logger.info(f"添加代理地址: {host}")

    def remove_proxy_host(self, host: str):
        """移除代理地址"""
        if host in self.config.proxy_hosts:
            self.config.proxy_hosts.remove(host)
            logger.info(f"移除代理地址: {host}")

    def stop(self):
        """停止服务"""
        self._stop_discovery = True
        if self._discovery_thread:
            self._discovery_thread.join(timeout=5)

    def get_discovery_status(self) -> dict:
        """获取发现状态"""
        return {
            'active_host': self._active_host,
            'last_discovery': self._last_discovery_time,
            'all_hosts': self.config.proxy_hosts,
            'cache_valid': time.time() - self._last_discovery_time < self.config.cache_valid_time if self._active_host else False
        }


# 全局实例
plc_service = PLCService()
