#!/usr/bin/env python3
"""测试智能IP发现功能"""
import sys
sys.path.insert(1, '/home/orangepi/Desktop/shi_yan_shi_an_qun1/backend')

from app.services.plc_service_auto import plc_service, PLCConfig

print("=" * 50)
print("智能IP发现测试")
print("=" * 50)

# 获取发现状态
status = plc_service.get_discovery_status()
print(f"发现状态: {status}")

# 发送测试告警
print("\n发送测试告警...")
result = plc_service.send_alarm(1, 1)
print(f"发送结果: {'成功' if result else '失败'}")

# 再次获取状态
status = plc_service.get_discovery_status()
print(f"\n更新后状态:")
print(f"  活跃代理: {status['active_host']}")
print(f"  缓存有效: {status['cache_valid']}")
print(f"  所有候选: {status['all_hosts']}")

# 获取PLC状态
plc_status = plc_service.get_status()
print(f"\nPLC状态: {plc_status}")
