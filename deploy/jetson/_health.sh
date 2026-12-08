#!/bin/bash
# 纯只读健康检查（不改功耗/频率/governor）
echo "=== 连通 & 系统 ==="
echo "  host: $(hostname)  kernel: $(uname -r)"
echo "  nvpmodel: $(sudo nvpmodel -q 2>/dev/null | grep -oE 'NV Power Mode:.*')"
GPU=/sys/devices/platform/17000000.ga10b/devfreq/17000000.ga10b
echo "  GPU gov=$(cat $GPU/governor 2>/dev/null) curF=$(( $(cat $GPU/cur_freq 2>/dev/null||echo 0)/1000000 ))MHz minF=$(( $(cat $GPU/min_freq 2>/dev/null||echo 0)/1000000 ))MHz"
echo "  CPU0 gov=$(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor 2>/dev/null)"

echo ""
echo "=== 后端服务 ==="
echo "  active: $(systemctl is-active lab-safety-backend.service 2>/dev/null)"
systemctl status lab-safety-backend.service --no-pager 2>/dev/null | grep -E 'Active:|Main PID:|Memory:'
echo "  venv onnxruntime: $(/home/mic-711on/shi_yan_shi_an_qun1/backend/venv/bin/python -c 'import onnxruntime as o;print(o.__version__, o.get_available_providers())' 2>&1)"

echo ""
echo "=== GET /api/system/performance (只读回读) ==="
curl -s --max-time 10 http://127.0.0.1:8000/api/system/performance -o /tmp/perf.json -w '  http=%{http_code}\n'
python3 - <<'PY'
import json
try:
    d=json.load(open('/tmp/perf.json'))
    inf=d.get('inference',{}); gpu=d.get('gpu',{})
    print("  platform      =", d.get('platform'))
    print("  power_model   =", d.get('power_model'))
    print("  cpu_governor  =", d.get('cpu_governor'))
    print("  gpu.governor  =", gpu.get('governor'), "| freq =", gpu.get('frequency_mhz'), "MHz | load =", gpu.get('load_percent'),"%")
    print("  inf.backend   =", inf.get('backend'), "| active_provider =", inf.get('active_provider'), "| ort =", inf.get('onnxruntime_version'))
except Exception as e:
    print("  解析失败:", e)
PY

echo ""
echo "=== 前端 ==="
echo "  nginx: $(systemctl is-active nginx 2>/dev/null)"
echo "  index.html 引用: $(grep -oE 'assets/[^\"]+\.(js|css)' /var/www/html/index.html 2>/dev/null | tr '\n' ' ')"
echo "  本地首页 http: $(curl -s --max-time 8 -o /dev/null -w '%{http_code}' http://127.0.0.1/ 2>/dev/null)"
echo "=== HEALTH_DONE ==="
