#!/usr/bin/env python3
import sys
sys.path.insert(0, "/home/orangepi/Desktop/shi_yan_shi_an_qun1/backend/venv/lib/python3.10/site-packages")

from rknn.api import RKNN

ONNX_MODEL = "/home/orangepi/Desktop/shi_yan_shi_an_qun1/模型/yolov13n_best.onnx"
RKNN_MODEL = "/home/orangepi/Desktop/shi_yan_shi_an_qun1/模型/yolov13n_rk3588.rknn"

def main():
    print("[Convert] Creating RKNN instance...")
    rknn = RKNN()
    
    print("[Convert] Configuring for RK3588...")
    rknn.config(mean_values=[[0, 0, 0]], std_values=[[255, 255, 255]], target_platform="rk3588")
    
    print(f"[Convert] Loading ONNX: {ONNX_MODEL}")
    ret = rknn.load_onnx(model=ONNX_MODEL)
    if ret != 0:
        print(f"[Convert] Load failed: {ret}")
        return False
    
    print("[Convert] Building RKNN model...")
    ret = rknn.build(do_quantization=False)
    if ret != 0:
        print(f"[Convert] Build failed: {ret}")
        return False
    
    print(f"[Convert] Exporting to: {RKNN_MODEL}")
    ret = rknn.export_rknn(RKNN_MODEL)
    if ret != 0:
        print(f"[Convert] Export failed: {ret}")
        return False
    
    print("[Convert] SUCCESS!")
    rknn.release()
    return True

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
