#!/bin/bash
# 恢复服务: 杀掉卡住的 TRT 冷构建孤儿进程 -> 重启后端(走 CUDA, 因无 TRT 缓存) -> 验证
BASE=/home/mic-711on/shi_yan_shi_an_qun1
echo "=== 1. 杀掉孤儿 TRT 构建进程 (后端此刻是 down 的, 该 venv python 只可能是构建残留) ==="
echo "  杀前匹配到的进程:"
pgrep -af "$BASE/backend/venv/bin/python" 2>/dev/null | sed 's/^/    /' || echo "    (无)"
pkill -9 -f "$BASE/backend/venv/bin/python" 2>/dev/null
sleep 2
echo "  杀后剩余:"
pgrep -af "$BASE/backend/venv/bin/python" 2>/dev/null | sed 's/^/    /' || echo "    (已清空)"

echo ""
echo "=== 2. 内存/GPU 释放确认 ==="
echo "  loadavg=$(cat /proc/loadavg)"
free -m 2>/dev/null | grep -E 'Mem|Swap' | sed 's/^/  /'
echo "  清理空 trt_cache(若有残留临时文件):"
ls -la "$BASE/backend/trt_cache" 2>/dev/null | sed 's/^/    /'

echo ""
echo "=== 3. 启动后端 (无 TRT 缓存 -> 应走 CUDA, 快速启动) ==="
sudo systemctl start lab-safety-backend
for i in $(seq 1 40); do
  code=$(curl -s --max-time 3 -o /tmp/si.json -w '%{http_code}' http://127.0.0.1:8000/api/system/info 2>/dev/null)
  if [ "$code" = "200" ]; then echo "  ✓ 后端就绪 (第${i}s, http=200)"; break; fi
  sleep 1
done

echo ""
echo "=== 4. 验证生产态 ==="
echo "  is-active=$(systemctl is-active lab-safety-backend 2>/dev/null)"
PID=$(systemctl show -p MainPID --value lab-safety-backend 2>/dev/null)
echo "  MainPID=$PID  RSS=$(ps -o rss= -p $PID 2>/dev/null | tr -d ' ')KB  线程=$(ps -o nlwp= -p $PID 2>/dev/null | tr -d ' ')"
python3 -c "import json;i=json.load(open('/tmp/si.json')).get('inference',{});print('  backend=',i.get('backend'),' provider=',i.get('active_provider'),' ort=',i.get('onnxruntime_version'))" 2>/dev/null
echo "  摄像头: $(curl -s --max-time 5 http://127.0.0.1:8000/api/camera/list 2>/dev/null | python3 -c "import json,sys;d=json.load(sys.stdin);c=d if isinstance(d,list) else d.get('cameras',[]);print(len(c),'路', [(x.get('name'),x.get('status')) for x in c])" 2>/dev/null)"

echo ""
echo "=== 5. detector 加载日志 (应显示 跳过TensorRT/改用CUDA) ==="
journalctl -u lab-safety-backend --no-pager -n 30 2>/dev/null | grep -iE 'Detector|TensorRT|CUDA|provider|摄像|error|traceback' | tail -12 | sed 's/^/  /'
echo "=== RECOVERY_DONE ==="
