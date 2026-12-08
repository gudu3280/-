#!/bin/bash
# 模型切换后验证：确认新权重已加载、类别映射生效、无异常、推理真在跑、报警频率合理
#
# 用法: python tools/_rexec.py 192.168.10.36 mic-711on deploy/jetson/_verify_model_switch.sh
#
# 设计要点:
#   所有日志窗口以「本次服务启动时刻」为起点，而不是固定的 "5 min ago" —— 否则会把
#   重启前旧进程(旧模型)的日志混进来，导致误判新模型的行为。
#   检测器是懒加载的：重启后若无人开流、无头检测也未触发，[2] 会是空的、GPU 为 0%，
#   这属于正常而非故障，需靠 [6] 的多次采样与 [7] 的报警产出来判断是否真的在推理。
# 只读诊断，不重启服务、不改配置。
set -u
RROOT=/home/mic-711on/shi_yan_shi_an_qun1
API=http://localhost:8000
UNIT=lab-safety-backend.service
LOG=$RROOT/logs/alarms.log

START=$(systemctl show $UNIT -p ActiveEnterTimestamp --value 2>/dev/null)
PID=$(systemctl show $UNIT -p MainPID --value 2>/dev/null)
SINCE=$(date -d "$START" '+%Y-%m-%d %H:%M:%S' 2>/dev/null)
echo "=== [0] 本次运行标识 ==="
echo "  启动时刻 = $START  (窗口起点 $SINCE)"
echo "  MainPID  = $PID"
echo "  is-active= $(systemctl is-active $UNIT)"

echo ""
echo "=== [1] 模型文件与配置 ==="
ls -la "$RROOT/模型/"*.onnx 2>/dev/null | awk '{printf "  %10d  %s\n",$5,$9}'
echo "  config.py MODEL_PATH:"
grep -n 'MODEL_PATH = ' "$RROOT/backend/app/config.py" | sed 's/^/    /'
echo "  labels.yaml names:"
awk '/^names:/{f=1;next} f&&/^[a-z_]+:/{f=0} f&&/^  [0-9]+:/{print "    "$0}' "$RROOT/labels.yaml"

echo ""
echo "=== [2] 本次启动以来的 Detector/模型/provider 日志 ==="
sudo journalctl -u $UNIT --since "$START" --no-pager 2>/dev/null > /tmp/_mslog.txt
echo "  日志总行数 = $(wc -l < /tmp/_mslog.txt)"
grep -E 'Detector|provider|CUDA|TensorRT|onnx|ONNX|AutoDetect|加载|模型|InferenceSession' /tmp/_mslog.txt \
  | tail -20 | sed 's/^/  /'
echo "  (若为空 => 检测器尚未实例化，属懒加载，见 [6]/[7] 判断是否真在推理)"

echo ""
echo "=== [3] 异常计数 (本次启动以来) ==="
echo "  ERROR     = $(grep -c 'ERROR' /tmp/_mslog.txt)"
echo "  Traceback = $(grep -c 'Traceback' /tmp/_mslog.txt)"
echo "  异常尾部(若有):"
grep -E 'ERROR|Traceback|FileNotFound|No such file|shape|Invalid|Failed' /tmp/_mslog.txt \
  | tail -6 | sed 's/^/    /'

echo ""
echo "=== [4] 报警链路输出 (仅新进程) ==="
grep '报警触发' /tmp/_mslog.txt | tail -8 | sed 's/^/  /'
echo "  本次启动以来 print 报警触发次数 = $(grep -c '报警触发' /tmp/_mslog.txt)"

echo ""
echo "=== [5] /api/system/info 推理后端 ==="
curl -s --max-time 8 $API/api/system/info > /tmp/_sysinfo.json 2>/dev/null
python3 - <<'PYEOF'
import json
try:
    j = json.load(open("/tmp/_sysinfo.json"))
except Exception as e:
    print("  [WARN] 解析失败:", e)
    raise SystemExit(0)
print("  top keys =", list(j.keys()))
for k in ("inference", "model", "detector", "gpu", "npu"):
    if k in j:
        print(f"  {k} =", json.dumps(j[k], ensure_ascii=False)[:500])
mem = j.get("memory") or {}
if mem:
    print(f"  memory   = used {mem.get('used_mb')}MB / {mem.get('total_mb')}MB ({mem.get('usage_percent')}%)")
PYEOF

echo ""
echo "=== [6] GPU 负载采样 (每0.7s x 8，判断是否真在推理) ==="
printf "  "
for i in $(seq 8); do
  awk '{printf "%.0f%% ",$1/10}' /sys/devices/gpu.0/load 2>/dev/null
  sleep 0.7
done
echo ""
echo "  loadavg = $(cat /proc/loadavg)"
echo "  Memory  = $(systemctl show $UNIT -p MemoryCurrent --value 2>/dev/null)"
if [ -n "${PID:-}" ] && [ "$PID" != "0" ]; then
  echo "  线程总数 = $(ls /proc/$PID/task 2>/dev/null | wc -l)"
  echo "  无头检测线程:"
  for t in /proc/$PID/task/*/comm; do cat "$t" 2>/dev/null; done \
    | grep -E 'autodet' | sort | uniq -c | sed 's/^/    /'
fi

echo ""
echo "=== [7] 本次启动以来的报警产出 (alarms.log, 时间戳真实) ==="
if [ -f "$LOG" ]; then
  N=$(awk -v s="$SINCE" 'substr($0,1,19) >= s' "$LOG" 2>/dev/null | wc -l)
  echo "  条数 = $N"
  echo "  按类型:"
  awk -v s="$SINCE" 'substr($0,1,19) >= s' "$LOG" 2>/dev/null \
    | grep -o 'Type: [^,]*' | sort | uniq -c | sort -rn | sed 's/^/    /'
  echo "  按分钟:"
  awk -v s="$SINCE" 'substr($0,1,19) >= s' "$LOG" 2>/dev/null \
    | awk -F, '{print substr($1,1,16)}' | uniq -c | sed 's/^/    /'
  echo "  最近 6 条明细:"
  awk -v s="$SINCE" 'substr($0,1,19) >= s' "$LOG" 2>/dev/null | tail -6 | sed 's/^/    /'
else
  echo "  [WARN] 日志不存在: $LOG"
fi

echo ""
echo "=== [8] 摄像头状态 ==="
curl -s --max-time 8 $API/api/camera/list 2>/dev/null | python3 -c '
import sys, json
try:
    cams = json.load(sys.stdin).get("cameras", [])
except Exception as e:
    print("  [WARN]", e)
    raise SystemExit(0)
for c in cams:
    # Python3.8 不允许 f-string 表达式内含反斜杠/嵌套引号，改用 % 格式化
    print("  %s  %s  %s" % (c.get("id"), c.get("status"), c.get("connected_at")))
'
echo "=== VERIFY_MODEL_DONE ==="
