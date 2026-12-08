#!/bin/bash
# 只读诊断3: 磁盘代码新旧判定 + pycache陈旧 + mtime vs 服务启动时刻
R=/home/mic-711on/shi_yan_shi_an_qun1/backend/app
echo "=== 服务启动时刻 ==="
systemctl show lab-safety-backend -p ActiveEnterTimestamp --value
echo
echo "=== alarm_service.py 磁盘新旧标记 ==="
echo "[旧标记] 已发送到PLC:"; grep -n "已发送到PLC" $R/services/alarm_service.py
echo "[新标记] 信号控制器电平驱动:"; grep -n "信号控制器\|已改由" $R/services/alarm_service.py
echo
echo "=== detection.py / auto_detection.py 是否已喂 update_from_detections ==="
grep -n "update_from_detections" $R/routers/detection.py $R/services/auto_detection.py
echo
echo "=== plc_service_auto.py 新控制器标记 ==="
grep -n "update_from_detections\|_commit_worker\|last_feed\|stale" $R/services/plc_service_auto.py | head
echo
echo "=== 关键文件 mtime (对比启动时刻 09:45:34) ==="
stat -c '%y %n' $R/services/alarm_service.py $R/services/plc_service_auto.py $R/routers/detection.py $R/services/auto_detection.py $R/config.py
echo
echo "=== __pycache__ .pyc mtime (陈旧pyc会覆盖新.py?) ==="
ls -la --time-style=full-iso $R/services/__pycache__/alarm_service*.pyc $R/services/__pycache__/plc_service_auto*.pyc $R/routers/__pycache__/detection*.pyc 2>/dev/null
