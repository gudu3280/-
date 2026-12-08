#!/bin/bash
# 处理 restart 卡在 stop-sigterm: 等待 systemd 超时强杀, 未恢复则 SIGKILL + start
SVC=lab-safety-backend.service
API=http://127.0.0.1:8000/api/system/info

echo "=== 等待 45s 观察 systemd 是否自动完成 stop ==="
sleep 45
state=$(systemctl is-active $SVC 2>/dev/null)
echo "当前状态: $state"

if [ "$state" != "active" ]; then
    echo "=== 仍卡在 $state, SIGKILL 主进程并 start ==="
    sudo systemctl kill -s SIGKILL $SVC 2>/dev/null
    sleep 3
    sudo systemctl start $SVC 2>/dev/null
fi

echo "=== poll 等待就绪 (最多 60s) ==="
READY=0
for i in $(seq 1 30); do
    sleep 2
    code=$(curl -s --max-time 4 -o /dev/null -w '%{http_code}' "$API" 2>/dev/null)
    act=$(systemctl is-active $SVC 2>/dev/null)
    if [ "$code" = "200" ]; then echo "  ✓ 就绪 (probe #$i http=200 active=$act)"; READY=1; break; fi
    echo "  ... probe #$i http=$code active=$act"
done

echo "=== 服务状态 ==="
systemctl is-active $SVC
systemctl status $SVC --no-pager 2>/dev/null | grep -E 'Active:|Main PID:|Memory:'
echo "=== 摄像头重连 ==="
sleep 3
curl -s --max-time 5 "http://127.0.0.1:8000/api/camera/list" 2>/dev/null | python3 -c "import sys,json; d=json.load(sys.stdin); [print('  ',c.get('id'),c.get('status')) for c in d.get('cameras',[])]" 2>/dev/null
echo "FIX_DONE"
