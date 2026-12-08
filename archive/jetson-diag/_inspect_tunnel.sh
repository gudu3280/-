#!/bin/bash
# 只读体检 Jetson 上的 Cloudflare Tunnel 配置，为「暴露 8086 给大屏」做准备
# 用法: python tools/_rexec.py 192.168.10.36 mic-711on deploy/jetson/_inspect_tunnel.sh
set -u
echo "=== [1] cloudflared-lab2 服务定义 ==="
systemctl cat cloudflared-lab2.service 2>/dev/null | sed 's/^/  /'

echo ""
echo "=== [2] ~/.cloudflared 目录 ==="
ls -la /home/mic-711on/.cloudflared/ 2>/dev/null | sed 's/^/  /'

echo ""
echo "=== [3] 隧道配置文件内容(ingress 规则) ==="
for f in /etc/cloudflared/config-lab2.yml /home/mic-711on/.cloudflared/config.yml /etc/cloudflared/config.yml; do
  if [ -f "$f" ]; then
    echo "  --- $f ---"
    sudo cat "$f" 2>/dev/null | sed 's/^/    /' || cat "$f" | sed 's/^/    /'
  fi
done

echo ""
echo "=== [4] 隧道列表与当前 DNS 路由 ==="
sudo -n cloudflared tunnel list 2>&1 | head -8 | sed 's/^/  /'
echo "  cert.pem 存在: $(test -f /home/mic-711on/.cloudflared/cert.pem && echo yes || echo no)"

echo ""
echo "=== [5] influx.chegjiaxi.xyz 当前 DNS 指向(CNAME 到哪个 tunnel) ==="
getent hosts influx.chegjiaxi.xyz 2>/dev/null | sed 's/^/  /' || echo "  (getent 无结果)"
echo "  本机 tunnel id(从 config 或 list 推断):"
grep -rE 'tunnel-|credentials-file|^[a-f0-9-]{36}' /home/mic-711on/.cloudflared/*.yml 2>/dev/null | sed 's/^/    /'
ls /home/mic-711on/.cloudflared/*.json 2>/dev/null | sed 's/^/    cred: /'
echo "=== INSPECT_TUNNEL_DONE ==="
