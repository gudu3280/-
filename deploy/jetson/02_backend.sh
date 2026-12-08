#!/bin/bash
# ============================================================
# [02] 后端 Python 环境：venv + 依赖 (Py3.8 锁定版本)
# ============================================================
set -e
ROOT=/home/mic-711on/shi_yan_shi_an_qun1
cd "$ROOT/backend"

echo "[02] 清理旧 venv 并重新创建 (Python3.8)..."
rm -rf venv
python3 -m venv venv

echo "[02] 配置国内 pip 镜像 (清华 TUNA)..."
cat > venv/pip.conf <<'EOF'
[global]
index-url = https://pypi.tuna.tsinghua.edu.cn/simple
trusted-host = pypi.tuna.tsinghua.edu.cn
timeout = 120
retries = 5
EOF
cat venv/pip.conf

echo "[02] 升级 pip/setuptools/wheel..."
./venv/bin/pip install --upgrade pip setuptools wheel

echo "[02] 安装依赖 (Jetson/Py3.8 锁定版本, 走清华镜像加速)..."
./venv/bin/pip install -r "$ROOT/deploy/jetson/requirements-jetson.txt"

echo "[02] 验证关键库导入..."
./venv/bin/python - <<'PY'
import fastapi, uvicorn, cv2, numpy, onnxruntime, PIL, yaml, sqlalchemy, pydantic
print("imports OK")
print("  fastapi", fastapi.__version__)
print("  pydantic", pydantic.VERSION)
print("  numpy", numpy.__version__)
print("  cv2", cv2.__version__)
print("  onnxruntime", onnxruntime.__version__)
print("  providers", onnxruntime.get_available_providers())
PY
echo "[02] BACKEND_DEPS_DONE"
