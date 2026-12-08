#!/bin/bash
# 远距离小目标漏检排查: 运行时阈值 + 板端config + ensemble加载状态 + 模型输出格式
RROOT=/home/mic-711on/shi_yan_shi_an_qun1
echo "=== 1. thresholds.json 运行时值 ==="
cat $RROOT/backend/data/thresholds.json 2>/dev/null || echo "NO_FILE(用config默认)"
echo ""
echo "=== 2. 板端 config.py 关键值 ==="
grep -nE "^(MODEL_PATH|MODEL_INPUT_SIZE|ENSEMBLE_HIRES_ENABLED|ENSEMBLE_HIRES_MODEL_PATH|ENSEMBLE_HIRES_STRIDE|ENSEMBLE_TOOL_ENABLED|ENSEMBLE_TOOL_STRIDE|ENSEMBLE_TOOL_CONF|MIN_BBOX_AREA|TEMPORAL_SMOOTHING_FRAMES|CONFIDENCE_THRESHOLD|NMS_THRESHOLD)" $RROOT/backend/app/config.py
echo ""
echo "=== 3. ensemble 加载状态 + 运行时阈值日志(最近2小时) ==="
sudo journalctl -u lab-safety-backend --since "2 hours ago" --no-pager 2>/dev/null | grep -E "高分补充模型|工具补充模型已加载|Thresholds|Detector. 加载模型|使用 CUDA|使用 TensorRT" | tail -12
echo ""
echo "=== 4. 模型输入/输出形状(end2end判别) ==="
$RROOT/backend/venv/bin/python - <<'PYEOF'
import onnxruntime as ort
import numpy as np
for name, p in [("main-640", "/home/mic-711on/shi_yan_shi_an_qun1/模型/yolov26n_best.onnx"),
                ("hires-1280", "/home/mic-711on/shi_yan_shi_an_qun1/模型/yolov26n_best_1280.onnx")]:
    try:
        s = ort.InferenceSession(p, providers=["CPUExecutionProvider"])
        i = s.get_inputs()[0]
        o = s.get_outputs()[0]
        static = all(isinstance(d, int) for d in o.shape[1:])
        actual = None
        if not static:
            dummy = np.zeros((1, 3, int(i.shape[2]), int(i.shape[3])), dtype=np.float32)
            out = s.run(None, {i.name: dummy})[0]
            actual = np.asarray(out).shape
        print(f"[{name}] input={i.shape} output_shape={o.shape} actual_out={actual}")
    except Exception as e:
        print(f"[{name}] FAIL: {repr(e)[:120]}")
PYEOF
echo "CHECK_DONE"
