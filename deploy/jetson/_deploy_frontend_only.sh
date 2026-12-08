#!/bin/bash
# 仅部署前端 dist -> /var/www/html (nginx 静态服务，无需重启后端/不打断 RTSP 会话)
set -u

echo "=== [1] 部署前端 dist -> /var/www/html ==="
if [ ! -f /tmp/lab-frontend-dist/index.html ]; then
  echo "  x /tmp/lab-frontend-dist 不存在，请先推送前端"; exit 1
fi
echo "  待部署 assets:"; ls -1 /tmp/lab-frontend-dist/assets/ 2>/dev/null
echo "  部署前 index.html 引用:"; grep -oE 'assets/[^"]+\.(js|css)' /var/www/html/index.html 2>/dev/null || echo "    (无)"
sudo rm -rf /var/www/html/assets
sudo cp -r /tmp/lab-frontend-dist/. /var/www/html/
sudo chown -R www-data:www-data /var/www/html
echo "  部署后 assets:"; ls -la /var/www/html/assets/ 2>/dev/null | head -20
echo "  部署后 index.html 引用:"; grep -oE 'assets/[^"]+\.(js|css)' /var/www/html/index.html

echo ""
echo "=== [2] nginx 状态 + 新 bundle 可访问性 ==="
systemctl is-active nginx
NEWJS=$(grep -oE 'assets/[^"]+\.js' /var/www/html/index.html | head -1)
echo "  验证 /$NEWJS :"
curl -s --max-time 5 -o /dev/null -w '    http=%{http_code} size=%{size_download}\n' "http://127.0.0.1/$NEWJS"
NEWCSS=$(grep -oE 'assets/[^"]+\.css' /var/www/html/index.html | head -1)
echo "  验证 /$NEWCSS :"
curl -s --max-time 5 -o /dev/null -w '    http=%{http_code} size=%{size_download}\n' "http://127.0.0.1/$NEWCSS"
echo "  确认新 JS 含节流逻辑(lastDetUpdateRef/lastToolUpdateRef):"
grep -c -E 'lastToolUpdateRef|lastDetUpdateRef' /var/www/html/$NEWJS 2>/dev/null | sed 's/^/    matches=/'

echo ""
echo "=== [3] 后端 RTSP 会话未受影响 (未重启) ==="
systemctl is-active lab-safety-backend.service
curl -s --max-time 5 "http://127.0.0.1:8000/api/camera/list" 2>/dev/null | python3 -c "import sys,json; d=json.load(sys.stdin); [print('   ', c.get('id'), c.get('status'), c.get('connected_at')) for c in d.get('cameras',[])]" 2>/dev/null || echo "    (camera list 解析失败)"
echo "=== FRONTEND_DEPLOY_DONE ==="
