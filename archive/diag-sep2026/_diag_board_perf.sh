#!/bin/bash
# Jetson Orin Nano 性能瓶颈诊断 (只读): 内存/GPU/管线活性/温度
GPU=/sys/devices/platform/17000000.ga10b/devfreq/17000000.ga10b

echo "===== 1. 内存总览 ====="
free -m | sed 's/^/  /'
SWAP=$(free -m | awk '/Swap/{print $3}')
echo "  swap已用=${SWAP}MB"

echo ""
echo "===== 2. 内存 TOP10 进程 (RSS_MB | %MEM | %CPU | 线程nlwp) ====="
ps -eo pid,comm,nlwp,pcpu,pmem,rss --sort=-rss | head -11 | awk 'NR==1{printf "  %-8s %-18s %-6s %-7s %-6s %s\n",$1,$2,$3,$4,$5,"RSS_MB"} NR>1{printf "  %-8s %-18s %-6s %-7s %-6s %d\n",$1,$2,$3,$4,$5,$6/1024}'

echo ""
echo "===== 3. backend 进程详情 ====="
PID=$(systemctl show -p MainPID --value lab-safety-backend 2>/dev/null)
echo "  MainPID=$PID active=$(systemctl is-active lab-safety-backend)"
[ -n "$PID" ] && [ "$PID" != "0" ] && ps -o pid,%cpu,%mem,nlwp,etime,rss -p "$PID" | sed 's/^/  /'

echo ""
echo "===== 4. GPU 负载/频率 连续采样(6次x0.5s) ====="
echo "  cur_freq_MHz  load_千分比(≈百分比x10)"
for i in 1 2 3 4 5 6; do
  F=$(( $(cat $GPU/cur_freq 2>/dev/null || echo 0) / 1000000 ))
  L=$(cat /sys/devices/gpu.0/load 2>/dev/null || echo NA)
  echo "    ${F}MHz  ${L}"
  sleep 0.5
done
echo "  governor=$(cat $GPU/governor 2>/dev/null)  min=$(( $(cat $GPU/min_freq 2>/dev/null||echo 0)/1000000 ))MHz max=$(( $(cat $GPU/max_freq 2>/dev/null||echo 0)/1000000 ))MHz"

echo ""
echo "===== 5. tegrastats 全景采样(4次x1.5s: RAM/GR3D/EMC/温度) ====="
timeout 7 tegrastats --interval 1500 2>/dev/null | grep -oE "RAM [0-9]+/[0-9]+MB.*" | head -4 | sed 's/^/  /'
echo "  (GR3D_FREQ x%@[a b] = GPU负载@两簇频率)"

echo ""
echo "===== 6. 功率模式 ====="
sudo -n nvpmodel -q 2>/dev/null | grep -E "NV Power Mode|MAXN|MODE" | sed 's/^/  /'

echo ""
echo "===== 7. 温度(热节流排查) ====="
for z in /sys/class/thermal/thermal_zone*; do
  T=$(cat $z/temp 2>/dev/null); TY=$(cat $z/type 2>/dev/null)
  [ -n "$T" ] && echo "  $TY: $((T/1000))C"
done 2>/dev/null | head -8

echo ""
echo "===== 8. 推理管线活性(最近90s [Infer] 条数 + 最新3条) ====="
N=$(sudo journalctl -u lab-safety-backend --since "90 sec ago" --no-pager 2>/dev/null | grep -c "\[Infer\]")
echo "  最近90s [Infer] 日志条数=$N (管线活跃时≈40+)"
sudo journalctl -u lab-safety-backend --since "30 sec ago" --no-pager 2>/dev/null | grep -E "\[Infer\]|FP-Gate" | tail -3 | sed 's/^/  /'

echo "BOARD_PERF_DIAG_DONE"
