#!/bin/bash
# ============================================================
# 为 Jetson Orin Nano 安装 onnxruntime-gpu (CUDA 加速推理)
# 环境: JetPack 5.1.2 / L4T R35.4.1, CUDA 11.4, cuDNN 8.6, Python 3.8, aarch64
# 来源: Ultralytics 官方 GitHub releases 托管的 Jetson wheel（github.com 板子可达）。
#       注: NVIDIA Jetson Zoo 的 nvidia.box.com 直链最终跳转 app.box.com，本地网络不可达(超时)；
#           jetson-ai-lab 的 jp5/cu114 devpi 索引已下线(全 404)；PyPI 无 cp38+aarch64 CUDA wheel。
#           故采用 Ultralytics assets 的 cp38(=JetPack5/Python3.8) aarch64 wheel。
# 策略: 依次尝试 1.17.0 / 1.18.0，校验为真 wheel(PK头)后安装，
#       实建一次 CUDA 会话验证；全部失败则恢复 CPU 版 onnxruntime 兜底(绝不留空)。
# 用法: bash install_onnxruntime_gpu.sh   (板子上以 mic-711on 运行，装进 venv)
# ============================================================
set -u

VENV=/home/mic-711on/shi_yan_shi_an_qun1/backend/venv
PIP="$VENV/bin/pip"
PY="$VENV/bin/python"
WORK=/tmp/ort_gpu
# CUDA/cuDNN 运行时库路径（CUDAExecutionProvider 需要 libcudart.so.11.0 / libcudnn.so.8）
export LD_LIBRARY_PATH="/usr/local/cuda/lib64:/usr/local/cuda-11.4/lib64:/usr/lib/aarch64-linux-gnu:${LD_LIBRARY_PATH:-}"
mkdir -p "$WORK"

# 候选: "版本|正确wheel文件名|GitHub直链"（Ultralytics assets: cp38=JetPack5/Python3.8/aarch64/CUDA11.4）
CANDIDATES=(
  "1.18.0|onnxruntime_gpu-1.18.0-cp38-cp38-linux_aarch64.whl|https://github.com/ultralytics/assets/releases/download/v0.0.0/onnxruntime_gpu-1.18.0-cp38-cp38-linux_aarch64.whl"
  "1.16.3|onnxruntime_gpu-1.16.3-cp38-cp38-linux_aarch64.whl|https://github.com/ultralytics/assets/releases/download/v0.0.0/onnxruntime_gpu-1.16.3-cp38-cp38-linux_aarch64.whl"
)

MODEL=$(find /home/mic-711on/shi_yan_shi_an_qun1 -name '*.onnx' 2>/dev/null | head -1)
echo "=========================================="
echo "安装 Jetson onnxruntime-gpu (CUDA) - $(date)"
echo "  venv=$VENV"
echo "  测试模型=${MODEL:-<未找到.onnx>}"
echo "=========================================="

# 验证：CUDAExecutionProvider 存在 + 能真正建 CUDA 会话（确认 libcudart/libcudnn 可加载）
verify() {
  TEST_MODEL="$MODEL" "$PY" - <<'PY'
import os, sys
import onnxruntime as ort
print("  version =", ort.__version__, "providers =", ort.get_available_providers())
if 'CUDAExecutionProvider' not in ort.get_available_providers():
    print("  RESULT: FAIL - 无 CUDAExecutionProvider"); sys.exit(2)
m = os.environ.get('TEST_MODEL', '')
if m and os.path.exists(m):
    s = ort.InferenceSession(m, providers=['CUDAExecutionProvider', 'CPUExecutionProvider'])
    print("  session providers =", s.get_providers())
    if 'CUDAExecutionProvider' not in s.get_providers():
        print("  RESULT: FAIL - 会话回退到CPU(检查libcudart/libcudnn)"); sys.exit(3)
print("  RESULT: OK - CUDA 加速可用")
PY
}

INSTALLED=0
for cand in "${CANDIDATES[@]}"; do
  IFS='|' read -r ver whlname url <<< "$cand"
  echo ""
  echo "========== 尝试 onnxruntime-gpu $ver (cp38/aarch64) =========="
  dst="$WORK/$whlname"

  echo "[1] 下载 $whlname ..."
  if ! wget -q --tries=2 --timeout=60 -O "$dst" "$url"; then
    echo "  下载失败(wget 非0)，跳过"; continue
  fi
  sz=$(stat -c %s "$dst" 2>/dev/null || echo 0)
  echo "  下载大小: $((sz / 1024 / 1024)) MB ($sz bytes)"
  if [ "$sz" -lt 1000000 ]; then
    echo "  文件过小(<1MB)，非有效 wheel，跳过"; head -c 200 "$dst"; echo; continue
  fi
  if ! head -c 2 "$dst" | grep -q 'PK'; then
    echo "  非 ZIP/wheel(可能返回了HTML错误页)，跳过"; head -c 200 "$dst"; echo; continue
  fi
  echo "  ✓ 是合法 wheel(ZIP/PK 头)"

  echo "[2] 卸载 CPU 版 onnxruntime / onnxruntime-gpu (模块名冲突) ..."
  "$PIP" uninstall -y onnxruntime onnxruntime-gpu >/dev/null 2>&1 || true

  echo "[3] 安装本地 wheel ..."
  if ! "$PIP" install --no-cache-dir "$dst"; then
    echo "  pip 安装失败，跳过"; continue
  fi

  echo "[4] 验证 CUDA ..."
  if verify; then
    echo "  ✓✓ onnxruntime-gpu $ver 安装并验证成功"
    INSTALLED=1
    break
  else
    echo "  验证未通过，尝试下一个候选..."
  fi
done

echo ""
echo "=========================================="
if [ "$INSTALLED" -eq 1 ]; then
  echo "SUCCESS: onnxruntime-gpu (CUDA) 已就绪！"
  echo "下一步: sudo systemctl restart lab-safety-backend"
  echo "        journalctl -u lab-safety-backend | grep -i 'CUDA GPU 加速'"
  echo "=========================================="
  exit 0
else
  echo "所有候选失败 → 恢复 CPU onnxruntime 1.16.0 保证后端可用 ..."
  "$PIP" install --no-cache-dir "onnxruntime==1.16.0" -i https://pypi.tuna.tsinghua.edu.cn/simple >/dev/null 2>&1 || true
  "$PY" -c "import onnxruntime as o; print('  已恢复 CPU 版:', o.__version__, o.get_available_providers())" 2>&1 || true
  echo "排查: 手动 wget 上述直链看是否为真 wheel；或确认 CUDA11.4/cuDNN8.6 库存在"
  echo "=========================================="
  exit 1
fi
