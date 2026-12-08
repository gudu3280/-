#!/bin/bash
# 只读诊断2: 相机/auto-detect 存活 + D680 何时被写1 + alarm_service 有无串写 + 原始近况日志
R=/home/mic-711on/shi_yan_shi_an_qun1
echo "=== 已连接相机 + auto-detect 线程 ==="
curl -s -A "curl/8.0" http://127.0.0.1:8000/api/camera/list 2>/dev/null | python3 -c "import sys,json; d=json.load(sys.stdin); [print(c.get('camera_id'),c.get('status'),c.get('rtsp_url','')[-30:]) for c in (d.get('cameras') or d if isinstance(d,list) else d.get('cameras',[]))]" 2>/dev/null || curl -s -A "curl/8.0" http://127.0.0.1:8000/api/camera/list
echo
echo "=== 后端进程内的 autodet/infer 线程 (py-spy 无则看 /proc) ==="
PID=$(systemctl show lab-safety-backend -p MainPID --value)
echo "MainPID=$PID"
ls /proc/$PID/task 2>/dev/null | wc -l | xargs echo "线程数:"
echo
echo "=== 部署版 alarm_service 是否仍有写PLC路径(串写嫌疑) ==="
grep -n "send_alarm\|plc_service\|set_signal\|update_signal\|_send_to_plc\|D680\|smoking" $R/backend/app/services/alarm_service.py | head -30
echo
echo "=== 最近一次 smoking/D680 写入日志 (回溯怎么变1的) ==="
journalctl -u lab-safety-backend --since "60 min ago" --no-pager 2>/dev/null | grep -E "smoking|D680|PLC-Sig|AlarmService|type=3" | tail -30
echo
echo "=== 原始最近25行日志(不grep, 看真实活动) ==="
journalctl -u lab-safety-backend --no-pager 2>/dev/null | tail -25
