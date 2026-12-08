#!/bin/bash
# 只读诊断: 板端部署版本 + 服务运行时长 + 最近检测/PLC日志 + 运行时阈值
R=/home/mic-711on/shi_yan_shi_an_qun1
echo "=== 服务状态/运行时长(判断是否已重启到新代码) ==="
systemctl is-active lab-safety-backend
systemctl show lab-safety-backend -p ActiveEnterTimestamp --value
echo
echo "=== 部署版本: plc_service_auto.py 是否含新信号控制器 ==="
grep -n "def update_from_detections\|def update_signal\|last_feed\|_signal_sync_loop" $R/backend/app/services/plc_service_auto.py | head -20
echo
echo "=== 运行时阈值 thresholds.json (smoking门禁) ==="
cat $R/backend/thresholds.json 2>/dev/null || find $R/backend -name "thresholds.json" -exec cat {} \; 2>/dev/null
echo
echo "=== 最近3分钟 检测/报警/PLC 日志 ==="
journalctl -u lab-safety-backend --since "3 min ago" --no-pager 2>/dev/null | grep -E "Infer|Alarm|PLC|Modbus|smoking|flame|fire" | tail -50
