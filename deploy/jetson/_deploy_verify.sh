#!/bin/bash
# 部署前端 dist -> /var/www/html, 重启后端(加载 onnxruntime-gpu), 等待就绪并验证 CUDA
set -u
API=http://127.0.0.1:8000/api/system/info

echo "=== [1] 部署前端 dist -> /var/www/html ==="
if [ ! -f /tmp/lab-frontend-dist/index.html ]; then
  echo "  ✗ /tmp/lab-frontend-dist 不存在，请先推送前端"; exit 1
fi
echo "  待部署文件:"; ls -1 /tmp/lab-frontend-dist/ /tmp/lab-frontend-dist/assets/ 2>/dev/null
sudo rm -rf /var/www/html/assets
sudo cp -r /tmp/lab-frontend-dist/. /var/www/html/
sudo chown -R www-data:www-data /var/www/html
echo "  部署后:"; ls -la /var/www/html/ /var/www/html/assets/ 2>/dev/null | head -20
echo "  index.html 引用的 js/css:"; grep -oE 'assets/[^"]+\.(js|css)' /var/www/html/index.html

echo ""
echo "=== [2] 重启后端服务 (加载 onnxruntime-gpu 1.18 + CUDA) ==="
sudo systemctl restart lab-safety-backend.service
echo "  等待就绪(轮询 /api/system/info, 最多 ~60s)..."
READY=0
for i in $(seq 1 20); do
  code=$(curl -s --max-time 5 -o /tmp/sysinfo.json -w '%{http_code}' "$API" 2>/dev/null)
  if [ "$code" = "200" ]; then echo "  ✓ 就绪 (第 ${i} 次探测, http=200)"; READY=1; break; fi
  sleep 3
done
[ "$READY" -eq 0 ] && echo "  ✗ 后端 60s 内未就绪"

echo ""
echo "=== [3] 服务状态 & 内存 (确认无 OOM/崩溃) ==="
systemctl is-active lab-safety-backend.service
systemctl status lab-safety-backend.service --no-pager 2>/dev/null | grep -E 'Active:|Main PID:|Memory:'

echo ""
echo "=== [4] 服务日志 (最近 50 行, 找 CUDA/推理引擎/错误) ==="
sudo journalctl -u lab-safety-backend.service --no-pager -n 50 2>/dev/null | tail -50

echo ""
echo "=== [5] /api/system/info 关键字段 (platform/inference/gpu) ==="
python3 - <<'PY'
import json
try:
    d = json.load(open('/tmp/sysinfo.json'))
except Exception as e:
    print("  解析失败:", e); raise SystemExit
print("  top keys =", list(d.keys()))
print("  platform =", d.get('platform'))
print("  inference =", json.dumps(d.get('inference', {}), ensure_ascii=False))
g = d.get('gpu') or d.get('gpu_info') or {}
print("  gpu =", json.dumps(g, ensure_ascii=False)[:500])
PY
echo "=== DEPLOY_VERIFY_DONE ==="
