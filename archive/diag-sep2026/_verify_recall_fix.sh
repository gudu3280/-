#!/bin/bash
# 部署后验证: ensemble 加载/阈值生效/高分路实际检出
SVC=lab-safety-backend
sleep 15
echo "=== 启动日志(模型/阈值/ensemble/异常) ==="
sudo journalctl -u $SVC --since "5 min ago" --no-pager 2>/dev/null | grep -E "加载模型|高分补充模型|工具补充模型已加载|Thresholds|使用 CUDA|使用 TensorRT|startup complete|Traceback|推理异常" | tail -15
echo ""
echo "=== GET thresholds(重启后内存值) ==="
curl -s http://127.0.0.1:8000/api/detection/thresholds
echo ""
echo "=== 运行日志样本(AutoDetect/Infer/高分路) ==="
sudo journalctl -u $SVC --since "3 min ago" --no-pager 2>/dev/null | grep -E "无头检测|Infer|高分路" | tail -12
echo "VERIFY_DONE"
