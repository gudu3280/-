#!/bin/bash
# 测试性能模式切换 API (POST /api/system/performance) + 回读真实硬件状态
API=http://127.0.0.1:8000/api/system/performance
GPU=/sys/devices/platform/17000000.ga10b/devfreq/17000000.ga10b

show_hw() {
  echo "    nvpmodel : $(sudo nvpmodel -q 2>/dev/null | grep -oE 'NV Power Mode:.*')"
  echo "    cpu0 gov : $(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor 2>/dev/null)"
  echo "    gpu  gov : $(cat $GPU/governor 2>/dev/null)"
  echo "    gpu minF : $(( $(cat $GPU/min_freq 2>/dev/null||echo 0)/1000000 )) MHz   curF: $(( $(cat $GPU/cur_freq 2>/dev/null||echo 0)/1000000 )) MHz"
}

echo "=== 初始 GET /performance ==="
curl -s --max-time 10 "$API" | python3 -m json.tool 2>/dev/null

for MODE in performance balanced powersave performance; do
  echo ""
  echo "=== POST mode=$MODE ==="
  curl -s --max-time 30 -X POST "$API" -H 'Content-Type: application/json' -d "{\"mode\":\"$MODE\"}" | python3 -m json.tool 2>/dev/null
  sleep 2
  echo "  -- 实际硬件状态 --"
  show_hw
done

echo ""
echo "=== 最终 GET /performance (期望: 15W / performance / 624MHz) ==="
curl -s --max-time 10 "$API" | python3 -m json.tool 2>/dev/null
echo "=== PERFMODE_DONE ==="
