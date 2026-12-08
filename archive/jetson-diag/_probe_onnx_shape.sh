#!/bin/bash
BASE=/home/mic-711on/shi_yan_shi_an_qun1
echo "=== 部署的 ONNX 输入/输出形状 (判断静态640还是动态) ==="
cd $BASE/backend && ./venv/bin/python -c "
from app.config import MODEL_PATH, MODEL_INPUT_SIZE
import onnxruntime as ort
print('MODEL_PATH=', MODEL_PATH)
print('MODEL_INPUT_SIZE=', MODEL_INPUT_SIZE)
s = ort.InferenceSession(str(MODEL_PATH), providers=['CPUExecutionProvider'])
for i in s.get_inputs(): print('INPUT ', i.name, i.shape)
for o in s.get_outputs(): print('OUTPUT', o.name, o.shape)
"
echo ""
echo "=== 模型目录现有 onnx ==="
ls -la $BASE/模型/*.onnx 2>/dev/null
echo "=== PROBE_ONNX_SHAPE_DONE ==="
