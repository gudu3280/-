#!/bin/bash
# 板端实时帧 raw 探针: 主模型(1280)与 v13(640 独立张量)各路原始最高分 + 最终 detect, 区分"场景无目标"与"链路bug"
BASE=/home/mic-711on/shi_yan_shi_an_qun1
cd $BASE/backend || exit 1
./venv/bin/python - <<'PY'
import urllib.request
import numpy as np
import cv2
from app.services.detector import get_detector
from app.config import CLASS_THRESHOLDS, CLASS_NAMES
det = get_detector()
raw = urllib.request.urlopen("http://127.0.0.1:8000/api/camera/d205bac8/snapshot", timeout=10).read()
img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
print("frame", img.shape)
t = det.preprocess(img)
out = np.asarray(det.session.run(det.output_names, {det.input_name: t})[0])
while out.ndim > 2:
    out = out[0]
if out.shape[0] < out.shape[1] and out.shape[0] <= 16:
    out = out.T
cs = out[:, 4:15]
print("v26@1280 raw top:", sorted(
    ((round(float(cs[:, c].max()), 3), CLASS_NAMES.get(c)) for c in range(cs.shape[1])),
    reverse=True)[:4])
if det.tool_session is not None:
    padded, scale, px, py = det._letterbox(img, det.tool_input_size)
    t2 = det._format_tensor(padded)
    o2 = np.asarray(det.tool_session.run(None, {det.tool_input_name: t2})[0])
    while o2.ndim > 2:
        o2 = o2[0]
    if o2.shape[0] < o2.shape[1] and o2.shape[0] <= 16:
        o2 = o2.T
    c2 = o2[:, 4:13]
    n9 = {0: 'flame', 1: 'flipflop', 2: 'safetyhelmet', 3: 'multimeter', 4: 'longnosepliers',
          5: 'screwdriver', 6: 'wirestripper', 7: 'fallen', 8: 'smoking'}
    print("v13@640 raw top:", sorted(
        ((round(float(c2[:, c].max()), 3), n9[c]) for c in range(9)), reverse=True)[:4])
res = det.detect(img.copy(), 0, dict(CLASS_THRESHOLDS))
print("detect:", [(d.class_name_zh, round(d.confidence, 2)) for d in res.detections])
print("=== PROBE_LIVE_RAW_DONE ===")
PY
