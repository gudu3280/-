"""系统信息API路由"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
import os
import re
import time
import json
import logging
import subprocess
import urllib.request
import urllib.parse
from datetime import datetime
from typing import Dict, Any, Optional

from ..config import (INFLUX_ENABLED, INFLUX_URL, INFLUX_DB,
                      WEB_TUNNEL_DOMAIN, INFLUX_TUNNEL_DOMAIN)

logger = logging.getLogger("system")

router = APIRouter(prefix="/api/system", tags=["系统信息"])


# ============================================================
# 平台检测：Jetson (tegra/CUDA GPU) vs RK3588 (NPU)
# 两块板共用同一份代码，运行时自动分支
# ============================================================
def _detect_platform() -> str:
    try:
        if os.path.exists('/etc/nv_tegra_release') or 'tegra' in os.uname().release.lower():
            return 'jetson'
    except Exception:
        pass
    if os.path.exists('/usr/lib/librknnrt.so') or os.path.exists('/sys/class/devfreq/fdab0000.npu'):
        return 'rk3588'
    return 'unknown'


PLATFORM = _detect_platform()
IS_JETSON = (PLATFORM == 'jetson')

# Jetson Orin GPU (Ampere ga10b) devfreq 节点与规格
_JETSON_GPU_DEVFREQ = [
    '/sys/devices/platform/17000000.ga10b/devfreq/17000000.ga10b',
    '/sys/class/devfreq/17000000.ga10b',
]
_JETSON_GPU_LOAD = '/sys/devices/gpu.0/load'   # 单位 0.1%（0-1000）
_JETSON_GPU_NAME = 'NVIDIA Orin Nano (Ampere ga10b)'
_JETSON_CUDA_CORES = 1024


# ============================================================
# 内存趋势采样: backend RSS + 系统可用内存, 每10s一点, 保留2小时
# 供 /api/system/memory_trend 前端趋势图与看门狗水位参考
# ============================================================
import threading
from collections import deque

_RSS_INTERVAL_S = 10
_RSS_KEEP_POINTS = 720  # 10s x 720 = 2h
_rss_history = deque(maxlen=_RSS_KEEP_POINTS)
_rss_stop = threading.Event()


def _read_backend_rss_mb() -> int:
    """本进程 RSS (MB), 读 /proc/self/status VmRSS"""
    try:
        with open('/proc/self/status') as f:
            for line in f:
                if line.startswith('VmRSS:'):
                    return int(line.split()[1]) // 1024
    except Exception:
        pass
    return 0


def _read_system_mem_mb():
    """系统 (total_mb, available_mb), 读 /proc/meminfo"""
    total = avail = 0
    try:
        with open('/proc/meminfo') as f:
            for line in f:
                if line.startswith('MemTotal:'):
                    total = int(line.split()[1]) // 1024
                elif line.startswith('MemAvailable:'):
                    avail = int(line.split()[1]) // 1024
                    break
    except Exception:
        pass
    return total, avail


def _rss_sampler_loop():
    while not _rss_stop.wait(_RSS_INTERVAL_S):
        total, avail = _read_system_mem_mb()
        _rss_history.append({
            't': datetime.now().strftime('%H:%M:%S'),
            'rss_mb': _read_backend_rss_mb(),
            'avail_mb': avail,
            'used_mb': (total - avail) if total else 0,
        })


_rss_thread = threading.Thread(target=_rss_sampler_loop, name='rss-sampler', daemon=True)
_rss_thread.start()


def _read_int(path: str, default: int = 0) -> int:
    try:
        with open(path) as f:
            return int(f.read().strip())
    except Exception:
        return default


def _read_str(path: str, default: str = '') -> str:
    try:
        with open(path) as f:
            return f.read().strip()
    except Exception:
        return default


class PerformanceModeRequest(BaseModel):
    mode: str  # "performance" / "ondemand"(平衡) / "powersave"


def get_cpu_info() -> Dict[str, Any]:
    """获取CPU信息"""
    try:
        cpu_info = {}
        
        with open('/proc/cpuinfo', 'r') as f:
            content = f.read()
            model_match = re.search(r'model name\s*:\s*(.+)', content)
            if model_match:
                cpu_info['model'] = model_match.group(1).strip()
            else:
                hardware_match = re.search(r'Hardware\s*:\s*(.+)', content)
                if hardware_match:
                    cpu_info['model'] = hardware_match.group(1).strip()
                else:
                    cpu_info['model'] = 'RK3588'
            
            cores = content.count('processor')
            cpu_info['cores'] = cores
        
        try:
            result = subprocess.run(['top', '-bn1'], capture_output=True, text=True, timeout=5)
            lines = result.stdout.split('\n')
            for line in lines:
                if '%Cpu' in line or 'CPU:' in line:
                    parts = line.split(',')
                    for part in parts:
                        if 'id' in part:
                            idle = float(re.search(r'([\d.]+)\s*id', part).group(1))
                            cpu_info['usage'] = round(100 - idle, 1)
                            break
                    break
        except:
            cpu_info['usage'] = 0
        
        try:
            if IS_JETSON:
                core_ids = list(range(os.cpu_count() or 6))
            else:
                core_ids = [0, 4]
            freqs = []
            for c in core_ids:
                for fname in ('scaling_cur_freq', 'current_freq', 'cpuinfo_cur_freq'):
                    fp = f'/sys/devices/system/cpu/cpu{c}/cpufreq/{fname}'
                    if os.path.exists(fp):
                        v = _read_int(fp)
                        if v:
                            freqs.append(v // 1000)
                        break
            if freqs:
                cpu_info['frequency_mhz'] = freqs
        except:
            pass
        
        return cpu_info
    except Exception as e:
        return {'model': 'RK3588', 'cores': 8, 'usage': 0, 'error': str(e)}


def get_memory_info() -> Dict[str, Any]:
    """获取内存信息"""
    try:
        with open('/proc/meminfo', 'r') as f:
            content = f.read()
        
        mem_total = 0
        mem_available = 0
        
        for line in content.split('\n'):
            if line.startswith('MemTotal:'):
                mem_total = int(line.split()[1])
            elif line.startswith('MemAvailable:'):
                mem_available = int(line.split()[1])
        
        mem_used = mem_total - mem_available
        usage_percent = (mem_used / mem_total) * 100 if mem_total > 0 else 0
        
        return {
            'total_mb': mem_total // 1024,
            'used_mb': mem_used // 1024,
            'available_mb': mem_available // 1024,
            'usage_percent': round(usage_percent, 1)
        }
    except Exception as e:
        return {'total_mb': 0, 'used_mb': 0, 'available_mb': 0, 'usage_percent': 0, 'error': str(e)}


def get_disk_info() -> list:
    """获取磁盘信息"""
    try:
        result = subprocess.run(['df', '-h'], capture_output=True, text=True, timeout=5)
        lines = result.stdout.split('\n')
        
        disks = []
        for line in lines[1:]:
            parts = line.split()
            if len(parts) >= 6:
                filesystem = parts[0]
                total = parts[1]
                used = parts[2]
                available = parts[3]
                use_percent = parts[4]
                mount = parts[5]
                
                if mount in ['/', '/home', '/data'] or filesystem.startswith('/dev'):
                    def parse_size(size_str):
                        size_str = size_str.upper()
                        if 'G' in size_str:
                            return float(size_str.replace('G', ''))
                        elif 'M' in size_str:
                            return float(size_str.replace('M', '')) / 1024
                        elif 'T' in size_str:
                            return float(size_str.replace('T', '')) * 1024
                        return 0
                    
                    disks.append({
                        'filesystem': filesystem,
                        'mount': mount,
                        'total_gb': parse_size(total),
                        'used_gb': parse_size(used),
                        'available_gb': parse_size(available),
                        'usage_percent': int(use_percent.replace('%', ''))
                    })
        
        return disks[:5]
    except Exception as e:
        return []


def get_temperature() -> Dict[str, Any]:
    """获取温度信息"""
    temps = {}
    
    try:
        thermal_dir = '/sys/class/thermal'
        for item in os.listdir(thermal_dir):
            if item.startswith('thermal_zone'):
                temp_file = os.path.join(thermal_dir, item, 'temp')
                type_file = os.path.join(thermal_dir, item, 'type')
                if os.path.exists(temp_file):
                    try:
                        with open(temp_file, 'r') as f:
                            temp = int(f.read().strip()) / 1000
                        zone_type = item
                        if os.path.exists(type_file):
                            with open(type_file, 'r') as f:
                                zone_type = f.read().strip()
                        temps[zone_type] = round(temp, 1)
                    except:
                        pass
    except:
        pass
    
    return temps


def get_network_info() -> Dict[str, Any]:
    """获取网络信息"""
    try:
        result = subprocess.run(['ip', 'addr'], capture_output=True, text=True, timeout=5)
        lines = result.stdout.split('\n')
        
        interfaces = []
        current_if = None
        
        for line in lines:
            if ': ' in line and not line.strip().startswith(' '):
                parts = line.split(': ')
                if len(parts) >= 2:
                    if current_if and current_if.get('ip'):
                        interfaces.append(current_if)
                    current_if = {
                        'name': parts[1].split('@')[0],
                        'ip': None,
                        'status': 'UP' if 'UP' in line else 'DOWN'
                    }
            elif 'inet ' in line and current_if:
                ip_match = re.search(r'inet\s+(\d+\.\d+\.\d+\.\d+)', line)
                if ip_match:
                    current_if['ip'] = ip_match.group(1)
        
        if current_if and current_if.get('ip'):
            interfaces.append(current_if)
        
        interfaces = [i for i in interfaces if i['ip'] and not i['ip'].startswith('127.')]
        
        return {'interfaces': interfaces}
    except Exception as e:
        return {'interfaces': [], 'error': str(e)}


def get_uptime() -> Dict[str, Any]:
    """获取系统运行时间"""
    try:
        with open('/proc/uptime', 'r') as f:
            uptime_seconds = float(f.read().split()[0])
        
        days = int(uptime_seconds // 86400)
        hours = int((uptime_seconds % 86400) // 3600)
        minutes = int((uptime_seconds % 3600) // 60)
        
        return {
            'seconds': int(uptime_seconds),
            'days': days,
            'hours': hours,
            'minutes': minutes,
            'formatted': f"{days}天 {hours}小时 {minutes}分钟"
        }
    except Exception as e:
        return {'seconds': 0, 'days': 0, 'hours': 0, 'minutes': 0, 'formatted': '未知', 'error': str(e)}


def get_os_info() -> Dict[str, Any]:
    """获取操作系统信息"""
    info = {}
    
    try:
        if os.path.exists('/etc/os-release'):
            with open('/etc/os-release', 'r') as f:
                content = f.read()
                name_match = re.search(r'PRETTY_NAME="(.+)"', content)
                if name_match:
                    info['os'] = name_match.group(1)
                else:
                    name_match = re.search(r'NAME="(.+)"', content)
                    if name_match:
                        info['os'] = name_match.group(1)
    except:
        pass
    
    try:
        result = subprocess.run(['uname', '-r'], capture_output=True, text=True, timeout=5)
        info['kernel'] = result.stdout.strip()
    except:
        pass
    
    try:
        with open('/etc/hostname', 'r') as f:
            info['hostname'] = f.read().strip()
    except:
        pass
    
    return info


def get_npu_info() -> Dict[str, Any]:
    """获取NPU信息(RK3588特有)
    
    RK3588 NPU检测策略：
    1. 主路径: /sys/class/devfreq/fdab0000.npu (orangepi用户可读，无需sudo)
    2. 负载/版本: 通过sudo读取 /sys/kernel/debug/rknpu (debugfs需要root权限)
    """
    # Jetson 无 RKNN NPU，直接返回不可用（避免无谓的 sudo 探测开销）
    if IS_JETSON:
        return {
            'available': False, 'devices': [], 'cores': 0, 'load': [0, 0, 0],
            'driver_version': '', 'frequency_mhz': 0, 'debug_path_exists': False,
            'error': None, 'reason': 'Jetson 使用 CUDA GPU 推理，无 RKNN NPU'
        }
    npu_info = {
        'available': False,
        'devices': [],
        'cores': 0,
        'load': [0, 0, 0],
        'driver_version': '',
        'frequency_mhz': 0,
        'debug_path_exists': False,
        'error': None
    }
    
    try:
        # 策略1: 通过 devfreq 路径检测NPU存在和频率（无需sudo）
        npu_devfreq_path = '/sys/class/devfreq/fdab0000.npu'
        
        if os.path.exists(npu_devfreq_path):
            npu_info['available'] = True
            npu_info['cores'] = 3
            npu_info['devices'] = ['rknpu_core0', 'rknpu_core1', 'rknpu_core2']
            
            # 读取当前频率
            try:
                freq_file = os.path.join(npu_devfreq_path, 'cur_freq')
                if os.path.exists(freq_file):
                    with open(freq_file, 'r') as f:
                        freq = int(f.read().strip())
                        npu_info['frequency_mhz'] = freq // 1000000
            except:
                pass
            
            # 读取最大频率
            try:
                max_freq_file = os.path.join(npu_devfreq_path, 'max_freq')
                if os.path.exists(max_freq_file):
                    with open(max_freq_file, 'r') as f:
                        npu_info['max_frequency_mhz'] = int(f.read().strip()) // 1000000
            except:
                pass
        
        # 策略2: 通过sudo读取debugfs获取负载和驱动版本
        npu_debug_path = '/sys/kernel/debug/rknpu'
        try:
            result = subprocess.run(
                ['sudo', 'ls', npu_debug_path],
                capture_output=True, text=True, timeout=3
            )
            if result.returncode == 0:
                npu_info['debug_path_exists'] = True
                if not npu_info['available']:
                    npu_info['available'] = True
                    npu_info['cores'] = 3
                    npu_info['devices'] = ['rknpu_core0', 'rknpu_core1', 'rknpu_core2']
        except:
            pass
        
        # 读取NPU负载（需要sudo）
        try:
            load_file = os.path.join(npu_debug_path, 'load')
            result = subprocess.run(
                ['sudo', 'cat', load_file],
                capture_output=True, text=True, timeout=3
            )
            if result.returncode == 0 and result.stdout.strip():
                load_data = result.stdout.strip()
                loads = re.findall(r'Core\d+:\s*(\d+)%', load_data)
                if loads:
                    npu_info['load'] = [int(l) for l in loads]
        except:
            pass
        
        # 读取驱动版本（需要sudo）
        try:
            version_file = os.path.join(npu_debug_path, 'version')
            result = subprocess.run(
                ['sudo', 'cat', version_file],
                capture_output=True, text=True, timeout=3
            )
            if result.returncode == 0 and result.stdout.strip():
                npu_info['driver_version'] = result.stdout.strip()
        except:
            pass
        
        # 回退：检查设备节点
        if not npu_info['available']:
            npu_devices = []
            for i in range(3):
                device_path = f'/dev/rknpu{i}'
                if os.path.exists(device_path):
                    npu_devices.append(f'rknpu{i}')
            
            if npu_devices:
                npu_info['available'] = True
                npu_info['devices'] = npu_devices
                npu_info['cores'] = len(npu_devices)
    except Exception as e:
        npu_info['error'] = str(e)
    
    return npu_info


def _get_jetson_gpu_info() -> Dict[str, Any]:
    """获取 Jetson Orin GPU 信息（CUDA/Ampere）
    频率/governor 来自 ga10b devfreq 节点；负载来自 /sys/devices/gpu.0/load（即时读取）
    """
    gpu = {
        'available': False,
        'name': _JETSON_GPU_NAME,
        'cuda_cores': _JETSON_CUDA_CORES,
        'frequency_mhz': 0,
        'max_frequency_mhz': 0,
        'min_frequency_mhz': 0,
        'governor': 'unknown',
        'available_governors': [],
        'available_frequencies': [],
        'load_percent': 0,
        'platform': 'jetson',
    }
    node = next((p for p in _JETSON_GPU_DEVFREQ if os.path.exists(p)), None)
    if node:
        gpu['available'] = True
        # cur_freq 瞬时值在 nvhost_podgov 空闲档会掉到 ~8MHz(待机档), 短窗峰值采样
        # 取 5 次(跨0.25s)最大值以反映推理工作频率, 避免前端出现"当前频率 8MHz"误读
        cur_peak = 0
        for _ in range(5):
            cur_peak = max(cur_peak, _read_int(os.path.join(node, 'cur_freq')))
            time.sleep(0.05)
        gpu['frequency_mhz'] = round(cur_peak / 1_000_000, 1)
        gpu['max_frequency_mhz'] = round(_read_int(os.path.join(node, 'max_freq')) / 1_000_000, 1)
        gpu['min_frequency_mhz'] = round(_read_int(os.path.join(node, 'min_freq')) / 1_000_000, 1)
        gov = _read_str(os.path.join(node, 'governor'))
        if gov:
            gpu['governor'] = gov
        ag = _read_str(os.path.join(node, 'available_governors'))
        if ag:
            gpu['available_governors'] = ag.split()
        af = _read_str(os.path.join(node, 'available_frequencies'))
        if af:
            gpu['available_frequencies'] = sorted(
                {round(int(x) / 1_000_000, 1) for x in af.split() if x.isdigit()})
    # GPU 负载：/sys/devices/gpu.0/load 单位为 0.1%（0-1000）
    if os.path.exists(_JETSON_GPU_LOAD):
        gpu['available'] = True
        raw = _read_int(_JETSON_GPU_LOAD)
        gpu['load_percent'] = round(min(max(raw / 10.0, 0.0), 100.0), 1)
    return gpu


def get_inference_info() -> Dict[str, Any]:
    """获取推理引擎信息（ONNXRuntime 后端 / CUDA 加速状态）"""
    info = {
        'backend': 'unknown',
        'cuda_available': False,
        'active_provider': '',
        'providers': [],
        'onnxruntime_version': '',
        'platform': PLATFORM,
    }
    try:
        import onnxruntime as ort
        info['onnxruntime_version'] = ort.__version__
        provs = ort.get_available_providers()
        info['providers'] = provs
        info['cuda_available'] = 'CUDAExecutionProvider' in provs
    except Exception as e:
        info['error'] = str(e)
    # 运行中检测器的实际后端（detector 在启动时已预加载）
    try:
        from ..services.detector import get_detector
        det = get_detector()
        ap = getattr(det, 'active_provider', '') or ''
        info['active_provider'] = ap
        if getattr(det, 'rknn', None):
            info['backend'] = 'RKNN'
        elif 'CUDA' in ap or 'Tensorrt' in ap:
            info['backend'] = 'CUDA'
        elif ap:
            info['backend'] = 'CPU'
    except Exception:
        pass
    if info['backend'] == 'unknown':
        info['backend'] = 'CUDA' if info['cuda_available'] else 'CPU'
    return info


def get_gpu_info() -> Dict[str, Any]:
    """获取GPU信息（自动适配 Jetson CUDA / RK3588 Mali）"""
    if IS_JETSON:
        return _get_jetson_gpu_info()
    gpu_info = {
        'available': False,
        'frequency_mhz': 0,
        'max_frequency_mhz': 0,
        'governor': 'unknown',
        'available_frequencies': [],
        'load_percent': 0  # 真实GPU负载
    }
    
    try:
        # GPU设备路径
        gpu_path = '/sys/class/devfreq/fb000000.gpu'
        
        if os.path.exists(gpu_path):
            gpu_info['available'] = True
            
            # 当前频率
            freq_file = os.path.join(gpu_path, 'cur_freq')
            if os.path.exists(freq_file):
                with open(freq_file, 'r') as f:
                    freq = int(f.read().strip())
                    gpu_info['frequency_mhz'] = freq // 1000000
            
            # 最大频率
            max_freq_file = os.path.join(gpu_path, 'max_freq')
            if os.path.exists(max_freq_file):
                with open(max_freq_file, 'r') as f:
                    max_freq = int(f.read().strip())
                    gpu_info['max_frequency_mhz'] = max_freq // 1000000
            
            # 调度模式
            governor_file = os.path.join(gpu_path, 'governor')
            if os.path.exists(governor_file):
                with open(governor_file, 'r') as f:
                    gpu_info['governor'] = f.read().strip()
            
            # 可用频率列表
            avail_freq_file = os.path.join(gpu_path, 'available_frequencies')
            if os.path.exists(avail_freq_file):
                with open(avail_freq_file, 'r') as f:
                    freqs = f.read().strip().split()
                    gpu_info['available_frequencies'] = [int(f) // 1000000 for f in freqs]
            
            # GPU真实负载 (格式: "0@1000000000Hz")
            load_file = os.path.join(gpu_path, 'load')
            if os.path.exists(load_file):
                with open(load_file, 'r') as f:
                    load_data = f.read().strip()
                    # 解析格式: "0@1000000000Hz"
                    if '@' in load_data:
                        load_percent = int(load_data.split('@')[0])
                        gpu_info['load_percent'] = load_percent
    except Exception as e:
        gpu_info['error'] = str(e)
    
    return gpu_info


def get_cpu_governor() -> str:
    """获取CPU调度模式"""
    try:
        governor_file = '/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor'
        if os.path.exists(governor_file):
            with open(governor_file, 'r') as f:
                return f.read().strip()
    except:
        pass
    return 'unknown'


def _sudo(cmd_list, timeout=20, stdin_input=None):
    """以 sudo 执行命令（后端非 root，板子配置了 NOPASSWD sudo）
    stdin_input: 写入子进程 stdin。切换 nvpmodel 功耗档时喂 'no' 以拒绝其重启确认——后端绝不自动重启板子。
    """
    try:
        r = subprocess.run(['sudo'] + list(cmd_list), capture_output=True, text=True,
                           timeout=timeout, input=stdin_input)
        return r.returncode, r.stdout.strip(), r.stderr.strip()
    except Exception as e:
        return -1, '', str(e)


def _nvpmodel_need_reboot(out: str, err: str) -> bool:
    """判断 nvpmodel 输出是否提示“需重启才能切换功耗档”(本 Orin Nano 15W->7W 即属此类)"""
    txt = f'{out or ""} {err or ""}'.lower()
    return ('reboot required' in txt) or ('reboot now' in txt)


def _write_sysfs_sudo(path: str, value) -> bool:
    rc, _, _ = _sudo(['bash', '-c', f'echo {value} > {path}'])
    return rc == 0


def _jetson_nvpmodel_modes():
    """解析 /etc/nvpmodel.conf → [(id, name), ...]，如 [(0,'15W'),(1,'7W')]"""
    modes = []
    try:
        with open('/etc/nvpmodel.conf') as f:
            for line in f:
                m = re.match(r'\s*<\s*POWER_MODEL\s+ID=(\d+)\s+NAME=(\S+)', line)
                if m:
                    modes.append((int(m.group(1)), m.group(2).strip('>')))
    except Exception:
        pass
    return modes


def _jetson_unlock_clocks():
    """解除 jetson_clocks 锁频，恢复动态调频（CPU/GPU min_freq 复位到硬件最低）"""
    for i in range(os.cpu_count() or 6):
        base = f'/sys/devices/system/cpu/cpu{i}/cpufreq'
        cmin = _read_int(os.path.join(base, 'cpuinfo_min_freq'))
        if cmin and os.path.exists(os.path.join(base, 'scaling_min_freq')):
            _write_sysfs_sudo(os.path.join(base, 'scaling_min_freq'), cmin)
    node = next((p for p in _JETSON_GPU_DEVFREQ if os.path.exists(p)), None)
    if node:
        af = [int(x) for x in _read_str(os.path.join(node, 'available_frequencies')).split() if x.isdigit()]
        if af:
            _write_sysfs_sudo(os.path.join(node, 'min_freq'), min(af))


def _set_performance_mode_jetson(mode: str) -> Dict[str, Any]:
    """Jetson 性能模式（nvpmodel + jetson_clocks + CPU/GPU governor）
    - performance(高性能): 最高功耗模型 + jetson_clocks 锁定最高频 + governor=performance → 满负荷
    - ondemand(平衡):      最高功耗模型 + 动态调频(schedutil/nvhost_podgov) + 解锁最低频
    - powersave(节能):     最低功耗模型 + governor=powersave + 动态
    """
    result = {
        'success': False, 'mode': mode, 'platform': 'jetson',
        'cpu_governor': None, 'gpu_governor': None, 'gpu_frequency': None,
        'power_model': None, 'jetson_clocks': None, 'reboot_required': False, 'message': '',
    }
    m = (mode or '').lower()
    if m in ('performance', 'high', 'max', 'maxn'):
        profile = 'performance'
    elif m in ('powersave', 'power_save', 'low', 'eco'):
        profile = 'powersave'
    elif m in ('ondemand', 'balanced', 'default', 'auto', 'schedutil'):
        profile = 'balanced'
    else:
        result['message'] = f'无效的模式: {mode}'
        return result

    modes = _jetson_nvpmodel_modes()
    if modes:
        ids = [i for i, _ in modes]
        max_perf_id, min_perf_id = min(ids), max(ids)
    else:
        max_perf_id, min_perf_id = 0, 1

    node = next((p for p in _JETSON_GPU_DEVFREQ if os.path.exists(p)), None)
    ncpu = os.cpu_count() or 6
    actions = []

    # 本 Orin Nano 的 nvpmodel 从 15W(mode0) 切 7W(mode1) 需重启才生效；后端绝不自动重启，
    # 故一律向 nvpmodel 喂 'no' 拒绝重启确认，并如实上报 reboot_required。
    # 运行时可立即生效的降功耗手段 = CPU/GPU governor 降档 + GPU 降频(_jetson_unlock_clocks)。
    need_reboot = False
    if profile == 'performance':
        # 高性能: 切最高功耗档 + jetson_clocks 锁定 CPU/GPU/EMC 最高频
        rc, o, e = _sudo(['nvpmodel', '-m', str(max_perf_id)], stdin_input='no\n')
        actions.append(f'nvpmodel -m {max_perf_id} rc={rc} out={o[:80]} err={e[:60]}')
        need_reboot = _nvpmodel_need_reboot(o, e)
        rc2, o2, e2 = _sudo(['jetson_clocks'])
        actions.append(f'jetson_clocks rc={rc2} err={e2[:60]}')
        result['jetson_clocks'] = 'locked-max'
        cpu_gov, gpu_gov = 'performance', 'performance'
    elif profile == 'powersave':
        # 节能: 先解锁+降频(运行时立即生效) 再试切 nvpmodel(7W 需重启)
        _jetson_unlock_clocks()
        rc, o, e = _sudo(['nvpmodel', '-m', str(min_perf_id)], stdin_input='no\n')
        actions.append(f'nvpmodel -m {min_perf_id} rc={rc} out={o[:80]} err={e[:60]}')
        need_reboot = _nvpmodel_need_reboot(o, e)
        cpu_gov, gpu_gov = 'powersave', 'nvhost_podgov'
        result['jetson_clocks'] = 'dynamic'
    else:  # balanced
        # 平衡: 解锁走动态调频 + 最高功耗档
        _jetson_unlock_clocks()
        rc, o, e = _sudo(['nvpmodel', '-m', str(max_perf_id)], stdin_input='no\n')
        actions.append(f'nvpmodel -m {max_perf_id} rc={rc} out={o[:80]} err={e[:60]}')
        need_reboot = _nvpmodel_need_reboot(o, e)
        cpu_gov, gpu_gov = 'schedutil', 'nvhost_podgov'
        result['jetson_clocks'] = 'dynamic'

    # CPU governor（全部核心）
    for i in range(ncpu):
        gp = f'/sys/devices/system/cpu/cpu{i}/cpufreq/scaling_governor'
        if os.path.exists(gp):
            _write_sysfs_sudo(gp, cpu_gov)
    result['cpu_governor'] = cpu_gov

    # GPU governor（校验可用性）
    if node:
        avail = _read_str(os.path.join(node, 'available_governors')).split()
        use_gov = gpu_gov if (not avail or gpu_gov in avail) else avail[0]
        _write_sysfs_sudo(os.path.join(node, 'governor'), use_gov)
        result['gpu_governor'] = use_gov
        result['gpu_frequency'] = round(_read_int(os.path.join(node, 'cur_freq')) / 1_000_000, 1)

    # 回读当前实际生效的功耗模型名
    time.sleep(0.5)
    rc, out, _ = _sudo(['nvpmodel', '-q'])
    nm = re.search(r'NV Power Mode:\s*(\S+)', out)
    if nm:
        result['power_model'] = nm.group(1)

    result['success'] = True
    result['detail'] = actions
    result['reboot_required'] = need_reboot
    label = {'performance': '高性能', 'balanced': '平衡', 'powersave': '节能'}[profile]
    if need_reboot:
        result['message'] = (f'已应用{label}模式的运行时降频/调度(CPU/GPU governor 立即生效)；'
                             f'nvpmodel 功耗档需重启后生效，当前仍为 {result["power_model"]}')
    else:
        result['message'] = f'Jetson 已切换到{label}模式' + (f'（{result["power_model"]}）' if result['power_model'] else '')
    logger.info(f"[system] jetson performance {profile}: reboot_required={need_reboot} {actions}")
    return result


def set_performance_mode(mode: str) -> Dict[str, Any]:
    """设置性能模式（自动适配 Jetson / RK3588）"""
    if IS_JETSON:
        return _set_performance_mode_jetson(mode)
    result = {
        'success': False,
        'mode': mode,
        'cpu_governor': None,
        'gpu_governor': None,
        'gpu_frequency': None,
        'message': ''
    }
    
    try:
        valid_modes = ['performance', 'ondemand', 'powersave', 'userspace']
        if mode not in valid_modes:
            result['message'] = f'无效的模式: {mode}'
            return result
        
        # 设置CPU调度模式
        for i in range(8):
            governor_path = f'/sys/devices/system/cpu/cpu{i}/cpufreq/scaling_governor'
            if os.path.exists(governor_path):
                with open(governor_path, 'w') as f:
                    f.write(mode)
        result['cpu_governor'] = mode
        
        # 设置GPU调度模式和频率
        gpu_path = '/sys/class/devfreq/fb000000.gpu'
        if os.path.exists(gpu_path):
            # 设置GPU调度模式
            governor_file = os.path.join(gpu_path, 'governor')
            if os.path.exists(governor_file):
                with open(governor_file, 'w') as f:
                    f.write('userspace')
                result['gpu_governor'] = 'userspace'
            
            # 设置GPU频率
            if mode == 'performance':
                # 最高频率
                max_freq_file = os.path.join(gpu_path, 'max_freq')
                if os.path.exists(max_freq_file):
                    with open(max_freq_file, 'r') as f:
                        max_freq = f.read().strip()
                    set_freq_file = os.path.join(gpu_path, 'userspace/set_freq')
                    if os.path.exists(set_freq_file):
                        with open(set_freq_file, 'w') as f:
                            f.write(max_freq)
                        result['gpu_frequency'] = int(max_freq) // 1000000
            elif mode == 'ondemand' or mode == 'powersave':
                # 恢复动态调度
                governor_file = os.path.join(gpu_path, 'governor')
                if os.path.exists(governor_file):
                    with open(governor_file, 'w') as f:
                        f.write('simple_ondemand')
                    result['gpu_governor'] = 'simple_ondemand'
        
        result['success'] = True
        result['message'] = f'已切换到{mode}模式'
    except Exception as e:
        result['message'] = f'设置失败: {str(e)}'
    
    return result


def _board_ip() -> str:
    """本机首个非回环 IPv4（即开发板 LAN IP）"""
    try:
        for i in get_network_info().get('interfaces', []):
            ip = i.get('ip')
            if ip and not ip.startswith('127.'):
                return ip
    except Exception:
        pass
    return ''


def _influx_ping(base_url: str, timeout: float = 4.0):
    """InfluxDB /ping 探活, 返回 (ok, ms, err)"""
    t0 = time.time()
    # Cloudflare 边缘会拦截默认 Python-urllib UA(403), 故伪装 curl
    req = urllib.request.Request(f"{base_url}/ping", headers={'User-Agent': 'curl/8.5.0'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return (r.status in (200, 204)), round((time.time() - t0) * 1000, 1), None
    except Exception as e:
        return False, round((time.time() - t0) * 1000, 1), str(e)


def _influx_last_point(base_url: str, timeout: float = 4.0):
    """读最近一条 lab_metrics, 返回 (ok, age_s, fingerprint, err)"""
    ql = 'SELECT * FROM lab_metrics ORDER BY time DESC LIMIT 1'
    url = f"{base_url}/query?db={INFLUX_DB}&q=" + urllib.parse.quote(ql)
    req = urllib.request.Request(url, headers={'User-Agent': 'curl/8.5.0'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode('utf-8'))
        ser = data['results'][0].get('series')
        if not ser:
            return True, None, None, 'no data'
        cols = ser[0]['columns']
        vals = ser[0]['values'][-1]
        d = dict(zip(cols, vals))
        ts = d.get('time', '') or ''
        age = None
        if ts:
            dt = datetime.strptime(ts[:19], '%Y-%m-%dT%H:%M:%S')
            age = int((datetime.utcnow() - dt).total_seconds())
        fp = {k: d.get(k) for k in ('alarm_count', 'smoking_count', 'fallen_count')}
        fp['time'] = ts
        return True, age, fp, None
    except Exception as e:
        return False, None, None, str(e)


@router.get("/info")
async def get_system_info():
    """获取完整系统信息"""
    return {
        'platform': PLATFORM,
        'cpu': get_cpu_info(),
        'memory': get_memory_info(),
        'disk': get_disk_info(),
        'temperature': get_temperature(),
        'network': get_network_info(),
        'uptime': get_uptime(),
        'os': get_os_info(),
        'npu': get_npu_info(),
        'gpu': get_gpu_info(),
        'inference': get_inference_info(),
        'cpu_governor': get_cpu_governor(),
        'board_ip': _board_ip(),
        'tunnel': {
            'web': WEB_TUNNEL_DOMAIN,
            'influx': INFLUX_TUNNEL_DOMAIN,
            'web_url': f'https://{WEB_TUNNEL_DOMAIN}',
            'influx_url': f'https://{INFLUX_TUNNEL_DOMAIN}',
        },
    }


@router.get("/service_status")
def get_service_status():
    """聚合服务状态: 后端自身 / 摄像头在线 / InfluxDB 大屏对接.
    同步 def → FastAPI 线程池执行, 避免 urllib 阻塞事件循环.
    """
    from ..services.camera_manager import get_camera_manager

    board_ip = _board_ip()
    backend = {
        'ok': True,
        'board_ip': board_ip,
        'platform': PLATFORM,
        'api_base': '/api',
        'web_url_local': f'http://{board_ip}' if board_ip else '',
        'web_url_tunnel': f'https://{WEB_TUNNEL_DOMAIN}',
        'uptime_formatted': get_uptime().get('formatted', ''),
    }

    cams = []
    try:
        cm = get_camera_manager()
        for cid, info in getattr(cm, 'cameras', {}).items():
            st = getattr(info, 'status', None)
            cams.append({
                'id': cid,
                'name': getattr(info, 'name', ''),
                'status': getattr(st, 'value', str(st)),
                'connected_at': (getattr(info, 'connected_at', None).isoformat()
                                 if getattr(info, 'connected_at', None) else None),
            })
    except Exception:
        cams = []
    connected = [c for c in cams if c['status'] == 'connected']
    cameras = {'total': len(cams), 'connected': len(connected),
               'ok': len(connected) > 0, 'items': cams}

    influx = {'enabled': bool(INFLUX_ENABLED), 'local': {}, 'tunnel': {}, 'linked': False}
    lok, lms, lerr = _influx_ping(INFLUX_URL)
    lok2, lage, lfp, lqerr = (_influx_last_point(INFLUX_URL) if lok
                              else (False, None, None, 'ping failed'))
    influx['local'] = {'ok': bool(lok and lok2), 'ping_ms': lms,
                       'last_write_age_s': lage, 'last_point': lfp,
                       'error': lerr or lqerr}
    turl = f'https://{INFLUX_TUNNEL_DOMAIN}'
    tok, tms, terr = _influx_ping(turl)
    tok2, tage, tfp, tqerr = (_influx_last_point(turl) if tok
                              else (False, None, None, 'ping failed'))
    matches = bool(lfp and tfp and lfp == tfp)
    influx['tunnel'] = {'domain': INFLUX_TUNNEL_DOMAIN, 'url': turl,
                        'ok': bool(tok and tok2), 'ping_ms': tms,
                        'matches_local': matches, 'last_point': tfp,
                        'error': terr or tqerr}
    influx['linked'] = bool(influx['local']['ok'] and influx['tunnel']['ok'] and matches)

    return {
        'backend': backend,
        'cameras': cameras,
        'influx': influx,
        'generated_at': datetime.utcnow().isoformat() + 'Z',
    }


@router.get("/memory_trend")
def get_memory_trend():
    """backend RSS + 系统内存趋势(10s/点, 保留2h), 供系统配置页趋势图与看门狗水位对照"""
    return {
        'points': list(_rss_history),
        'current_rss_mb': _read_backend_rss_mb(),
        'soft_limit_mb': 4600,   # 看门狗软线(仅记录告警)
        'hard_limit_mb': 5500,   # 看门狗硬线(自动重启), 与 systemd MemoryLimit=5G 一致
        'interval_s': _RSS_INTERVAL_S,
        'generated_at': datetime.utcnow().isoformat() + 'Z',
    }


@router.get("/performance")
async def get_performance_mode():
    """获取当前性能模式"""
    resp = {
        'platform': PLATFORM,
        'cpu_governor': get_cpu_governor(),
        'gpu': get_gpu_info(),
        'inference': get_inference_info(),
    }
    if IS_JETSON:
        rc, out, _ = _sudo(['nvpmodel', '-q'])
        nm = re.search(r'NV Power Mode:\s*(\S+)', out)
        resp['power_model'] = nm.group(1) if nm else None
    return resp


@router.post("/performance")
async def set_performance_mode_api(request: PerformanceModeRequest):
    """设置性能模式"""
    result = set_performance_mode(request.mode)
    if not result['success']:
        raise HTTPException(status_code=400, detail=result['message'])
    return result
