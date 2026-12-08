#!/bin/bash
# 最新进程(68789)的吸烟/工具/FP-Gate 观测
echo "=== 最近15分钟 检出/拦截样本 ==="
sudo journalctl -u lab-safety-backend --since "15 min ago" --no-pager 2>/dev/null | grep -E "Infer|FP-Gate" | grep -vE "detections=\[\]" | tail -12
echo "--- (空则说明该时段无检出事件) ---"
echo "LATEST_DONE"
