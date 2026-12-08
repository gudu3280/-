#!/bin/bash
# ensemble 生产加载确认 + 实际推理诊断样本
RROOT=/home/mic-711on/shi_yan_shi_an_qun1
echo "=== A. ensemble 加载确认(24h 启动日志) ==="
sudo journalctl -u lab-safety-backend --since "24 hours ago" --no-pager 2>/dev/null | grep -E "高分补充模型|工具补充模型已加载|ensemble.*(失败|不存在)" | tail -6
echo ""
echo "=== B. 最近 [Infer] 诊断样本(30min) ==="
sudo journalctl -u lab-safety-backend --since "30 min ago" --no-pager 2>/dev/null | grep "\[Infer\]" | tail -6
echo ""
echo "=== C. FRAME_SKIP / AUTO_DETECT ==="
grep -nE "^(FRAME_SKIP|AUTO_DETECT_ENABLED)" $RROOT/backend/app/config.py
echo "VERIFY_DONE"
