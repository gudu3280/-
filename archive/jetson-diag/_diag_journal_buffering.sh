#!/bin/bash
# 判定「单秒多次报警」是真并发风暴还是 stdout 缓冲假象。
#
# 原理: journald 的 __REALTIME_TIMESTAMP 是「journald 收到该行」的时刻，
#       _SOURCE_REALTIME_TIMESTAMP 是「内核从源头取到」的时刻；两者都晚于真实 print 时刻。
#       若 Python stdout 被管道全缓冲(4KB)，多行会在同一次 flush 里到达 journald，
#       于是 __REALTIME_TIMESTAMP 全部相同 => 看起来像「单秒 N 次」的假风暴。
#       对照 alarms.log（logging.FileHandler 每次 emit 都 flush，时间戳真实）即可判定。
#
# 用法: python tools/_rexec.py 192.168.10.36 mic-711on deploy/jetson/_diag_journal_buffering.sh
# 只读诊断，不重启服务。
set -u
RROOT=/home/mic-711on/shi_yan_shi_an_qun1
UNIT=lab-safety-backend.service

echo "=== [1] 服务是否设置 PYTHONUNBUFFERED (未设 => stdout 全缓冲) ==="
systemctl cat $UNIT 2>/dev/null | grep -Ei 'Environment|ExecStart|StandardOutput' | sed 's/^/  /'
PID=$(systemctl show $UNIT -p MainPID --value 2>/dev/null)
echo "  MainPID=$PID"
if [ -n "${PID:-}" ] && [ "$PID" != "0" ]; then
  echo "  进程环境变量中的 PYTHON*:"
  sudo tr '\0' '\n' < /proc/$PID/environ 2>/dev/null | grep -i '^PYTHON' | sed 's/^/    /'
  echo "    (以上为空 => 未设 PYTHONUNBUFFERED => 管道全缓冲成立)"
  echo "  stdout 指向:"
  sudo ls -l /proc/$PID/fd/1 2>/dev/null | sed 's/^/    /'
fi

echo ""
echo "=== [2] journal 双时间戳对照 (最近30条 '报警触发') ==="
echo "  recv_epoch_us  src_epoch_us   recv-src(ms)  文本"
sudo journalctl -u $UNIT --since "30 min ago" -o json --no-pager 2>/dev/null \
  | grep '报警触发' | tail -30 \
  | python3 -c '
import sys, json
for line in sys.stdin:
    try:
        j = json.loads(line)
    except Exception:
        continue
    r = j.get("__REALTIME_TIMESTAMP")
    s = j.get("_SOURCE_REALTIME_TIMESTAMP")
    msg = j.get("MESSAGE", "").strip()[:48]
    if r and s:
        print(f"  {r}  {s}  {(int(r)-int(s))/1000:9.1f}  {msg}")
    else:
        print(f"  {r}  {s or \"-\":>16}  {\"-\":>9}  {msg}")
'

echo ""
echo "=== [3] 真实触发频率: alarms.log 每分钟条数 (最近12分钟) ==="
awk -F, '{print substr($1,1,16)}' "$RROOT/logs/alarms.log" 2>/dev/null \
  | tail -400 | uniq -c | tail -12 | sed 's/^/  /'

echo ""
echo "=== [4] journal 每分钟条数 (对照 [3], 若两者总量一致 => 仅时间戳聚集, 非风暴) ==="
sudo journalctl -u $UNIT --since "30 min ago" --no-pager 2>/dev/null \
  | grep '报警触发' | awk '{print $1,$2,substr($3,1,5)}' \
  | uniq -c | tail -12 | sed 's/^/  /'

echo ""
echo "=== [5] PLC 实际下发次数 (真风暴会在这里暴露) ==="
sudo journalctl -u $UNIT --since "30 min ago" --no-pager 2>/dev/null > /tmp/_plclog.txt
echo "  已发送到PLC   = $(grep -c '已发送到PLC' /tmp/_plclog.txt)"
echo "  PLC发送失败   = $(grep -c 'PLC发送失败' /tmp/_plclog.txt)"
echo "  PLC通信错误   = $(grep -c 'PLC通信错误' /tmp/_plclog.txt)"
echo "  告警超时停止  = $(grep -c '告警超时' /tmp/_plclog.txt)"
echo "  PLC下发按分钟:"
grep '已发送到PLC' /tmp/_plclog.txt | awk '{print $1,$2,substr($3,1,5)}' \
  | uniq -c | tail -10 | sed 's/^/    /'

echo ""
echo "=== [6] alarms.log 与 journal 同窗口总量对账 ==="
SINCE=$(date -d '30 minutes ago' '+%Y-%m-%d %H:%M:%S')
FILE_N=$(awk -v s="$SINCE" 'substr($0,1,19) >= s' "$RROOT/logs/alarms.log" 2>/dev/null | wc -l)
JRN_N=$(grep -c '报警触发' /tmp/_plclog.txt)
echo "  窗口起点      = $SINCE"
echo "  alarms.log条数= $FILE_N"
echo "  journal条数   = $JRN_N"
if [ "$FILE_N" -gt 0 ] && [ "$JRN_N" -gt 0 ]; then
  echo "  比值(journal/file) = $(awk -v a="$JRN_N" -v b="$FILE_N" 'BEGIN{printf "%.2f",a/b}')"
  echo "  判读: ≈1.00 => 无重复触发, journal 单秒多条纯属缓冲聚集;"
  echo "        >>1  => 存在 print 了但没写文件的触发路径, 需继续深挖。"
fi
echo "=== DIAG_JOURNAL_DONE ==="
