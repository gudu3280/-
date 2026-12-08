"""看门狗/维护循环离线验证: 喂电平停摆强制清零(含tool_back) + 持续喂不误清 + 快速重试不崩溃
(用不可达IP 192.168.10.254, 绝不碰真实PLC; 缩短超时加速测试)"""
import sys
import time
from types import SimpleNamespace

sys.path.insert(0, r'd:\python_project\shi_yan_shi_an_qun1\backend')
from app.services import plc_service_auto as M

# 停掉模块级真实单例, 换不可达IP的隔离实例
M.plc_service.stop()
M.PLCService._instance = None

cfg = M.PLCConfig(auto_discover=False, modbus_enabled=True,
                  modbus_ip='192.168.10.254',   # 不可达 → 写必失败, 触发重试路径
                  sync_interval=3600,           # 关掉5s对账, 单独验证1s维护循环
                  maintain_interval=0.5, stale_timeout=2.0)
svc = M.PLCService(cfg)

print('--- [1] 看门狗: fire 置1后停止喂电平, 超停摆阈值强制清0 ---')
svc.set_signal('fire', True)
st = svc.get_signal_states()['fire']
assert st['confirmed'] is True, st
print(f'  置位: fire confirmed=True  OK')
time.sleep(3.5)   # > stale_timeout(2) + maintain_interval(0.5)
st = svc.get_signal_states()['fire']
assert st['confirmed'] is False, f'看门狗未清零: {st}'
print(f'  停摆3.5s: fire confirmed=False (看门狗强制清零)  OK')

print('--- [2] 看门狗覆盖 tool_back: 喂电平停摆(关页面/WS断开)强制清0, 根治D682卡1 ---')
svc.set_signal('tool_back', True)
st = svc.get_signal_states()['tool_back']
assert st['confirmed'] is True, st
print(f'  置位: tool_back confirmed=True  OK')
time.sleep(3.0)   # > stale_timeout(2) + maintain_interval(0.5)
st = svc.get_signal_states()['tool_back']
assert st['confirmed'] is False, f'看门狗未清 tool_back: {st}'
print(f'  停摆3.0s: tool_back confirmed=False (看门狗强制清零)  OK')

print('--- [3] 持续喂电平时看门狗不误清 (模拟真实火持续检出) ---')
svc.set_signal('fire', False)   # 复位
for _ in range(6):
    svc.update_signal('fire', True)   # 每轮刷新 last_feed
    time.sleep(0.5)
st = svc.get_signal_states()['fire']
assert st['confirmed'] is True, f'持续喂电平却被清: {st}'
print(f'  持续喂 fire=True 3s: confirmed 仍=True (last_feed 新鲜)  OK')

print('--- [4] 检测映射解耦: flame 只点亮 fire, 绝不点亮 smoking ---')
svc.set_signal('fire', False); svc.set_signal('smoking', False)
for _ in range(3):
    svc.update_from_detections([SimpleNamespace(class_name='flame')])
st = svc.get_signal_states()
assert st['fire']['confirmed'] is True and st['smoking']['confirmed'] is False, st
print(f'  flame → fire=True smoking=False  OK (无串扰)')

print('--- [5] 写失败快速重试: 不可达IP下 last_written=None 且维护循环持续重试不崩溃 ---')
lw = svc.get_signal_states()['fire']['last_written']
assert lw is None, f'不可达IP应标记未同步: {lw}'
print(f'  fire last_written={lw} (每{cfg.maintain_interval}s重试, 不放弃)  OK')

svc.stop()
print('\nALL WATCHDOG/MAINTAIN TESTS PASSED')
