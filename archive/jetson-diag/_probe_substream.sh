#!/bin/bash
# 探测摄像头子码流：读 DB 当前配置 + 用 cv2(同 app 解码路径)实测各候选流分辨率
BASE=/home/mic-711on/shi_yan_shi_an_qun1
PY=$BASE/backend/venv/bin/python

cat > /tmp/_probe_cam.py <<'PYEOF'
import cv2, sqlite3, time, os

DB = "/home/mic-711on/shi_yan_shi_an_qun1/backend/data/detection.db"

print("===== 1) 当前 camera_configs =====")
if os.path.exists(DB):
    con = sqlite3.connect(DB)
    cur = con.cursor()
    try:
        rows = cur.execute(
            "SELECT camera_id, name, rtsp_url, auto_connect FROM camera_configs").fetchall()
        for r in rows:
            print("  id=%s name=%r auto=%s" % (r[0], r[1], r[3]))
            print("    url=%s" % r[2])
        if not rows:
            print("  (empty table)")
    except Exception as e:
        print("  ERR:", e)
    con.close()
else:
    print("  DB not found:", DB)

print("")
print("===== 2) probe candidate RTSP (cv2 CAP_FFMPEG, same as app) =====")
# 子码流候选优先探测（app 当前占用 stream1，摄像头一般支持多连接）
cands = [
    ("stream2 sub-candidate", "rtsp://admin:Ss3280972048@192.168.10.17:554/stream2"),
    ("stream1 current-main ", "rtsp://admin:Ss3280972048@192.168.10.17:554/stream1"),
]
for label, url in cands:
    print("")
    print("--- %s ---" % label)
    print("  %s" % url)
    t0 = time.time()
    cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG)
    if not cap.isOpened():
        print("  [X] cannot open (%.1fs) -- substream may not exist" % (time.time() - t0))
        cap.release()
        continue
    ok, frame = cap.read()
    dt = time.time() - t0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS)
    if ok and frame is not None:
        print("  [OK] real_frame=%dx%d  prop=%dx%d  fps=%.1f  first_frame=%.2fs"
              % (frame.shape[1], frame.shape[0], w, h, fps, dt))
    else:
        print("  [?] opened but no frame  prop=%dx%d fps=%.1f" % (w, h, fps))
    cap.release()

print("")
print("[done]")
PYEOF

$PY /tmp/_probe_cam.py
echo ""
echo "===== 3) ffprobe/ffmpeg availability ====="
which ffprobe ffmpeg 2>/dev/null || echo "  (none)"
