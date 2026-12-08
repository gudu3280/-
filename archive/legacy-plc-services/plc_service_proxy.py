"""
PLC通信服务模块 - HTTP代理版
通过HTTP代理发送告警到PLC（解决网络隔离问题）
"""
import json
import urllib.request
import logging
from typing import Optional
from dataclasses import dataclass

logger = logging.getLogger(__name__)

@dataclass
class PLCConfig:
    """PLC配置"""
    enabled: bool = True
    proxy_url: str = "http://192.168.10.107:5000"  # HTTP代理地址
    db_number: int = 18

# 告警类型对应的偏移量
ALARM_OFFSETS = {
    1: 0,   # 火焰 → DBW0
    2: 2,   # 跌倒 → DBW2
    3: 4,   # 吸烟 → DBW4
    4: 6,   # 安全着装 → DBW6
    5: 8,   # 工具超时 → DBW8
}

class PLCService:
    """PLC通信服务 - HTTP代理版"""
    
    _instance = None
    
    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self, config: Optional[PLCConfig] = None):
        if hasattr(self, '_initialized') and self._initialized:
            return
        self.config = config or PLCConfig()
        self._initialized = True
    
    def init_app(self, config: PLCConfig):
        self.config = config
        logger.info(f"PLC配置: enabled={config.enabled}, proxy={config.proxy_url}")
    
    def send_alarm(self, alarm_type: int, alarm_value: int = 1) -> bool:
        """发送告警到PLC
        alarm_type: 1=火焰, 2=跌倒, 3=吸烟, 4=安全着装, 5=工具超时
        alarm_value: 1=触发报警, 0=停止报警
        """
        if not self.config.enabled:
            logger.debug("PLC通信未启用")
            return False
        
        try:
            data = json.dumps({
                "alarm_type": alarm_type,
                "alarm_value": alarm_value
            }).encode('utf-8')
            
            req = urllib.request.Request(
                f"{self.config.proxy_url}/plc/alarm",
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
            return False
    
    def stop_alarm(self, alarm_type: int) -> bool:
        """停止告警"""
        return self.send_alarm(alarm_type, 0)
    
    def get_status(self) -> dict:
        """获取PLC状态"""
        try:
            req = urllib.request.Request(f"{self.config.proxy_url}/plc/status")
            with urllib.request.urlopen(req, timeout=5) as response:
                return json.loads(response.read().decode('utf-8'))
        except Exception as e:
            return {'connected': False, 'error': str(e)}

# 全局实例
plc_service = PLCService()
