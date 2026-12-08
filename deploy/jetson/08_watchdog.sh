#!/bin/bash
# ============================================================
# [08] 看门狗安装: health/RSS 自愈 + unit MemoryLimit 修正(3G→5G)
# 背景: 三模型 backend 实测 RSS≈3.2G, 旧 unit MemoryLimit=3G 已越线,
#       cgroup 超限在 swap=0 板上会 OOM kill 服务 → 偶发断流的隐患源头
# ============================================================
set -e
ROOT=/home/mic-711on/shi_yan_shi_an_qun1

echo "[08] 安装 unit 文件(backend 修正 + watchdog)..."
sudo cp "$ROOT/deploy/jetson/lab-safety-backend.service" /etc/systemd/system/lab-safety-backend.service
sudo cp "$ROOT/deploy/jetson/lab-watchdog.service" /etc/systemd/system/lab-watchdog.service
sudo cp "$ROOT/deploy/jetson/lab-watchdog.timer" /etc/systemd/system/lab-watchdog.timer
sudo chmod +x "$ROOT/deploy/jetson/lab-watchdog.sh"
mkdir -p "$ROOT/logs"

echo "[08] daemon-reload + enable watchdog timer..."
sudo systemctl daemon-reload
sudo systemctl enable --now lab-watchdog.timer

echo "[08] 重启 backend 应用新 MemoryLimit..."
sudo systemctl restart lab-safety-backend.service
echo "[08] 等待模型加载(约12s)..."
sleep 12

echo "[08] backend: $(sudo systemctl is-active lab-safety-backend.service)"
echo "[08] MemoryLimit: $(systemctl show lab-safety-backend -p MemoryLimit --value 2>/dev/null | awk '{print $1/1024/1024"MB"}')"
echo "[08] watchdog timer: $(systemctl is-active lab-watchdog.timer)"
echo "[08] watchdog 首跑输出:"
sudo journalctl -u lab-watchdog.service -n 5 --no-pager | sed 's/^/  /'
echo "[08] health: $(curl -s -m 8 http://127.0.0.1:8000/api/health)"
echo "[08] WATCHDOG_DONE"
