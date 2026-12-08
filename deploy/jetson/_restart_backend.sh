#!/bin/bash
# 重启 lab-safety-backend 使 tool_detection.py 修改生效。
# 规避坑: 后端持有 MJPEG(/api/camera/{id}/mjpeg) 等长连接时, systemctl restart 会
# 阻塞等待连接关闭(甚至超时挂起)。因此后台发起 restart, 主线程用 sleep+poll 等就绪,
# 不依赖 restart 命令自身返回。
set -u
API=http://127.0.0.1:8000/api/system/info

echo "=== [1] 后台发起 restart (不阻塞等待长连接关闭) ==="
sudo systemctl restart lab-safety-backend.service >/tmp/restart.log 2>&1 &
RPID=$!
echo "  restart pid=$RPID (后台)"

echo "=== [2] sleep+poll 等待就绪 (最多 ~60s) ==="
READY=0
for i in $(seq 1 30); do
  sleep 2
  code=$(curl -s --max-time 4 -o /tmp/sysinfo.json -w '%{http_code}' "$API" 2>/dev/null)
  act=$(systemctl is-active lab-safety-backend.service 2>/dev/null)
  if [ "$code" = "200" ]; then echo "  ✓ 就绪 (probe #$i, http=200, active=$act)"; READY=1; break; fi
  echo "  ... probe #$i http=$code active=$act"
done
[ "$READY" -eq 0 ] && echo "  ✗ 60s 内未就绪, 检查: sudo journalctl -u lab-safety-backend -n 40"

echo ""
echo "=== [3] 摄像头自动重连状态 (重启后应 auto_connect 恢复) ==="
sleep 3
curl -s --max-time 5 "http://127.0.0.1:8000/api/camera/list" 2>/dev/null | python3 -c "import sys,json; d=json.load(sys.stdin); [print('   ',c.get('id'),c.get('status'),c.get('connected_at')) for c in d.get('cameras',[])]" 2>/dev/null || echo "   (camera list 解析失败或后端未就绪)"

echo ""
echo "=== [4] 确认服务健康 ==="
systemctl is-active lab-safety-backend.service
systemctl status lab-safety-backend.service --no-pager 2>/dev/null | grep -E 'Active:|Main PID:|Memory:'
echo "RESTART_BACKEND_DONE"
