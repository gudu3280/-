#!/bin/bash
# 重启后端: 后台发起 restart + MainPID 变化 poll; 90s 卡停(stop-sigterm被长连接挂住)则 SIGKILL 兜底
SVC=lab-safety-backend
OLD_PID=$(systemctl show -p MainPID --value $SVC)
echo "old_pid=$OLD_PID"
( sudo systemctl restart $SVC ) &

new_pid=""
for i in $(seq 1 45); do
  sleep 2
  st=$(systemctl is-active $SVC 2>/dev/null)
  new_pid=$(systemctl show -p MainPID --value $SVC 2>/dev/null)
  if [ "$st" = "active" ] && [ -n "$new_pid" ] && [ "$new_pid" != "0" ] && [ "$new_pid" != "$OLD_PID" ]; then
    echo "RESTARTED new_pid=$new_pid after ~$((i*2))s"
    break
  fi
done

if [ -z "$new_pid" ] || [ "$new_pid" = "0" ] || [ "$new_pid" = "$OLD_PID" ]; then
  echo "STUCK - SIGKILL fallback"
  sudo systemctl kill -s SIGKILL $SVC 2>/dev/null
  sleep 2
  sudo systemctl start $SVC
  for i in $(seq 1 30); do
    sleep 2
    st=$(systemctl is-active $SVC 2>/dev/null)
    new_pid=$(systemctl show -p MainPID --value $SVC 2>/dev/null)
    if [ "$st" = "active" ] && [ "$new_pid" != "0" ]; then
      echo "ACTIVE after kill+start, pid=$new_pid"
      break
    fi
  done
fi

echo "final: st=$(systemctl is-active $SVC) pid=$(systemctl show -p MainPID --value $SVC)"
sleep 6
echo "=== 启动日志(模型/阈值/ensemble) ==="
sudo journalctl -u $SVC --since "3 min ago" --no-pager 2>/dev/null | grep -E "加载模型|高分补充模型|工具补充模型已加载|Thresholds|使用 CUDA|使用 TensorRT|startup complete" | tail -12
echo "RESTART_DONE"
