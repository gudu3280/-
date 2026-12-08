"""信号控制器离线逻辑验证: 防抖翻转/检测映射/失败标记 (用不可达IP, 不碰真实PLC)"""
import sys
import time
from types import SimpleNamespace

sys.path.insert(0, r'd:\python_project\shi_yan_shi_an_qun1\backend')

from app.services import plc_service_auto as M

# 停掉模块导入时创建的真实配置单例(其线程只读不写, 但一并停掉保持干净)
M.plc_service.stop()
M.PLCService._instance = None

cfg = M.PLCConfig(auto_discover=False, modbus_enabled=True,
                  modbus_ip='192.168.10.254', sync_interval=3600)
svc = M.PLCService(cfg)

print('--- 防抖: 0->1 需连续3周期 ---')
svc.update_signal('fire', True)
svc.update_signal('fire', True)
st = svc.get_signal_states()['fire']
assert st['confirmed'] is False and st['pending_n'] == 2, st
print('2周期后: confirmed=False pending_n=2  OK')
svc.update_signal('fire', True)
st = svc.get_signal_states()['fire']
assert st['confirmed'] is True, st
print('3周期后: confirmed=True  OK')

print('--- 噪声抑制: 1周期反向脉冲不翻转 ---')
svc.update_signal('fire', False)
st = svc.get_signal_states()['fire']
assert st['confirmed'] is True and st['pending'] is False and st['pending_n'] == 1, st
print('单帧反向: confirmed 仍=True  OK')
svc.update_signal('fire', True)   # 回正, 防抖计数清零
st = svc.get_signal_states()['fire']
assert st['pending'] is None, st

print('--- 1->0 需连续2周期 (确认无危险立即发0) ---')
svc.update_signal('fire', False)
svc.update_signal('fire', False)
st = svc.get_signal_states()['fire']
assert st['confirmed'] is False, st
print('2周期后: confirmed=False  OK')

print('--- 检测映射: flame/smoke->fire, smoking->smoking, 工具不串扰 ---')
svc.update_from_detections([SimpleNamespace(class_name='smoke')])
for _ in range(3):
    svc.update_from_detections([SimpleNamespace(class_name='flame')])
st = svc.get_signal_states()
assert st['fire']['confirmed'] is True and st['smoking']['confirmed'] is False, st
print('flame/smoke 只点亮 fire  OK')
svc.update_from_detections([])
svc.update_from_detections([])
st = svc.get_signal_states()
assert st['fire']['confirmed'] is False, st
print('清空2周期后 fire 回0  OK')

print('--- 写失败标记: 链路不可达 => last_written=None, 待对账补写 ---')
time.sleep(3)   # 等 commit worker 消费队列并失败
st = svc.get_signal_states()
print('states:', {k: v['last_written'] for k, v in st.items()})
assert all(v['last_written'] is None for v in st.values()) or \
       st['fire']['last_written'] is None, st
print('失败已标记未同步  OK')

svc.stop()
print('\nALL SIGNAL-CONTROLLER LOGIC TESTS PASSED')
