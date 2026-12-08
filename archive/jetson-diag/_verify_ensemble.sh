#!/bin/bash
# 板端验证 ensemble: v13 工具补充模型是否加载 + 俯拍帧能否检出万用表 + 安全类不变 + 设备耗时
BASE=/home/mic-711on/shi_yan_shi_an_qun1
cd $BASE/backend || exit 1
./venv/bin/python - <<'PY'
import time
import urllib.request
import numpy as np
import cv2
from app.services.detector import get_detector
from app.config import CLASS_THRESHOLDS, ENSEMBLE_TOOL_STRIDE
det = get_detector()
print("main provider:", det.active_provider, " tool_session:", det.tool_session is not None)
raw = urllib.request.urlopen(
    "http://127.0.0.1:8000/api/camera/d205bac8/snapshot", timeout=10).read()
frame = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
print("frame", frame.shape)
res = det.detect(frame.copy(), 0, dict(CLASS_THRESHOLDS))
print("detect:", [(d.class_name_zh, round(d.confidence, 2)) for d in res.detections])
thr = dict(CLASS_THRESHOLDS)
for i in range(3):
    det.detect(frame.copy(), i, thr)
t0 = time.perf_counter(); N = 20
for i in range(N):
    det.detect(frame.copy(), i, thr)
print(f"[ensemble] device detect {(time.perf_counter() - t0) / N * 1000:.1f} ms/帧 "
      f"stride={ENSEMBLE_TOOL_STRIDE}")
PY
echo "--- service journal (ensemble load line) ---"
journalctl -u lab-safety-backend --since "-5 min" --no-pager 2>/dev/null | grep -i "ensemble" | tail -5
echo "=== VERIFY_ENSEMBLE_DONE ==="
