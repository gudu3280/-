#!/bin/bash
# 同帧 A/B：1280(生产) vs 640 原始置信度，判定"1280输入"是否导致置信度崩塌
BASE=/home/mic-711on/shi_yan_shi_an_qun1
cd $BASE/backend
./venv/bin/python - <<'PY'
import time
import urllib.request
import numpy as np
import cv2
from app.services.detector import get_detector, YOLODetector
from app.config import CLASS_THRESHOLDS, CLASS_NAMES, CLASS_NAMES_ZH

NC = len(CLASS_NAMES)
det = get_detector()   # 生产 = 1280
print("prod input_size=", det.input_size, " provider=", det.active_provider)

raw = urllib.request.urlopen(
    "http://127.0.0.1:8000/api/camera/d205bac8/snapshot", timeout=10).read()
frame = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
print("frame", frame.shape)


def raw_top(d, k=6):
    t = d.preprocess(frame)
    out = np.asarray(d.session.run(d.output_names, {d.input_name: t})[0])
    while out.ndim > 2:
        out = out[0]
    if out.shape[0] in (4 + NC, 5 + NC) and out.shape[1] not in (4 + NC, 5 + NC):
        out = out.T
    cs = out[:, -NC:]
    cmax = cs.max(axis=0)
    order = np.argsort(cmax)[::-1][:k]
    return [(CLASS_NAMES_ZH.get(CLASS_NAMES.get(int(c), ''), CLASS_NAMES.get(int(c), c)),
             round(float(cmax[c]), 3)) for c in order]


print("[AB] 1280 raw top:", raw_top(det))
print("[AB] 1280 @生产阈值 detections:",
      [(d.class_name_zh, round(d.confidence, 2))
       for d in det.detect(frame.copy(), 0, dict(CLASS_THRESHOLDS)).detections])

d640 = YOLODetector("/home/mic-711on/shi_yan_shi_an_qun1/模型/yolov26n_best.onnx")
d640.input_size = 640
print("[AB] 640 raw top:", raw_top(d640))
print("[AB] 640 @生产阈值 detections:",
      [(d.class_name_zh, round(d.confidence, 2))
       for d in d640.detect(frame.copy(), 0, dict(CLASS_THRESHOLDS)).detections])

thr = dict(CLASS_THRESHOLDS)
for _ in range(3):
    det.detect(frame.copy(), 0, thr)
t0 = time.perf_counter()
N = 20
for i in range(N):
    det.detect(frame.copy(), i, thr)
print(f"[AB] 1280 infer {(time.perf_counter() - t0) / N * 1000:.1f} ms/frame")
PY
echo "=== AB_DONE ==="
