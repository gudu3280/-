#!/bin/bash
set -u
R=/home/mic-711on/shi_yan_shi_an_qun1
API=http://127.0.0.1:8000/api/system/info

echo "=== [0] 清 pycache + 重启 ==="
find $R/backend/app -name "__pycache__" -type d -exec rm -rf {} + 2>/dev/null
sudo systemctl restart lab-safety-backend.service >/tmp/restart.log 2>&1 &
echo "  restart pid=$!"

echo "=== [1] poll 就绪 ==="
READY=0
for i in $(seq 1 30); do
  sleep 2
  code=$(curl -s --max-time 4 -o /dev/null -w '%{http_code}' "$API" 2>/dev/null)
  if [ "$code" = "200" ]; then echo "  READY (#$i)"; READY=1; break; fi
  echo "  ... #$i http=$code active=$(systemctl is-active lab-safety-backend 2>/dev/null)"
done
[ "$READY" -eq 0 ] && { echo "  NOT READY:"; journalctl -u lab-safety-backend -n 40 --no-pager; exit 1; }

echo "=== [2] 新控制器启动日志 (INFO 现应可见: 看门狗停摆=/维护=) ==="
sleep 3
journalctl -u lab-safety-backend --since "40 sec ago" --no-pager 2>/dev/null | grep -E "PLC信号控制器|PLC-Sig|AutoDetect" | tail -20

echo "=== [3] 确认旧事件式写入串已消失 (应无输出) ==="
journalctl -u lab-safety-backend --since "40 sec ago" --no-pager 2>/dev/null | grep "已发送到PLC" | tail -5
echo "  (以上若为空=旧路径已彻底移除)"

echo "=== [4] 20s 空闲监测: 控制器活动 + 有无异常 ==="
sleep 20
journalctl -u lab-safety-backend --since "25 sec ago" --no-pager 2>/dev/null | grep -E "PLC-Sig|看门狗|对账|快速重试|读回" | tail -25
echo "RESTART_VERIFY_DONE"
