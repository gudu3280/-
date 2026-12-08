#!/bin/bash
# 实测主码流(stream1)送检参数: 分辨率/帧率/编码 + 5秒实取帧率（只读诊断）
cd /home/mic-711on/shi_yan_shi_an_qun1
./backend/venv/bin/python - <<'PY'
import cv2, time
u = 'rtsp://admin:Ss3280972048@192.168.10.15:554/stream1'
cap = cv2.VideoCapture(u, cv2.CAP_FFMPEG)
print('open=', cap.isOpened())
if cap.isOpened():
    fourcc = int(cap.get(cv2.CAP_PROP_FOURCC))
    cc = ''.join(chr((fourcc >> 8 * i) & 0xFF) for i in range(4))
    print(f'w={int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))} h={int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))} '
          f'fps_prop={cap.get(cv2.CAP_PROP_FPS):.2f} fourcc={cc}')
    n = 0
    t0 = time.time()
    while time.time() - t0 < 5.0:
        if cap.read()[0]:
            n += 1
    dt = time.time() - t0
    print(f'measured: {n} frames / {dt:.1f}s = {n / dt:.2f} fps')
cap.release()
PY
echo STREAM_PROBE_DONE
