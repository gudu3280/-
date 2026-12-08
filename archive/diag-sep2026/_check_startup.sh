#!/bin/bash
SVC=lab-safety-backend
echo "st=$(systemctl is-active $SVC) pid=$(systemctl show -p MainPID --value $SVC)"
echo "=== 最近启动日志尾部(50行) ==="
sudo journalctl -u $SVC --since "5 min ago" --no-pager 2>/dev/null | tail -50
echo "CHECK_DONE"
