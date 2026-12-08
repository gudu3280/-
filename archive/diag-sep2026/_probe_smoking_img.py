"""探针：吸烟测试图上 吸烟/人头/安全帽 三类的原始置信度(v26 主模型 + v13 补充)与最终 detect 输出。
判定"吸烟漏检 / 未戴安全帽误报"是阈值问题还是域差距。
用法: python artifacts/tmp/_probe_smoking_img.py [图片路径]
"""
import os
import sys
os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')
BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(BASE, 'backend'))
import numpy as np
import cv2
from app.services.detector import YOLODetector
from app.config import CLASS_THRESHOLDS, CLASS_NAMES

IMG = sys.argv[1] if len(sys.argv) > 1 else (
    r'C:\Users\two\AppData\Roaming\Qoder\SharedClientCache\cache\images\695bd830'
    r'\5a76349748485045966bbc02045fbe7b-a88efabc.jpg')

img = cv2.imread(IMG)
print('img:', IMG, None if img is None else img.shape)
det = YOLODetector()
print('main provider:', det.active_provider, ' tool_session:', det.tool_session is not None)

t = det.preprocess(img)
out = np.asarray(det.session.run(det.output_names, {det.input_name: t})[0])
while out.ndim > 2:
    out = out[0]
if out.shape[0] < out.shape[1] and out.shape[0] <= 16:
    out = out.T
print('v26 out shape:', out.shape)
cs = out[:, 4:15] if out.shape[1] >= 15 else out[:, 4:]
for cid in range(cs.shape[1]):
    print(f'  v26 cls{cid:>2} {CLASS_NAMES.get(cid, "?"):>12}: raw_max={cs[:, cid].max():.3f}')

if det.tool_session is not None:
    # 与生产 _tool_supplement 同路径: v13 按其自身输入尺寸单独 letterbox 建张量
    padded, _s, _px, _py = det._letterbox(img, det.tool_input_size)
    t2 = det._format_tensor(padded)
    o2 = np.asarray(det.tool_session.run(None, {det.tool_input_name: t2})[0])
    while o2.ndim > 2:
        o2 = o2[0]
    if o2.shape[0] < o2.shape[1] and o2.shape[0] <= 16:
        o2 = o2.T
    c2 = o2[:, 4:13]
    print('v13 out shape:', o2.shape, '(0 flame,1 flipflop,2 safetyhelmet,3 multimeter,'
          '4 longnosepliers,5 screwdriver,6 wirestripper,7 fallen,8 smoking)')
    for cid in range(c2.shape[1]):
        print(f'  v13 cls{cid}: raw_max={c2[:, cid].max():.3f}')

res = det.detect(img.copy(), 0, dict(CLASS_THRESHOLDS))
print('final detect(@CLASS_THRESHOLDS):',
      [(d.class_name_zh, round(d.confidence, 2)) for d in res.detections])
low = {k: 0.15 for k in CLASS_THRESHOLDS}
res2 = det.detect(img.copy(), 8, low)
print('final detect(@0.15):',
      [(d.class_name_zh, round(d.confidence, 2)) for d in res2.detections])
print('=== PROBE_DONE ===')
