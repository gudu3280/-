"""抠出 yolov13n_best.pt 的类别表：当前 ultralytics 缺 v13 自定义模块(DSC3k2等)，
运行时动态打桩缺失类后再 torch.load，读取 ckpt 的 names / train_args。
用法: python artifacts/tmp/_probe_v13_names.py
"""
import re
import importlib
import torch

P = r'模型/yolov13n_best.pt'


def _stub_class(name):
    def __init__(self, *a, **k):
        torch.nn.Module.__init__(self)
    return type(name, (torch.nn.Module,), {'__init__': __init__})


ckpt = None
for _ in range(20):
    try:
        ckpt = torch.load(P, map_location='cpu', weights_only=False)
        break
    except AttributeError as e:
        msg = str(e)
        mn = re.search(r"attribute '(\w+)'", msg)
        mm = re.search(r"module '([\w\.]+)'", msg)
        if not mn or not mm:
            raise
        mod = importlib.import_module(mm.group(1))
        setattr(mod, mn.group(1), _stub_class(mn.group(1)))
        print('stubbed:', mn.group(1), 'on', mm.group(1))
    except ModuleNotFoundError as e:
        msg = str(e)
        mm = re.search(r"No module named '([\w\.]+)'", msg)
        if not mm:
            raise
        import sys
        import types
        fake = types.ModuleType(mm.group(1))
        sys.modules[mm.group(1)] = fake
        print('stubbed module:', mm.group(1))

if ckpt is None:
    raise SystemExit('load failed')

model = ckpt.get('model')
names = getattr(model, 'names', None) or ckpt.get('names')
print('\nv13 names (%d):' % (len(names) if names else -1))
print(names)
ta = ckpt.get('train_args') or {}
print('\nv13 train_args data/nc:', ta.get('data'), ta.get('nc'))
print('v13 ckpt keys:', sorted(ckpt.keys()))
