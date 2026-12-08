#!/bin/bash
set -u
R=/home/mic-711on/shi_yan_shi_an_qun1
API=http://127.0.0.1:8000/api/system/info

echo "=== [0] 清理陈旧 __pycache__ (强制重编译, 杜绝旧pyc) ==="
find $R/backend/app -name "__pycache__" -type d -exec rm -rf {} + 2>/dev/null
echo "  cleared"

echo "=== [1] 磁盘新代码标记确认 ==="
echo -n "  plc_service_auto 新控制器标记(maintain/stale/last_feed)数: "
grep -c "_signal_maintain_loop\|stale_timeout\|last_feed" $R/backend/app/services/plc_service_auto.py
echo -n "  config 新参数(STALE/MAINTAIN)数: "
grep -c "PLC_SIGNAL_STALE_TIMEOUT\|PLC_MAINTAIN_INTERVAL" $R/backend/app/config.py
echo -n "  两循环喂空电平 update_from_detections([]) 命中: "
grep -rc "update_from_detections(\[\])" $R/backend/app/routers/detection.py $R/backend/app/services/auto_detection.py

echo "=== [2] 板端 py_compile 语法校验 ==="
cd $R/backend && ./venv/bin/python -m py_compile app/config.py app/services/plc_service_auto.py app/services/auto_detection.py app/routers/detection.py && echo "  COMPILE_OK" || { echo "  COMPILE_FAIL"; exit 1; }

echo "=== [3] 后台重启 (规避 MJPEG 长连接阻塞 systemctl) ==="
sudo systemctl restart lab-safety-backend.service >/tmp/restart.log 2>&1 &
echo "  restart pid=$! (后台)"

echo "=== [4] poll 就绪 (最多 ~60s) ==="
READY=0
for i in $(seq 1 30); do
  sleep 2
  code=$(curl -s --max-time 4 -o /dev/null -w '%{http_code}' "$API" 2>/dev/null)
  act=$(systemctl is-active lab-safety-backend.service 2>/dev/null)
  if [ "$code" = "200" ]; then echo "  READY (probe #$i http=200 active=$act)"; READY=1; break; fi
  echo "  ... probe #$i http=$code active=$act"
done
if [ "$READY" -eq 0 ]; then echo "  NOT READY, 最近40行日志:"; journalctl -u lab-safety-backend -n 40 --no-pager; exit 1; fi

echo "=== [5] 新信号控制器启动日志 (应见 看门狗停摆=/维护=) ==="
sleep 3
journalctl -u lab-safety-backend --since "40 sec ago" --no-pager 2>/dev/null | grep -E "PLC信号控制器|PLC-Sig|看门狗|AutoDetect" | tail -20
echo "DEPLOY_VERIFY_DONE"
