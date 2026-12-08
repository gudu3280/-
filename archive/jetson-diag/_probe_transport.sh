#!/bin/bash
# 验证 RTSP 传输层丢帧假设: 后端满载下对比 默认(UDP) vs 强制TCP 的实际抓取帧率+解码失败数
cd /home/mic-711on/shi_yan_shi_an_qun1/backend
PY=./venv/bin/python

echo "=== 后端当前负载 (确认在满载下测试) ==="
echo "  后端CPU: $(ps -o %cpu= -C python 2>/dev/null | awk '{s+=$1} END{print s"%"}')"
echo "  WS检测流连接数: $(ss -tn 2>/dev/null | grep -c ':8000')"

read -r -d '' PYCODE <<'PY'
import cv2, time
url = "rtsp://admin:Ss3280972048@192.168.10.17:554/stream2"
cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG)
if not cap.isOpened():
    print("    打不开"); raise SystemExit
transport = cap.get(cv2.CAP_PROP_FOURCC)
n=0; fail=0; gaps=[]; last=time.time(); t0=time.time()
while time.time()-t0 < 6:
    ok,_ = cap.read()
    now=time.time()
    if ok:
        n+=1
        if n>1: gaps.append((now-last)*1000)
        last=now
    else:
        fail+=1
dt=time.time()-t0
import statistics as st
gaps.sort()
p95 = gaps[int(len(gaps)*0.95)] if gaps else 0
mx = max(gaps) if gaps else 0
print(f"    抓取={n/dt:.1f}fps  成功={n} 解码失败={fail}  /{dt:.1f}s")
print(f"    帧间隔: 中位={st.median(gaps):.1f}ms p95={p95:.1f}ms 最大={mx:.1f}ms" if gaps else "    无帧")
cap.release()
PY

echo ""
echo "=== 1) 默认传输 (cv2/ffmpeg 通常先试 UDP) ==="
$PY -c "$PYCODE"

echo ""
echo "=== 2) 强制 TCP 传输 (rtsp_transport;tcp, 无丢包) ==="
OPENCV_FFMPEG_CAPTURE_OPTIONS="rtsp_transport;tcp" $PY -c "$PYCODE"

echo ""
echo "=== 3) 再测一次默认 (对照, 排除时序偶然) ==="
$PY -c "$PYCODE"
echo "=== TRANSPORT_PROBE_DONE ==="
