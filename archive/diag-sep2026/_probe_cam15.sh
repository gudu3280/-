#!/bin/bash
# 只读诊断: .15 相机 RTSP 不通三层排查 (网络/直连/后端日志)
echo "=== [1] ping 192.168.10.15 ==="
ping -c 3 -W 2 192.168.10.15 | tail -2
echo
echo "=== [2] 后端最近3分钟 camera/RTSP 日志 ==="
journalctl -u lab-safety-backend --since "3 min ago" --no-pager 2>/dev/null | grep -iE "camera|rtsp|connect|ffmpeg" | tail -15
echo
echo "=== [3] cv2 直连 .15 stream1 取帧5秒 ==="
cd /home/mic-711on/shi_yan_shi_an_qun1/backend && ./venv/bin/python - <<'PY'
import cv2, time
cap = cv2.VideoCapture('rtsp://admin:Ss3280972048@192.168.10.15:554/stream1', cv2.CAP_FFMPEG)
print('opened:', cap.isOpened())
t0 = time.time(); n = 0
while time.time() - t0 < 5:
    ok, fr = cap.read()
    if ok:
        n += 1
print('frames in 5s:', n)
cap.release()
PY
