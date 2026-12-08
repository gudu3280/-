#!/bin/bash
# 板端运行 snapshot 取帧+直接推理验证：隔离 RGB/BGR 通道顺序 × 640/1280 + SAHI，看真实俯拍帧工具检出
BASE=/home/mic-711on/shi_yan_shi_an_qun1
cd $BASE
VERIFY_BASE=$BASE CAM_ID=d205bac8 BACKEND=http://127.0.0.1:8000 \
  ./backend/venv/bin/python $BASE/_verify_snapshot_infer.py
echo "=== RUN_DONE ==="
