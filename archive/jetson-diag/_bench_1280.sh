#!/bin/bash
# 1280 输入基准：Jetson CUDA 单帧耗时 + 俯拍工具在生产阈值/低阈值下是否检出
BASE=/home/mic-711on/shi_yan_shi_an_qun1
cd $BASE/backend
./venv/bin/python - <<'PY'
import time
import urllib.request
import numpy as np
import cv2
from app.services.detector import get_detector
from app.config import CLASS_THRESHOLDS

det = get_detector()
print("active_provider=", det.active_provider, " input_size=", det.input_size)

raw = urllib.request.urlopen(
    "http://127.0.0.1:8000/api/camera/d205bac8/snapshot", timeout=10).read()
frame = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
if frame is None:
    print("SNAPSHOT_DECODE_FAIL")
    raise SystemExit(1)
print("frame shape=", frame.shape, " jpeg bytes=", len(raw))

thr = dict(CLASS_THRESHOLDS)
for _ in range(3):                      # warmup
    det.detect(frame.copy(), 0, thr)

N = 30
t0 = time.perf_counter()
for i in range(N):
    det.detect(frame.copy(), i, thr)
dt = (time.perf_counter() - t0) / N * 1000
print(f"[BENCH1280] infer {dt:.1f} ms/frame  ({1000/dt:.2f} fps)  @生产阈值")

r = det.detect(frame.copy(), 0, thr)
print("[BENCH1280] 生产阈值 detections:", [(d.class_name_zh, round(d.confidence, 2)) for d in r.detections])

low = {c: 0.25 for c in range(11)}
r2 = det.detect(frame.copy(), 0, low)
print("[BENCH1280] @0.25 detections:", [(d.class_name_zh, round(d.confidence, 2)) for d in r2.detections])
PY
echo "=== BENCH1280_DONE ==="
