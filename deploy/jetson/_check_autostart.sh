#!/bin/bash
# 只读核查: 各服务开机自启(enabled) + 当前运行(active) + 优化持久化文件是否到位
echo "=== 服务自启/运行状态 (is-enabled | is-active) ==="
for svc in lab-safety-backend nginx influxdb cloudflared-lab2 jetson-maxperf; do
  en=$(systemctl is-enabled "$svc" 2>/dev/null || echo "未安装/无此服务")
  ac=$(systemctl is-active "$svc" 2>/dev/null || echo "?")
  printf "  %-22s enabled=%-10s active=%s\n" "$svc" "$en" "$ac"
done

echo ""
echo "=== jetson-maxperf.service 内容 (开机锁最高性能) ==="
systemctl cat jetson-maxperf.service 2>/dev/null | grep -vE '^\s*#' | sed '/^$/d'

echo ""
echo "=== lab-safety-backend.service 关键行 ==="
systemctl cat lab-safety-backend.service 2>/dev/null | grep -E 'WantedBy|Restart|ExecStart|Environment|CPUWeight|Nice'

echo ""
echo "=== 优化持久化文件 ==="
for f in /etc/sysctl.d/99-jetson-optimize.conf /etc/tmpfiles.d/jetson-perf.conf; do
  if [ -f "$f" ]; then echo "  ✓ 存在: $f ($(wc -l < "$f") 行)"; else echo "  ✗ 缺失: $f"; fi
done

echo ""
echo "=== nginx 前端自启依赖 ==="
echo "  nginx enabled: $(systemctl is-enabled nginx 2>/dev/null)"
echo "  /var/www/html/index.html: $([ -f /var/www/html/index.html ] && echo 存在 || echo 缺失)"
echo "=== AUTOSTART_DONE ==="
