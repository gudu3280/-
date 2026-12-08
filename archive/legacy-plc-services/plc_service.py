"""
PLC通信服务模块 - 西门子S7-1200
使用 python-snap7 库实现S7协议通信
"""
import logging
import threading
import time
from typing import Optional, Dict, Any
from dataclasses import dataclass

logger = logging.getLogger(__name__)

@dataclass
class PLCConfig:
    """PLC配置"""
    enabled: bool = False
    ip: str = "192.168.10.20"
    port: int = 102
    rack: int = 0
    slot: int = 1
    # 寄存器地址配置 (字地址，会自动乘2转为字节地址)
    trigger_register: int = 0    # 触发标志寄存器 (DBW0)
    alarm_register: int = 0      # 告警类型寄存器
    camera_register: int = 0     # 摄像头ID寄存器
    db_number: int = 18          # DB块编号


class PLCService:
    """西门子S7-1200 PLC通信服务"""
    
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls, *args, **kwargs):
        """单例模式"""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self, config: Optional[PLCConfig] = None):
        if hasattr(self, '_initialized') and self._initialized:
            return
            
        self.config = config or PLCConfig()
        self.client = None
        self.connected = False
        self._initialized = True
        self._heartbeat_thread = None
        self._stop_heartbeat = False
        
    def init_app(self, config: PLCConfig):
        """初始化配置"""
        self.config = config
        logger.info(f"PLC配置: enabled={config.enabled}, ip={config.ip}:{config.port}")
        
    def connect(self) -> bool:
        """连接PLC"""
        if not self.config.enabled:
            logger.info("PLC通信未启用")
            return False
            
        try:
            import snap7
            self.client = snap7.client.Client()
            self.client.connect(
                self.config.ip, 
                self.config.rack, 
                self.config.slot
            )
            self.connected = self.client.get_connected()
            
            if self.connected:
                logger.info(f"PLC连接成功: {self.config.ip}")
                self._start_heartbeat()
            else:
                logger.warning(f"PLC连接失败: {self.config.ip}")
                
            return self.connected
            
        except ImportError:
            logger.error("未安装 python-snap7，请运行: pip install python-snap7")
            return False
        except Exception as e:
            logger.error(f"PLC连接异常: {e}")
            self.connected = False
            return False
    
    def disconnect(self):
        """断开连接"""
        self._stop_heartbeat = True
        if self._heartbeat_thread:
            self._heartbeat_thread.join(timeout=2)
            
        if self.client:
            try:
                self.client.disconnect()
                logger.info("PLC已断开连接")
            except Exception as e:
                logger.error(f"PLC断开连接异常: {e}")
            finally:
                self.client = None
                self.connected = False
    
    def reconnect(self) -> bool:
        """重新连接"""
        self.disconnect()
        time.sleep(0.5)
        return self.connect()
    
    def _ensure_connected(self) -> bool:
        """确保已连接"""
        if not self.connected:
            return self.reconnect()
        return True
    
    def read_db(self, start: int, size: int) -> Optional[bytes]:
        """读取DB块数据"""
        if not self._ensure_connected():
            return None
            
        try:
            data = self.client.db_read(self.config.db_number, start, size)
            return data
        except Exception as e:
            logger.error(f"读取DB块失败: {e}")
            self.connected = False
            return None
    
    def write_db(self, start: int, data: bytes) -> bool:
        """写入DB块数据"""
        if not self._ensure_connected():
            return False
            
        try:
            self.client.db_write(self.config.db_number, start, data)
            return True
        except Exception as e:
            logger.error(f"写入DB块失败: {e}")
            self.connected = False
            return False
    
    def write_int(self, address: int, value: int) -> bool:
        """写入整数到DB块 (16位)"""
        # S7-1200 大端序
        data = value.to_bytes(2, byteorder='big', signed=True)
        return self.write_db(address * 2, data)  # 字地址转字节地址
    
    def write_dint(self, address: int, value: int) -> bool:
        """写入双整数到DB块 (32位)"""
        data = value.to_bytes(4, byteorder='big', signed=True)
        return self.write_db(address * 2, data)
    
    def write_bool(self, byte_addr: int, bit_addr: int, value: bool) -> bool:
        """写入布尔值"""
        # 先读取当前字节
        data = self.read_db(byte_addr, 1)
        if data is None:
            return False
            
        # 修改特定位
        from snap7.util import set_bool
        set_bool(data, 0, bit_addr, value)
        return self.write_db(byte_addr, data)
    
    def read_int(self, address: int) -> Optional[int]:
        """读取整数 (16位)"""
        data = self.read_db(address * 2, 2)
        if data:
            return int.from_bytes(data, byteorder='big', signed=True)
        return None
    
    def read_dint(self, address: int) -> Optional[int]:
        """读取双整数 (32位)"""
        data = self.read_db(address * 2, 4)
        if data:
            return int.from_bytes(data, byteorder='big', signed=True)
        return None
    
    # ==================== 业务方法 ====================
    
    def send_alarm(self, alarm_type: int, camera_id: int) -> bool:
        """
        发送告警信号到PLC
        
        Args:
            alarm_type: 告警类型编码
                1 = 火焰
                2 = 跌倒
                3 = 吸烟
                4 = 安全着装违规
                5 = 工具超时
            camera_id: 摄像头ID
        """
        if not self._ensure_connected():
            logger.warning("PLC未连接，无法发送告警")
            return False
            
        try:
            # 组合值: 告警类型 * 100 + 摄像头ID
            # 例如: 火焰告警(1) + 摄像头(2) = 102
            # PLC端可以通过除法和取模解析
            combined_value = alarm_type * 100 + camera_id
            
            # 写入到 DB18.DBW0
            self.write_int(0, combined_value)
            
            logger.info(f"已发送告警到PLC: type={alarm_type}, camera={camera_id}, value={combined_value}")
            
            return True
        except Exception as e:
            logger.error(f"发送告警到PLC失败: {e}")
            return False
    
    def send_tool_timeout_alarm(self, camera_id: int, tool_type: int) -> bool:
        """
        发送工具超时告警
        
        Args:
            camera_id: 摄像头ID
            tool_type: 工具类型编码
                1 = 万用表
                2 = 尖嘴钳
                3 = 螺丝刀
                4 = 剥线钳
        """
        # 先发送通用告警
        self.send_alarm(alarm_type=5, camera_id=camera_id)
        # 再写入工具类型
        return self.write_int(self.config.tool_alarm_register, tool_type)
    
    def _start_heartbeat(self):
        """启动心跳线程"""
        if self._heartbeat_thread and self._heartbeat_thread.is_alive():
            return
            
        self._stop_heartbeat = False
        self._heartbeat_thread = threading.Thread(target=self._heartbeat_loop, daemon=True)
        self._heartbeat_thread.start()
    
    def _heartbeat_loop(self):
        """心跳循环"""
        counter = 0
        while not self._stop_heartbeat:
            try:
                if self.connected:
                    # 写入心跳计数器 (每秒递增)
                    counter = (counter + 1) % 65536
                    self.write_int(self.config.heartbeat_register, counter)
            except Exception as e:
                logger.debug(f"心跳写入失败: {e}")
                
            time.sleep(1)
    
    def get_status(self) -> Dict[str, Any]:
        """获取PLC状态"""
        return {
            "enabled": self.config.enabled,
            "connected": self.connected,
            "ip": self.config.ip,
            "port": self.config.port,
            "rack": self.config.rack,
            "slot": self.config.slot
        }


# 全局单例
plc_service = PLCService()


# ==================== 测试代码 ====================

def test_plc_connection(ip: str = "192.168.1.10"):
    """测试PLC连接"""
    print(f"\n{'='*50}")
    print(f"测试PLC连接: {ip}")
    print('='*50)
    
    config = PLCConfig(
        enabled=True,
        ip=ip,
        rack=0,
        slot=1
    )
    
    plc = PLCService(config)
    
    # 测试连接
    if plc.connect():
        print("✓ 连接成功!")
        print(f"  连接状态: {plc.connected}")
        
        # 测试读取
        print("\n测试读取DB1...")
        data = plc.read_db(0, 10)
        if data:
            print(f"  读取数据: {data.hex()}")
        else:
            print("  读取失败")
        
        # 测试写入
        print("\n测试写入心跳寄存器...")
        if plc.write_int(4, 12345):
            print("  ✓ 写入成功")
            # 读回验证
            val = plc.read_int(4)
            print(f"  读回值: {val}")
        else:
            print("  ✗ 写入失败")
        
        # 断开连接
        plc.disconnect()
        print("\n✓ 测试完成，已断开连接")
        
    else:
        print("✗ 连接失败!")
        print("  请检查:")
        print("  1. PLC IP地址是否正确")
        print("  2. 网络是否通畅 (ping测试)")
        print("  3. PLC是否开启PUT/GET通信")
        print("  4. 是否安装了python-snap7库")


if __name__ == "__main__":
    import sys
    ip = sys.argv[1] if len(sys.argv) > 1 else "192.168.1.10"
    test_plc_connection(ip)
