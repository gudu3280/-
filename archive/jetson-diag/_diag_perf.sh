#!/bin/bash
# 检测卡顿诊断: 定位瓶颈在 解码/推理/编码/CPU 哪一环 (只读, 不改任何东西)
VENV=/home/mic-711on/shi_yan_shi_an_qun1/backend/venv
GPU=/sys/devices/platform/17000000.ga10b/devfreq/17000000.ga10b

echo "===== 1. 后端进程 CPU/内存/线程 ====="
PID=$(systemctl show -p MainPID --value lab-safety-backend 2>/dev/null)
echo "  backend PID=$PID"
if [ -n "$PID" ] && [ "$PID" != "0" ]; then
  ps -o pid,%cpu,%mem,nlwp,etime,rss -p "$PID" 2>/dev/null | sed 's/^/  /'
  echo "  线程数(nlwp)=上面第4列; RSS(KB)=最后一列"
fi

echo ""
echo "===== 2. 整机 CPU 每核占用 (采样2秒) ====="
if command -v mpstat >/dev/null 2>&1; then
  mpstat -P ALL 1 2 | tail -n 12 | sed 's/^/  /'
else
  echo "  (无 mpstat, 用 top)"
  top -bn2 -d 1 | grep -E '^%Cpu|^top -' | tail -4 | sed 's/^/  /'
fi

echo ""
echo "===== 3. 占用 CPU 最高的线程/进程 ====="
ps -eLo pid,tid,%cpu,comm --sort=-%cpu 2>/dev/null | head -12 | sed 's/^/  /'

echo ""
echo "===== 4. GPU 负载 / 频率 ====="
echo "  GPU load(千分比): $(cat /sys/devices/gpu.0/load 2>/dev/null || echo NA)"
echo "  GPU cur_freq: $(( $(cat $GPU/cur_freq 2>/dev/null||echo 0)/1000000 ))MHz  governor=$(cat $GPU/governor 2>/dev/null)"
echo "  nvpmodel: $(sudo nvpmodel -q 2>/dev/null | grep -oE 'NV Power Mode:.*')"

echo ""
echo "===== 5. 摄像头连接情况 (API) ====="
curl -s --max-time 6 http://127.0.0.1:8000/api/camera/list -o /tmp/cam.json -w '  /api/camera/list http=%{http_code}\n' 2>/dev/null
python3 -c "import json;d=json.load(open('/tmp/cam.json'));c=d if isinstance(d,list) else d.get('cameras',d);print('  摄像头数量=',len(c) if hasattr(c,'__len__') else c);[print('   -',(x.get('name'),x.get('status'),x.get('rtsp_url','')[:40]) if isinstance(x,dict) else x) for x in (c if isinstance(c,list) else [])][:5]" 2>/dev/null || cat /tmp/cam.json 2>/dev/null | head -c 400

echo ""
echo "===== 6. OpenCV 解码能力 (关键: 是否有 GStreamer 硬解) ====="
$VENV/bin/python - <<'PY' 2>/dev/null | sed 's/^/  /'
import cv2
print("OpenCV version:", cv2.__version__)
bi = cv2.getBuildInformation()
for key in ["GStreamer", "FFMPEG", "CUDA", "NVIDIA"]:
    for line in bi.splitlines():
        if key in line:
            print("  ", line.strip())
            break
print("  cv2 路径:", cv2.__file__)
PY

echo ""
echo "===== 7. 系统 GStreamer NVDEC 硬解插件 ====="
for p in nvv4l2decoder nvv4l2h264dec; do
  if command -v gst-inspect-1.0 >/dev/null 2>&1; then
    gst-inspect-1.0 $p >/dev/null 2>&1 && echo "  ✓ $p 可用(硬件解码器存在)" || echo "  ✗ $p 不可用"
  else
    echo "  (无 gst-inspect-1.0)"
  fi
done

echo ""
echo "===== 8. 后端日志尾部 (看实际帧率/耗时/摄像头) ====="
journalctl -u lab-safety-backend --no-pager -n 40 2>/dev/null | grep -iE 'infer|detect|fps|frame|camera|error|异常|推理|帧|摄像' | tail -20 | sed 's/^/  /'

echo "===== PERF_DIAG_DONE ====="
