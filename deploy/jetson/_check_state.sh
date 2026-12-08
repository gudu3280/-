#!/bin/bash
# 紧急状态核查: TRT部署超时后, 确认后端是否宕机 / 是否有卡住的构建进程 / 缓存是否生成
BASE=/home/mic-711on/shi_yan_shi_an_qun1
echo "=== 后端服务状态 ==="
echo "  is-active=$(systemctl is-active lab-safety-backend 2>/dev/null)"
echo "  MainPID=$(systemctl show -p MainPID --value lab-safety-backend 2>/dev/null)"
echo "  最近状态:"; systemctl status lab-safety-backend --no-pager 2>/dev/null | grep -E 'Active:|Process:|Main PID:' | sed 's/^/    /'

echo ""
echo "=== 是否有在跑的 TRT 构建/python 进程 (可能是超时残留) ==="
ps -eo pid,etimes,%cpu,%mem,rss,cmd --sort=-%cpu 2>/dev/null | grep -iE 'python|trt|uvicorn' | grep -v grep | head -10 | sed 's/^/  /'

echo ""
echo "=== TRT 引擎缓存目录 ==="
if [ -d "$BASE/backend/trt_cache" ]; then
  ls -la "$BASE/backend/trt_cache" 2>/dev/null | sed 's/^/  /'
  echo "  缓存文件数=$(ls -1 $BASE/backend/trt_cache 2>/dev/null | wc -l)"
else
  echo "  ✗ trt_cache 目录不存在(构建可能未成功)"
fi

echo ""
echo "=== GPU / 整机负载 ==="
echo "  loadavg=$(cat /proc/loadavg 2>/dev/null)"
echo "  GPU load=$(cat /sys/devices/gpu.0/load 2>/dev/null)"
top -bn1 2>/dev/null | grep -E '^%Cpu|^MiB Mem' | sed 's/^/  /'

echo ""
echo "=== 后端 API 是否响应 ==="
curl -s --max-time 5 -o /dev/null -w '  /api/system/info http=%{http_code}\n' http://127.0.0.1:8000/api/system/info 2>/dev/null || echo "  无响应"

echo ""
echo "=== 后端日志尾部 (看构建卡在哪/报错) ==="
journalctl -u lab-safety-backend --no-pager -n 15 2>/dev/null | tail -15 | sed 's/^/  /'
echo "=== STATE_CHECK_DONE ==="
