#!/bin/bash
# 探两路 RTSP 是否可开可取帧（只读诊断，不改任何状态）
cd /home/mic-711on/shi_yan_shi_an_qun1
./backend/venv/bin/python - <<'PY'
import cv2, time
urls = {
    'd205bac8': 'rtsp://admin:Ss3280972048@192.168.10.15:554/stream1',
    '314e937a': 'rtsp://admin:Ss3280972048@192.168.10.17:554/stream2',
}
for cid, u in urls.items():
    t0 = time.time()
    cap = cv2.VideoCapture(u, cv2.CAP_FFMPEG)
    cap.set(cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 8000)
    ok = cap.isOpened()
    shape = None
    if ok:
        r, f = cap.read()
        shape = None if not r else f.shape
    print(cid, 'open=', ok, 'frame=', shape, f'{time.time()-t0:.1f}s')
    cap.release()
PY
echo PROBE_DONE
