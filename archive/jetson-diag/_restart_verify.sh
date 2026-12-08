#!/bin/bash
# 重启后端加载优化后的 detector.py/detection.py, 验证 active + CUDA + 无启动错误
echo "=== 重启 lab-safety-backend ==="
sudo systemctl restart lab-safety-backend.service
echo "  restart rc=$?"
echo "  等待后端起来(最多25s)..."
for i in $(seq 1 25); do
  code=$(curl -s --max-time 3 -o /tmp/si.json -w '%{http_code}' http://127.0.0.1:8000/api/system/info 2>/dev/null)
  if [ "$code" = "200" ]; then echo "  ✓ 后端就绪 (第${i}s, http=200)"; break; fi
  sleep 1
done

echo ""
echo "=== 服务状态 ==="
echo "  is-active: $(systemctl is-active lab-safety-backend 2>/dev/null)"
PID=$(systemctl show -p MainPID --value lab-safety-backend 2>/dev/null)
echo "  MainPID=$PID  RSS=$(ps -o rss= -p $PID 2>/dev/null | tr -d ' ')KB  线程=$(ps -o nlwp= -p $PID 2>/dev/null | tr -d ' ')"

echo ""
echo "=== 推理后端 (应为 CUDA) ==="
python3 -c "import json;d=json.load(open('/tmp/si.json'));i=d.get('inference',{});print('  backend=',i.get('backend'),' provider=',i.get('active_provider'),' ort=',i.get('onnxruntime_version'))" 2>/dev/null

echo ""
echo "=== 启动日志尾部 (看 detector 加载/摄像头重连/报错) ==="
journalctl -u lab-safety-backend --no-pager -n 25 2>/dev/null | grep -iE 'detector|provider|cuda|camera|error|traceback|exception|摄像|推理|加载' | tail -15 | sed 's/^/  /'
echo "=== RESTART_VERIFY_DONE ==="
