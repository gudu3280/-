#!/bin/bash
# 报警风暴诊断：从 alarms.log 与 journal 还原每条报警的 camera_id/confidence/时间戳，
# 判定同秒多次触发是「多线程竞态」还是「多 camera_id 各自独立放行」，并核对是否误报。
#
# 用法: python tools/_rexec.py 192.168.10.36 mic-711on deploy/jetson/_diag_alarm_storm.sh
# 只读诊断，不重启服务、不改配置。
set -u
RROOT=/home/mic-711on/shi_yan_shi_an_qun1
LOG=$RROOT/logs/alarms.log

echo "=== [1] alarms.log 概况 ==="
if [ -f "$LOG" ]; then
  echo "  路径 = $LOG"
  echo "  行数 = $(wc -l < "$LOG")"
  echo "  大小 = $(stat -c %s "$LOG") bytes"
  echo "  最早 = $(head -1 "$LOG" | cut -c1-19)"
  echo "  最新 = $(tail -1 "$LOG" | cut -c1-19)"
else
  echo "  [WARN] 日志不存在: $LOG"
fi

echo ""
echo "=== [2] 最近 25 条报警明细 (Type/Level/Camera/Confidence) ==="
tail -25 "$LOG" 2>/dev/null | sed 's/^/  /'

echo ""
echo "=== [3] 按 Camera 分组计数 (最近 300 条) ==="
tail -300 "$LOG" 2>/dev/null | grep -o 'Camera: [^,]*' | sort | uniq -c | sort -rn | sed 's/^/  /'

echo ""
echo "=== [4] 按 Type 分组计数 (最近 300 条) ==="
tail -300 "$LOG" 2>/dev/null | grep -o 'Type: [^,]*' | sort | uniq -c | sort -rn | sed 's/^/  /'

echo ""
echo "=== [5] 跌倒类置信度分布 (最近 300 条, 判断是否低置信度误报) ==="
tail -300 "$LOG" 2>/dev/null | grep '跌倒' | grep -o 'Confidence: [0-9.]*' \
  | awk '{c=$2; n++; s+=c; if(c<mn||n==1)mn=c; if(c>mx)mx=c}
         END{if(n>0)printf "  样本=%d  min=%.2f  avg=%.2f  max=%.2f\n",n,mn,s/n,mx; else print "  无跌倒记录"}'

echo ""
echo "=== [6] 同一秒内重复触发统计 (最近 300 条) ==="
tail -300 "$LOG" 2>/dev/null | cut -c1-19 | sort | uniq -c \
  | awk '$1>1{n++; if($1>mx)mx=$1; s+=$1} END{
      if(n>0) printf "  出现重复的秒数=%d  单秒最大条数=%d  重复秒累计条数=%d\n",n,mx,s;
      else print "  无同秒重复（冷却生效正常）"}'
echo "  重复最严重的前 8 秒:"
tail -300 "$LOG" 2>/dev/null | cut -c1-19 | sort | uniq -c | sort -rn \
  | awk '$1>1' | head -8 | sed 's/^/    /'

echo ""
echo "=== [7] 活跃并发检测链路 (决定竞态来源) ==="
echo "  后端 WebSocket 连接数:"
sudo ss -tnp 2>/dev/null | grep -c ':8000' | sed 's/^/    estab_to_8000=/'
echo "  无头检测线程 (autodet-*):"
PID=$(systemctl show lab-safety-backend.service -p MainPID --value 2>/dev/null)
echo "    MainPID=$PID"
if [ -n "${PID:-}" ] && [ "$PID" != "0" ]; then
  ls /proc/$PID/task 2>/dev/null | wc -l | sed 's/^/    线程总数=/'
  for t in /proc/$PID/task/*/comm; do
    cat "$t" 2>/dev/null
  done | grep -E 'autodet|detect|tool|stream|infer' | sort | uniq -c | sort -rn | sed 's/^/    /'
fi

echo ""
echo "=== [8] journal 中同秒报警触发次数 (最近10分钟, 交叉验证) ==="
sudo journalctl -u lab-safety-backend.service --since "10 min ago" --no-pager 2>/dev/null \
  | grep '报警触发' | awk '{print $1,$2,$3}' | sort | uniq -c | sort -rn | head -10 | sed 's/^/  /'

echo ""
echo "=== [9] 当前活跃检测流 (auto_detection 让位判据) ==="
curl -s --max-time 8 http://localhost:8000/api/detection/status 2>/dev/null | head -c 400; echo ""
echo "=== DIAG_ALARM_DONE ==="
