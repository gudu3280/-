#!/bin/bash
# 对数据库中全部已保存摄像头探测: 在线状态 + ISAPI deviceInfo/通道/帧率capabilities + cv2实测帧率
RROOT=/home/mic-711on/shi_yan_shi_an_qun1
DB=$RROOT/backend/data/detection.db

probe_cam() {
    local CID="$1" URL="$2"
    local HOST=$(echo "$URL" | sed -nE 's#rtsp://[^@]+@([^/:]+).*#\1#p')
    local UP=$(echo "$URL" | sed -nE 's#rtsp://([^@]+)@.*#\1#p')
    echo "----- 摄像头 $CID @ $HOST -----"
    ping -c1 -W1 "$HOST" >/dev/null 2>&1 && echo "ping: OK" || { echo "ping: 不通, 跳过"; return; }

    echo "[ISAPI deviceInfo]"
    curl -s --max-time 6 --digest -u "$UP" "http://$HOST/ISAPI/System/deviceInfo" -o /tmp/_dev.xml -w "  HTTP %{http_code}\n"
    grep -oE '<(model|firmwareVersion|deviceType)>[^<]*' /tmp/_dev.xml 2>/dev/null | sed 's/^/  /'

    for CH in 101 102; do
        echo "[ISAPI channels/$CH 配置]"
        curl -s --max-time 6 --digest -u "$UP" "http://$HOST/ISAPI/Streaming/channels/$CH" -o /tmp/_ch.xml -w "  HTTP %{http_code}\n"
        grep -oE '<(videoResolutionWidth|videoResolutionHeight|videoFrameRate|codecType)>[^<]*' /tmp/_ch.xml 2>/dev/null | sed 's/^/  /' | head -6
        echo "[ISAPI channels/$CH capabilities]"
        curl -s --max-time 6 --digest -u "$UP" "http://$HOST/ISAPI/Streaming/channels/$CH/capabilities" -o /tmp/_cap.xml -w "  HTTP %{http_code}\n"
        python3 - "$CH" <<'PYEOF'
import re, sys
try:
    xml = open('/tmp/_cap.xml', encoding='utf-8', errors='replace').read()
    m = re.search(r'<videoFrameRate.*?</videoFrameRate>', xml, re.S)
    if m:
        s = re.sub(r'\s+', ' ', m.group(0))
        print("  " + s[:400])
    else:
        print("  (无 videoFrameRate 节点; 原始前200字节: " + xml[:200].replace('\n',' ') + ")")
except Exception as e:
    print("  parse fail:", e)
PYEOF
    done

    echo "[cv2 实测帧率 6s]"
    $RROOT/backend/venv/bin/python - "$URL" <<'PYEOF'
import sys, cv2, time
url = sys.argv[1]
cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG)
cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
if not cap.isOpened():
    print("  open fail"); sys.exit(0)
t0 = time.time(); n = 0
while time.time() - t0 < 6.0:
    ok, _ = cap.read()
    if ok: n += 1
dt = time.time() - t0
print(f"  {n} frames / {dt:.1f}s = {n/dt:.1f} fps")
cap.release()
PYEOF
    echo ""
}

python3 - "$DB" <<'PYEOF' > /tmp/_camlist.txt
import sqlite3, sys
c = sqlite3.connect(sys.argv[1])
for r in c.execute("SELECT camera_id, rtsp_url FROM camera_configs ORDER BY id"):
    print(r[0], r[1])
PYEOF

while read -r CID URL; do
    probe_cam "$CID" "$URL"
done < /tmp/_camlist.txt
rm -f /tmp/_camlist.txt /tmp/_dev.xml /tmp/_ch.xml /tmp/_cap.xml
echo "=== done ==="
