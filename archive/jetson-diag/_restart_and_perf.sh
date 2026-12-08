#!/bin/bash
# 重启后端(加载新 system.py) + 等待就绪 + 实测三档性能模式(节能应切到 7W)
API=http://127.0.0.1:8000/api/system
GPU=/sys/devices/platform/17000000.ga10b/devfreq/17000000.ga10b

echo "=== [1] 重启后端 (加载修改后的 system.py) ==="
sudo systemctl restart lab-safety-backend.service
READY=0
for i in $(seq 1 20); do
  code=$(curl -s --max-time 5 -o /dev/null -w '%{http_code}' "$API/info" 2>/dev/null)
  [ "$code" = "200" ] && { echo "  ✓ 就绪 (第 ${i} 次探测)"; READY=1; break; }
  sleep 3
done
if [ "$READY" -eq 0 ]; then
  echo "  ✗ 后端未就绪，状态如下:"; systemctl status lab-safety-backend.service --no-pager 2>/dev/null | head -15; exit 1
fi

show_hw() {
  echo "    nvpmodel=$(sudo nvpmodel -q 2>/dev/null | grep -oE 'NV Power Mode:.*' | sed 's/NV Power Mode: *//')  cpu0=$(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor 2>/dev/null)  gpugov=$(cat $GPU/governor 2>/dev/null)  gpuF=$(( $(cat $GPU/cur_freq 2>/dev/null||echo 0)/1000000 ))MHz"
}

for MODE in performance balanced powersave performance; do
  echo ""
  echo "=== POST mode=$MODE ==="
  curl -s --max-time 30 -X POST "$API/performance" -H 'Content-Type: application/json' -d "{\"mode\":\"$MODE\"}" -o /tmp/pm.json -w '  http=%{http_code}\n'
  python3 - <<'PY'
import json
d=json.load(open('/tmp/pm.json'))
print("  success=%s power_model=%s cpu_gov=%s gpu_gov=%s gpu_freq=%s jc=%s reboot_required=%s" % (
  d.get('success'), d.get('power_model'), d.get('cpu_governor'),
  d.get('gpu_governor'), d.get('gpu_frequency'), d.get('jetson_clocks'), d.get('reboot_required')))
print("  message:", d.get('message'))
for a in (d.get('detail') or []):
    print("     -", a)
PY
  sleep 1
  echo "  -- 实际硬件 --"; show_hw
done

echo ""
echo "=== 最终态 (期望 15W / performance / 624MHz / CUDA) ==="
curl -s --max-time 10 "$API/performance" -o /tmp/pf.json
python3 - <<'PY'
import json
d=json.load(open('/tmp/pf.json'))
g=d.get('gpu',{}); inf=d.get('inference',{})
print("  power_model=%s cpu_governor=%s gpu.governor=%s gpu.freq=%sMHz inf.backend=%s provider=%s" % (
  d.get('power_model'), d.get('cpu_governor'), g.get('governor'),
  g.get('frequency_mhz'), inf.get('backend'), inf.get('active_provider')))
PY
echo "=== RESTART_PERF_DONE ==="
