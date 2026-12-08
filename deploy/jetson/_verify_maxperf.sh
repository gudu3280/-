#!/bin/bash
# 验证 jetson-maxperf.service 能正常执行(证明开机自启有效)。幂等: 板子已在最高性能态。
echo "=== 启动前 ==="
echo "  jetson-maxperf: $(systemctl is-active jetson-maxperf 2>/dev/null)"
echo "  nvpmodel: $(sudo nvpmodel -q 2>/dev/null | grep -oE 'NV Power Mode:.*')"

echo ""
echo "=== systemctl start jetson-maxperf ==="
sudo systemctl start jetson-maxperf.service 2>&1
echo "  rc=$?"
sleep 2

echo ""
echo "=== 启动后状态 ==="
echo "  is-active: $(systemctl is-active jetson-maxperf 2>/dev/null)"
systemctl status jetson-maxperf.service --no-pager 2>/dev/null | grep -E 'Active:|Main PID|status='
GPU=/sys/devices/platform/17000000.ga10b/devfreq/17000000.ga10b
echo "  nvpmodel: $(sudo nvpmodel -q 2>/dev/null | grep -oE 'NV Power Mode:.*')"
echo "  GPU gov=$(cat $GPU/governor 2>/dev/null) curF=$(( $(cat $GPU/cur_freq 2>/dev/null||echo 0)/1000000 ))MHz"
echo "  CPU0 gov=$(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor 2>/dev/null)"

echo ""
echo "=== 后端未受影响 ==="
echo "  lab-safety-backend: $(systemctl is-active lab-safety-backend 2>/dev/null)"
curl -s --max-time 8 http://127.0.0.1:8000/api/system/info -o /tmp/si.json -w '  /api/system/info http=%{http_code}\n'
python3 -c "import json;d=json.load(open('/tmp/si.json'));print('  inference.backend =', d.get('inference',{}).get('backend'))" 2>/dev/null
echo "=== MAXPERF_VERIFY_DONE ==="
