#!/bin/bash
# 只读探测海康摄像头 ISAPI: 型号固件 + 主/子码流当前fps配置 + 帧率能力上限 (不改配置)
CAM=192.168.10.17
AUTH='admin:Ss3280972048'

echo "=== 1) 设备信息 (型号/固件/序列号) ==="
curl -s --digest -u "$AUTH" --max-time 6 "http://$CAM/ISAPI/System/deviceInfo" 2>/dev/null \
  | grep -oiE '<(model|firmwareVersion|serialNumber|deviceName|hardwareId)>[^<]*' | sed 's/^/  /'

echo ""
echo "=== 2) 子码流(stream2=ch102) 当前配置 ==="
curl -s --digest -u "$AUTH" --max-time 6 "http://$CAM/ISAPI/Streaming/channels/102" 2>/dev/null \
  | grep -oiE '<(videoCodecType|resolution|width|height|frameRate|maxFrameRate|bitrate|videoResolutionWidth|videoResolutionHeight)>[^<]*' | sed 's/^/  /'

echo ""
echo "=== 3) 主码流(stream1=ch101) 当前配置 ==="
curl -s --digest -u "$AUTH" --max-time 6 "http://$CAM/ISAPI/Streaming/channels/101" 2>/dev/null \
  | grep -oiE '<(videoCodecType|resolution|width|height|frameRate|maxFrameRate|bitrate|videoResolutionWidth|videoResolutionHeight)>[^<]*' | sed 's/^/  /'

echo ""
echo "=== 4) 子码流能力上限 (可选帧率/分辨率) ==="
curl -s --digest -u "$AUTH" --max-time 6 "http://$CAM/ISAPI/Streaming/channels/102/capabilities" 2>/dev/null \
  | grep -oiE '<(frameRate|maxFrameRate|resolutionsAvailable|videoResolutionWidth|videoResolutionHeight)>[^<]*' | head -30 | sed 's/^/  /'

echo ""
echo "=== 5) cv2 确认 stream2 实测抓取率 (源头真相) ==="
cd /home/mic-711on/shi_yan_shi_an_qun1/backend
./venv/bin/python - <<'PY'
import cv2, time
url = "rtsp://admin:Ss3280972048@192.168.10.17:554/stream2"
cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG)
if not cap.isOpened():
    print("  stream2 打不开")
else:
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)); h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS)
    n = 0; t0 = time.time()
    while time.time() - t0 < 4:
        ok, _ = cap.read()
        if ok: n += 1
    dt = time.time() - t0
    print(f"  stream2: {w}x{h} 声明fps={fps} 实测={n/dt:.1f}fps ({n}帧/{dt:.1f}s)")
    cap.release()
PY
echo "=== PROBE_HIK_DONE ==="
