#!/bin/bash
# 查最近3分钟板端后端的 PLC 写入/报警/检测日志 (只读诊断)
echo "=== journalctl lab-safety-backend (last 3 min, PLC/Alarm/Infer) ==="
journalctl -u lab-safety-backend --since "3 min ago" --no-pager 2>/dev/null \
  | grep -E "Modbus|PLC|Alarm|Infer" | tail -40
echo
echo "=== 当前服务状态 ==="
systemctl is-active lab-safety-backend
