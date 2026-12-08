"""本地自检 ensemble：v26(安全类)+v13(工具补充) 融合后的检出与耗时。
用法(仓库根): python artifacts/tmp/_test_ensemble.py
"""
import os
import sys
import time
os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')
BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(BASE, 'backend'))
import cv2  # noqa: E402
from app.services.detector import YOLODetector  # noqa: E402
from app.config import CLASS_THRESHOLDS, ENSEMBLE_TOOL_STRIDE  # noqa: E402

IMGS = ['image.png', '95c2a1750db4371b541f58891e7126c2.jpg',
        'aa8a8e054f4c5c4b396e1a35d09021f0.jpg']

det = YOLODetector()
print("main provider:", det.active_provider, " tool_session:", det.tool_session is not None)

for p in IMGS:
    img = cv2.imread(os.path.join(BASE, p))
    if img is None:
        print(p, 'read fail'); continue
    res = det.detect(img.copy(), 0, dict(CLASS_THRESHOLDS))
    dets = [(d.class_name_zh, round(d.confidence, 2)) for d in res.detections]
    print(f"\n{p}: {dets}")

# ensemble 耗时(本地CPU, 仅看相对单模型倍数; 板端绝对值另测)
img = cv2.imread(os.path.join(BASE, 'image.png'))
thr = dict(CLASS_THRESHOLDS)
for i in range(3):
    det.detect(img.copy(), i, thr)
t0 = time.perf_counter(); N = 20
for i in range(N):
    det.detect(img.copy(), i, thr)
print(f"\n[ensemble] detect {((time.perf_counter() - t0) / N * 1000):.1f} ms/帧 (stride="
      f"{ENSEMBLE_TOOL_STRIDE})")
print("=== ENSEMBLE_TEST_DONE ===")
