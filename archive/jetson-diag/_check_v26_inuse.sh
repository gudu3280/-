#!/bin/bash
# 板端确认: v26 是否在用 + 三条路各自模型 + v26 主路(640)单独出框能力
cd /home/mic-711on/shi_yan_shi_an_qun1/backend || exit 1
./venv/bin/python - <<'PY'
import urllib.request, numpy as np, cv2
from app.services.detector import get_detector
from app.config import CLASS_NAMES, CLASS_NAMES_ZH, CLASS_THRESHOLDS
det = get_detector()
zh = lambda i: CLASS_NAMES_ZH.get(CLASS_NAMES.get(i, ''), str(i))

print("=== 三条路各自加载的模型 ===")
print("主路(v26)   session:", det.session is not None, " model:", getattr(det, 'model_path', '?'), " size:", det.input_size, " provider:", det.active_provider)
print("高分路(v26) session:", det.hires_session is not None, " size:", det.hires_input_size)
print("v13路       session:", det.tool_session is not None, " size:", det.tool_input_size)

raw = urllib.request.urlopen("http://127.0.0.1:8000/api/camera/d205bac8/snapshot", timeout=10).read()
frame = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
print("frame:", None if frame is None else frame.shape)
if frame is None:
    raise SystemExit("抓帧失败")

# === 只跑 v26 主路(640), 不经 v13/高分融合 ===
t = det.preprocess(frame.copy())
out = det.session.run(det.output_names, {det.input_name: t})[0]
main_only = det.postprocess(out, class_thresholds=dict(CLASS_THRESHOLDS))
print("=== v26 主路(640) 单独检出 ===")
print("  ", [(d.class_name_zh, round(d.confidence, 3)) for d in main_only])

# v26 主路原始最高分(不过阈值), 看模型到底有没有响应
pred = np.asarray(out)
while pred.ndim > 2:
    pred = pred[0]
if pred.shape[0] < pred.shape[1] and pred.shape[0] <= 16:
    pred = pred.T
cs = pred[:, 4:15] if pred.shape[1] >= 15 else pred[:, 4:]
print("  v26 主路各类原始最高分:", {zh(c): round(float(cs[:, c].max()), 3) for c in range(cs.shape[1])})

# === 完整 detect(三路融合) ===
res = det.detect(frame.copy(), 0, dict(CLASS_THRESHOLDS))
print("=== 完整 detect(三路融合) ===")
print("  ", [(d.class_name_zh, round(d.confidence, 3)) for d in res.detections])
print("DONE")
PY
