#!/bin/bash
# ============================================================
# Jetson 环境探测（只读）：为编写正确的 GPU/CUDA/性能模式代码取真实数据
# ============================================================
VENV=/home/mic-711on/shi_yan_shi_an_qun1/backend/venv/bin/python

echo "=== platform ==="
head -1 /etc/nv_tegra_release 2>/dev/null
uname -r
echo "=== nvpmodel ==="
command -v nvpmodel && sudo nvpmodel -q 2>/dev/null
echo "--- nvpmodel.conf 可用模式 ---"
grep -E '^< POWER_MODEL|NAME=' /etc/nvpmodel.conf 2>/dev/null | head -30
echo "=== jetson_clocks ==="
command -v jetson_clocks && echo "jetson_clocks present"
echo "=== GPU devfreq 节点 ==="
ls -d /sys/class/devfreq/*gpu* 2>/dev/null
ls -d /sys/devices/platform/bus@0/*.gpu 2>/dev/null
find /sys/devices -maxdepth 5 -iname '*gpu*' -type d 2>/dev/null | head
echo "--- gpu.0/load ---"; cat /sys/devices/gpu.0/load 2>/dev/null || echo "(no gpu.0/load)"
echo "--- GPU cur_freq 路径 ---"
find /sys -name cur_freq -path '*gpu*' 2>/dev/null | head
echo "=== tegrastats 单次采样 ==="
timeout 3 tegrastats --interval 1000 2>/dev/null | head -2 || echo "(tegrastats 需要 sudo 或不可用)"
echo "=== CUDA ==="
ls -d /usr/local/cuda* 2>/dev/null
cat /usr/local/cuda/version.json 2>/dev/null | python3 -c "import sys,json;d=json.load(sys.stdin);print('cuda',d.get('cuda',{}).get('version'))" 2>/dev/null || nvcc --version 2>/dev/null | tail -2
echo "=== cuDNN ==="
find /usr -name 'libcudnn.so*' 2>/dev/null | head -3
echo "=== onnxruntime (venv) ==="
$VENV -c "import onnxruntime as ort; print('ver', ort.__version__); print('providers', ort.get_available_providers())" 2>&1
echo "=== venv python ==="
$VENV --version
echo "=== CPU ==="
echo "nproc=$(nproc)"
ls /sys/devices/system/cpu/ | grep -E '^cpu[0-9]+$' | tr '\n' ' '; echo
echo "governor cpu0=$(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor 2>/dev/null)"
echo "avail governors=$(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_available_governors 2>/dev/null)"
echo "=== jetson-ai-lab 源可达性 ==="
curl -sI --max-time 8 https://pypi.jetson-ai-lab.io/jp5/cu114/ 2>&1 | head -3 || echo "unreachable"
echo "=== 内存 ==="
free -m | head -2
echo "=== PROBE_DONE ==="
