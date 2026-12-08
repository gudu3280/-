#!/bin/bash
# ============================================================
# [01] 目标环境准备：系统依赖 + 项目目录
# 目标板: Jetson Orin Nano / Ubuntu 20.04 / aarch64
# ============================================================
set -e
echo "[01] apt 更新..."
sudo apt-get update -y

echo "[01] 安装系统依赖 (python3-venv/pip, nginx, 图像库, 工具)..."
sudo apt-get install -y \
    python3-venv python3-pip python3-dev build-essential \
    nginx libgl1 libglib2.0-0 \
    wget curl git

echo "[01] 创建项目目录结构..."
ROOT=/home/mic-711on/shi_yan_shi_an_qun1
mkdir -p "$ROOT/backend" "$ROOT/模型" "$ROOT/logs" "$ROOT/deploy/jetson"

echo "[01] 版本确认:"
echo -n "  python3: "; python3 --version 2>&1
echo -n "  nginx:   "; nginx -v 2>&1
echo -n "  cloudflared: "; cloudflared --version 2>&1 | head -1
echo "[01] PREPARE_DONE"
