#!/bin/bash
# 诊断"摄像头监控(detection链路)漏检"：模型原始检测 vs 阈值 vs 时序平滑
BASE=/home/mic-711on/shi_yan_shi_an_qun1
echo "=== [1] [Infer] 最近 15 条 (raw detections + 生效阈值) ==="
journalctl -u lab-safety-backend --no-pager -n 600 2>/dev/null | grep -E '\[Infer\]' | tail -15
echo ""
echo "=== [2] [Detection] 阈值更新(非默认) ==="
journalctl -u lab-safety-backend --no-pager -n 600 2>/dev/null | grep -E '\[Detection\]' | tail -8
echo ""
echo "=== [3] config.py 默认阈值/平滑/跳帧 ==="
grep -nE 'CLASS_THRESHOLDS|TEMPORAL_SMOOTHING_FRAMES|FRAME_SKIP|MODEL_PATH' $BASE/backend/app/config.py
echo ""
echo "=== [4] 推理线程是否活着(最近 infer/检测 相关日志) ==="
journalctl -u lab-safety-backend --no-pager -n 600 2>/dev/null | grep -iE 'infer|detect|摄像|error|traceback' | tail -15
echo "=== DIAG_DET_MISS_DONE ==="
