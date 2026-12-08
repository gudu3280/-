#!/bin/bash
# ============================================================
# 从本地已推送的 wheel 安装 onnxruntime-gpu (CUDA) 到 venv —— 不再联网下载
# 环境: Jetson Orin Nano, JetPack 5.1.2 / CUDA 11.4 / cuDNN 8.6 / Python 3.8 / aarch64
# wheel: /tmp/onnxruntime_gpu-1.18.0-cp38-cp38-linux_aarch64.whl (由 _push_wheel.py 推送)
# 策略: 预检 CUDA/cuDNN 运行库 -> 卸载 CPU 版 -> 装本地 wheel -> 实建 CUDA 会话验证
#       失败则恢复 CPU onnxruntime 1.16.0 兜底(绝不留空导致后端无法重启)
# 用法: bash install_ort_local.sh   (板子上以 mic-711on 运行)
# ============================================================
set -u

VENV=/home/mic-711on/shi_yan_shi_an_qun1/backend/venv
PIP="$VENV/bin/pip"
PY="$VENV/bin/python"
WHEEL=/tmp/onnxruntime_gpu-1.18.0-cp38-cp38-linux_aarch64.whl
# CUDAExecutionProvider 需要 libcudart.so.11.0 / libcudnn.so.8 可被动态链接器找到
export LD_LIBRARY_PATH="/usr/local/cuda/lib64:/usr/local/cuda-11.4/lib64:/usr/lib/aarch64-linux-gnu:${LD_LIBRARY_PATH:-}"

MODEL=$(find /home/mic-711on/shi_yan_shi_an_qun1 -name '*.onnx' 2>/dev/null | head -1)
echo "=========================================="
echo "本地 wheel 安装 onnxruntime-gpu (CUDA) - $(date)"
echo "  venv  = $VENV"
echo "  wheel = $WHEEL"
echo "  model = ${MODEL:-<未找到.onnx>}"
echo "=========================================="

echo "[0] 预检 ..."
if [ ! -f "$WHEEL" ]; then echo "  ✗ wheel 不存在，请先运行 _push_wheel.py"; exit 1; fi
sz=$(stat -c %s "$WHEEL" 2>/dev/null || echo 0)
echo "  wheel 大小: $((sz/1024/1024)) MB ($sz B)"
if [ "$sz" -lt 1000000 ]; then echo "  ✗ wheel 过小(<1MB)，无效"; exit 1; fi
head -c 2 "$WHEEL" | grep -q 'PK' && echo "  ✓ ZIP/PK 头合法" || { echo "  ✗ 非 ZIP/wheel"; exit 1; }
echo "  CUDA 运行库:"
ls /usr/local/cuda/lib64/libcudart.so.11.0 2>/dev/null && echo "    ✓ libcudart.so.11.0" || echo "    ✗ 缺 libcudart.so.11.0"
ls /usr/lib/aarch64-linux-gnu/libcudnn.so.8 2>/dev/null && echo "    ✓ libcudnn.so.8" || echo "    ✗ 缺 libcudnn.so.8"

echo ""
echo "[1] 卸载 CPU 版 onnxruntime / onnxruntime-gpu (模块名冲突) ..."
"$PIP" uninstall -y onnxruntime onnxruntime-gpu 2>&1 | tail -3 || true

echo ""
echo "[2] 安装本地 wheel (no-cache) ..."
if ! "$PIP" install --no-cache-dir "$WHEEL" 2>&1 | tail -15; then
  echo "  ✗ pip 安装失败 → 恢复 CPU 兜底"
  "$PIP" install --no-cache-dir "onnxruntime==1.16.0" -i https://pypi.tuna.tsinghua.edu.cn/simple >/dev/null 2>&1 || true
  exit 1
fi

echo ""
echo "[3] 验证 CUDA (import + 实建会话) ..."
TEST_MODEL="$MODEL" "$PY" - <<'PY'
import os, sys
import onnxruntime as ort
print("  version   =", ort.__version__)
print("  available =", ort.get_available_providers())
if 'CUDAExecutionProvider' not in ort.get_available_providers():
    print("  RESULT: FAIL - 无 CUDAExecutionProvider (wheel 非 CUDA 版?)"); sys.exit(2)
m = os.environ.get('TEST_MODEL', '')
if m and os.path.exists(m):
    try:
        s = ort.InferenceSession(m, providers=['CUDAExecutionProvider', 'CPUExecutionProvider'])
        print("  session   =", s.get_providers())
        if 'CUDAExecutionProvider' not in s.get_providers():
            print("  RESULT: FAIL - 会话回退CPU (检查 libcudart/libcudnn 版本)"); sys.exit(3)
    except Exception as e:
        print("  RESULT: FAIL - 建会话异常:", repr(e)); sys.exit(4)
else:
    print("  (无模型可测，仅验证 provider 列表)")
print("  RESULT: OK - CUDA 加速可用")
PY
rc=$?

echo ""
echo "=========================================="
if [ "$rc" -eq 0 ]; then
  echo "SUCCESS: onnxruntime-gpu (CUDA) 已就绪！"
  echo "下一步: sudo systemctl restart lab-safety-backend"
  echo "        journalctl -u lab-safety-backend --no-pager | grep -i 'CUDA GPU 加速'"
  echo "=========================================="
  exit 0
else
  echo "验证未通过(rc=$rc) → 恢复 CPU onnxruntime 1.16.0 保证后端可重启 ..."
  "$PIP" uninstall -y onnxruntime onnxruntime-gpu >/dev/null 2>&1 || true
  "$PIP" install --no-cache-dir "onnxruntime==1.16.0" -i https://pypi.tuna.tsinghua.edu.cn/simple >/dev/null 2>&1 || true
  "$PY" -c "import onnxruntime as o; print('  已恢复 CPU 版:', o.__version__, o.get_available_providers())" 2>&1 || true
  echo "=========================================="
  exit 1
fi
