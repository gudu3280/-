#!/bin/bash
# 实验室后端看门狗: health 连续2次失败→重启; RSS 超软线记录/超硬线重启
# 由 lab-watchdog.timer 每分钟拉起(oneshot); 事件写 logs/watchdog.log
# 注意: 只重启 systemd 服务, 绝不动板子(nvpmodel 重启禁令)
ROOT=/home/mic-711on/shi_yan_shi_an_qun1
LOG=$ROOT/logs/watchdog.log
FAIL_STATE=/tmp/lab-watchdog-fails
UNIT=lab-safety-backend
SOFT_MB=4600   # 软线: 仅记录(实测基线 RSS≈3.2G, 软线防泄漏盲区)
HARD_MB=5500   # 硬线: 超线重启(与 unit MemoryLimit=5G 对齐, 留余量)

log(){ echo "[$(date '+%F %T')] $*" >> "$LOG"; }

# ---- 1) HTTP health (连续失败计数, 单次网络抖动不触发) ----
code=$(curl -s -o /dev/null -m 8 -w '%{http_code}' http://127.0.0.1:8000/api/health 2>/dev/null)
if [ "$code" = "200" ]; then
  echo 0 > "$FAIL_STATE" 2>/dev/null
else
  n=$(( $(cat "$FAIL_STATE" 2>/dev/null || echo 0) + 1 ))
  echo "$n" > "$FAIL_STATE" 2>/dev/null
  log "health http=$code 连续失败 $n 次"
  if [ "$n" -ge 2 ]; then
    log "ACTION: 重启 $UNIT (health 连续失败>=2)"
    sudo -n systemctl restart "$UNIT"
    echo 0 > "$FAIL_STATE" 2>/dev/null
  fi
fi

# ---- 2) RSS 水位 (仅服务 active 时检查) ----
systemctl is-active --quiet "$UNIT" || exit 0
PID=$(systemctl show -p MainPID --value "$UNIT" 2>/dev/null)
[ -n "$PID" ] && [ "$PID" != "0" ] || exit 0
RSS_KB=$(awk '/VmRSS/{print $2}' /proc/$PID/status 2>/dev/null)
RSS_MB=$(( ${RSS_KB:-0} / 1024 ))
if [ "$RSS_MB" -ge "$HARD_MB" ]; then
  log "ACTION: 重启 $UNIT (RSS=${RSS_MB}MB >= 硬线${HARD_MB}MB)"
  sudo -n systemctl restart "$UNIT"
elif [ "$RSS_MB" -ge "$SOFT_MB" ]; then
  log "WARN: RSS=${RSS_MB}MB 超软线${SOFT_MB}MB (仅记录)"
fi
exit 0
