#!/bin/bash
# 只读诊断：定位可用的 Jetson onnxruntime-gpu pip 源（不安装任何东西）
VENV=/home/mic-711on/shi_yan_shi_an_qun1/backend/venv

echo "=== A) .io 索引根 重定向链 ==="
curl -sIL --max-time 20 "https://pypi.jetson-ai-lab.io/jp5/cu114/" 2>&1 | grep -iE '^HTTP/|^location:'

echo "=== B) .dev 索引根 重定向链 ==="
curl -sIL --max-time 20 "https://pypi.jetson-ai-lab.dev/jp5/cu114/" 2>&1 | grep -iE '^HTTP/|^location:'

echo "=== C) .io onnxruntime-gpu 包页(前25行) ==="
curl -sL --max-time 20 "https://pypi.jetson-ai-lab.io/jp5/cu114/onnxruntime-gpu/" 2>&1 | head -25

echo "=== D) .io 索引根里所有含 onnxruntime 的链接 ==="
curl -sL --max-time 25 "https://pypi.jetson-ai-lab.io/jp5/cu114/" 2>&1 | grep -ioE 'onnxruntime[a-z0-9._/-]*' | sort -u | head -20

echo "=== E) pip index versions (.io) ==="
$VENV/bin/pip index versions onnxruntime-gpu --index-url https://pypi.jetson-ai-lab.io/jp5/cu114 2>&1 | head -12

echo "=== F) pip index versions (.dev) ==="
$VENV/bin/pip index versions onnxruntime-gpu --index-url https://pypi.jetson-ai-lab.dev/jp5/cu114 2>&1 | head -12

echo "=== G) 参考：jetson-containers 常用写法(.io 无 /jp5 前缀?) ==="
curl -sL --max-time 20 "https://pypi.jetson-ai-lab.io/" 2>&1 | head -15

echo "=== DIAG_DONE ==="
