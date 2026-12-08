#!/bin/bash
# ============================================================
# [07] 只读诊断：定位内网(LAN)直连 80 端口失败原因
# ============================================================
echo '=== nginx 监听 (80/8000) ==='
sudo ss -tlnp | grep -E ':80 |:8000 ' || echo '(未匹配到)'
echo '=== 所有 nginx 监听套接字 ==='
sudo ss -tlnp | grep -i nginx || echo '(无 nginx 监听?)'
echo '=== ufw 状态 ==='
sudo ufw status verbose 2>/dev/null || echo 'ufw 未安装/未启用'
echo '=== iptables INPUT 链(前20) ==='
sudo iptables -L INPUT -n --line-numbers 2>/dev/null | head -20
echo '=== 本机自测 localhost:80 ==='
curl -s -m 5 http://127.0.0.1/api/health; echo
echo '=== 本机自测 LAN IP:80 ==='
curl -s -m 5 http://192.168.10.36/api/health; echo
echo '=== 网络接口 ==='
ip -brief addr
echo '=== 隧道连接数 ==='
cloudflared tunnel info lab2 2>&1 | tail -6
echo '=== VERIFY_DONE ==='
