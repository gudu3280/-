#!/bin/bash
# 域名访问端到端验证: 隧道配置 → hostname → Cloudflare 边缘回源 health
echo "=== cloudflared-lab2 运行状态与最近日志 ==="
systemctl is-active cloudflared-lab2.service
sudo journalctl -u cloudflared-lab2 --since "30 min ago" --no-pager 2>/dev/null | grep -iE "error|reconnect|fail" | tail -5
echo "--- (空=30分钟内无隧道错误) ---"
echo ""
echo "=== 隧道 ingress 配置(hostname) ==="
sudo grep -rE "hostname|service" /etc/cloudflared/ 2>/dev/null | head -10
echo ""
echo "=== 端到端 health 检查(经 Cloudflare 边缘) ==="
HOST=$(sudo grep -rhoE "hostname: [a-z0-9.\-]+" /etc/cloudflared/ 2>/dev/null | head -1 | awk '{print $2}')
if [ -n "$HOST" ]; then
  echo "testing https://$HOST/api/health"
  curl -sS -m 15 "https://$HOST/api/health" && echo "" || echo "CURL_FAIL"
else
  echo "未找到 hostname 配置, 回退本地链路:"
  curl -sS -m 5 http://127.0.0.1:8000/api/health && echo ""
fi
echo "DOMAIN_VERIFY_DONE"
