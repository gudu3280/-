#!/bin/bash
# 确认"运行中的服务"是否同时加载了 v26 + v13 两个模型(ensemble 生效的铁证):
# 直接查服务进程 /proc/<pid>/maps 里是否映射了两个 onnx 文件。
PID=$(systemctl show -p MainPID --value lab-safety-backend)
echo "service MainPID=$PID"
echo "--- maps 中 yolov26n(主模型) 映射数 ---"
grep -c "yolov26n_best.onnx" /proc/$PID/maps 2>/dev/null || echo 0
echo "--- maps 中 yolov13n(工具补充) 映射数 ---"
grep -c "yolov13n_best.onnx" /proc/$PID/maps 2>/dev/null || echo 0
echo "--- journal: ensemble 加载行 ---"
journalctl -u lab-safety-backend --since "-15 min" --no-pager 2>/dev/null | grep -iE "ensemble|工具补充" | tail -3
echo "=== CHECK_SERVICE_ENSEMBLE_DONE ==="
