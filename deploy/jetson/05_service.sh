#!/bin/bash
# ============================================================
# [05] 后端 systemd 服务：安装 + 开机自启 + 启动 + 健康检查
# ============================================================
set -e
ROOT=/home/mic-711on/shi_yan_shi_an_qun1

echo "[05] 安装 lab-safety-backend.service ..."
sudo cp "$ROOT/deploy/jetson/lab-safety-backend.service" /etc/systemd/system/lab-safety-backend.service
sudo systemctl daemon-reload
sudo systemctl enable lab-safety-backend.service

echo "[05] 启动后端服务..."
sudo systemctl restart lab-safety-backend.service
echo "[05] 等待模型加载与服务就绪(约12s)..."
sleep 12

echo "[05] 服务状态: $(sudo systemctl is-active lab-safety-backend.service)"
echo "[05] 开机自启: $(sudo systemctl is-enabled lab-safety-backend.service)"
echo "[05] 健康检查 /api/health :"
curl -s http://127.0.0.1:8000/api/health || echo "  (health 请求失败)"
echo ""
echo "[05] 经 nginx 代理 /api/health :"
curl -s http://127.0.0.1/api/health || echo "  (nginx 代理失败)"
echo ""
echo "[05] 最近日志(30行):"
sudo journalctl -u lab-safety-backend.service -n 30 --no-pager
echo "[05] SERVICE_DONE"
