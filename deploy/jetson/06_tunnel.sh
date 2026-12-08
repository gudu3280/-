#!/bin/bash
# ============================================================
# [06] Cloudflare Tunnel: 新建独立隧道 lab2 -> lab2.chegjiaxi.xyz -> localhost:80
# 前置: 已从 Windows scp cert.pem 到 ~/.cloudflared/cert.pem
# ============================================================
set -e
ROOT=/home/mic-711on/shi_yan_shi_an_qun1
CF="$HOME/.cloudflared"
HOSTNAME="lab2.chegjiaxi.xyz"
TNAME="lab2"

mkdir -p "$CF"
if [ ! -f "$CF/cert.pem" ]; then
    echo "[06][ERR] 缺少 $CF/cert.pem，请先从 Windows 端 scp 过来"; exit 1
fi

echo "[06] cloudflared 版本: $(cloudflared --version 2>&1 | head -1)"
echo "[06] 现有隧道列表:"
cloudflared tunnel list 2>/dev/null || true

# --- 获取或创建 lab2 隧道 UUID ---
get_uuid_json() {
    cloudflared tunnel list -o json 2>/dev/null | python3 -c "import sys,json;d=json.load(sys.stdin);print(next((t['id'] for t in d if t['name']=='$TNAME'),''))" 2>/dev/null
}
get_uuid_text() {
    cloudflared tunnel list 2>/dev/null | awk -v n="$TNAME" '$2==n {print $1; exit}'
}
UUID=$(get_uuid_json)
[ -z "$UUID" ] && UUID=$(get_uuid_text)
if [ -z "$UUID" ]; then
    echo "[06] 创建隧道 $TNAME ..."
    cloudflared tunnel create "$TNAME"
    UUID=$(get_uuid_json); [ -z "$UUID" ] && UUID=$(get_uuid_text)
fi
echo "[06] $TNAME UUID = $UUID"
if [ -z "$UUID" ]; then echo "[06][ERR] 无法获取隧道 UUID"; exit 1; fi

# --- DNS 路由 ---
echo "[06] 路由 DNS: $HOSTNAME -> $TNAME ..."
cloudflared tunnel route dns "$TNAME" "$HOSTNAME" 2>&1 || echo "[06] DNS 记录可能已存在(忽略)"

# --- 凭据与配置写入 /etc/cloudflared ---
CRED="$CF/$UUID.json"
if [ ! -f "$CRED" ]; then echo "[06][ERR] 未找到凭据文件 $CRED"; exit 1; fi
sudo mkdir -p /etc/cloudflared
sudo cp "$CRED" "/etc/cloudflared/$UUID.json"
sudo chmod 600 "/etc/cloudflared/$UUID.json"

printf 'tunnel: %s\ncredentials-file: /etc/cloudflared/%s.json\n\ningress:\n  - hostname: %s\n    service: http://localhost:80\n  - service: http_status:404\n' \
    "$UUID" "$UUID" "$HOSTNAME" | sudo tee /etc/cloudflared/config-lab2.yml >/dev/null
echo "[06] 已写 /etc/cloudflared/config-lab2.yml:"
sudo cat /etc/cloudflared/config-lab2.yml

# --- systemd 服务 ---
echo "[06] 安装并启动 cloudflared-lab2.service ..."
sudo cp "$ROOT/deploy/jetson/cloudflared-lab2.service" /etc/systemd/system/cloudflared-lab2.service
sudo systemctl daemon-reload
sudo systemctl enable --now cloudflared-lab2.service
sleep 8
echo "[06] 隧道服务: $(sudo systemctl is-active cloudflared-lab2.service) / 自启: $(sudo systemctl is-enabled cloudflared-lab2.service)"
echo "[06] 隧道日志(15行):"
sudo journalctl -u cloudflared-lab2.service -n 15 --no-pager
echo "[06] TUNNEL_DONE"
