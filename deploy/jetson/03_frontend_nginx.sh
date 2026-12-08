#!/bin/bash
# ============================================================
# [03] 前端 dist 部署 + nginx 反向代理
# 前端 dist 已由 Windows 端 scp 到 /tmp/lab-frontend-dist
# ============================================================
set -e
ROOT=/home/mic-711on/shi_yan_shi_an_qun1

echo "[03] 部署前端到 /var/www/html ..."
sudo mkdir -p /var/www/html
sudo rm -rf /var/www/html/*
sudo cp -r /tmp/lab-frontend-dist/. /var/www/html/
sudo chown -R www-data:www-data /var/www/html
echo "  已部署文件数: $(sudo find /var/www/html -type f | wc -l)"

echo "[03] 安装 nginx 站点配置..."
sudo cp "$ROOT/deploy/jetson/nginx-lab-safety.conf" /etc/nginx/sites-available/lab-safety
sudo ln -sf /etc/nginx/sites-available/lab-safety /etc/nginx/sites-enabled/lab-safety
sudo rm -f /etc/nginx/sites-enabled/default

echo "[03] 测试 nginx 配置..."
sudo nginx -t

echo "[03] 启用并重启 nginx..."
sudo systemctl enable nginx
sudo systemctl restart nginx
sleep 2
echo "  nginx active: $(sudo systemctl is-active nginx)"
echo "  本地首页HTTP码: $(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1/ || echo fail)"
echo "[03] NGINX_DONE"
