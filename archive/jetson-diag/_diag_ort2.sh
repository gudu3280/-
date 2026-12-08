#!/bin/bash
# 诊断2：探测 devpi +simple 正确路径；并恢复 CPU onnxruntime 作为安全网
VENV=/home/mic-711on/shi_yan_shi_an_qun1/backend/venv

echo "=== 1) +simple 索引 HTTP 状态 ==="
curl -sIL --max-time 20 "https://pypi.jetson-ai-lab.io/jp5/cu114/+simple/" 2>&1 | grep -iE '^HTTP/|^location:'

echo "=== 2) +simple/onnxruntime-gpu 的 wheel 列表 ==="
curl -sL --max-time 20 "https://pypi.jetson-ai-lab.io/jp5/cu114/+simple/onnxruntime-gpu/" 2>&1 | grep -ioE 'onnxruntime[_a-z0-9.]+\.whl' | sort -u | head -20

echo "=== 3) jp5 下有哪些 cu* 索引 ==="
curl -sL --max-time 20 "https://pypi.jetson-ai-lab.io/jp5/" 2>&1 | grep -ioE 'cu[0-9]+' | sort -u | head

echo "=== 4) devpi 搜索 onnxruntime ==="
curl -sL --max-time 25 "https://pypi.jetson-ai-lab.io/+search?query=onnxruntime" 2>&1 | grep -ioE 'jp[0-9]/cu[0-9]+|onnxruntime-gpu' | sort -u | head

echo "=== 5) 安全网：恢复 CPU onnxruntime 1.16.0 (Tsinghua) ==="
$VENV/bin/pip install --no-cache-dir "onnxruntime==1.16.0" -i https://pypi.tuna.tsinghua.edu.cn/simple 2>&1 | tail -4
$VENV/bin/python -c "import onnxruntime as o; print('RESTORED', o.__version__, o.get_available_providers())"

echo "=== DONE2 ==="
