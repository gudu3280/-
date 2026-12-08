#!/bin/bash
# 检查板端模型文件与 config 状态(双分辨率融合部署前)
echo "== onnx files =="
find /home/mic-711on -maxdepth 4 -name "*.onnx" 2>/dev/null | grep -E "yolov26n_best|yolov13n_best" | xargs -r ls -la
echo "== config MODEL/ENSEMBLE =="
CFG=$(find /home/mic-711on -maxdepth 5 -name config.py -path "*backend*" 2>/dev/null | head -1)
echo "cfg: $CFG"
grep -nE "MODEL_PATH|MODEL_INPUT_SIZE|ENSEMBLE_HIRES" "$CFG"
echo "== detector hires present? =="
DET=$(dirname "$CFG")/services/detector.py
grep -c "hires" "$DET"
echo "DONE"
