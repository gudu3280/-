#!/bin/bash
# 切换摄像头到 640x480 子码流(stream2): 停后端 -> 备份+改DB -> 起后端 -> 验证连接/分辨率/推理后端
BASE=/home/mic-711on/shi_yan_shi_an_qun1
DB=$BASE/backend/data/detection.db
PY=$BASE/backend/venv/bin/python
SVC=lab-safety-backend
CAM_ID='314e937a'
NEW_URL='rtsp://admin:Ss3280972048@192.168.10.17:554/stream2'

echo "===== 1) 停止后端 (释放 stream1 连接 + 解锁 DB) ====="
sudo systemctl stop $SVC
sleep 2
echo "  is-active=$(systemctl is-active $SVC 2>/dev/null)"

echo ""
echo "===== 2) 备份 + 更新 DB rtsp_url -> stream2(640x480) ====="
cp -a "$DB" "$DB.bak.$(date +%Y%m%d_%H%M%S)" && echo "  已备份 DB"
$PY - "$DB" "$CAM_ID" "$NEW_URL" <<'PYEOF'
import sqlite3, sys
db, cam, url = sys.argv[1], sys.argv[2], sys.argv[3]
con = sqlite3.connect(db); cur = con.cursor()
print("  before:", cur.execute("SELECT camera_id, rtsp_url FROM camera_configs").fetchall())
cur.execute("UPDATE camera_configs SET rtsp_url=? WHERE camera_id=?", (url, cam))
con.commit()
print("  rows_updated:", cur.rowcount)
print("  after :", cur.execute("SELECT camera_id, rtsp_url FROM camera_configs").fetchall())
con.close()
PYEOF

echo ""
echo "===== 3) 启动后端 + 等待就绪 (最多40s) ====="
sudo systemctl start $SVC
for i in $(seq 1 40); do
  code=$(curl -s --max-time 3 -o /tmp/si.json -w '%{http_code}' http://127.0.0.1:8000/api/system/info 2>/dev/null)
  if [ "$code" = "200" ]; then echo "  [OK] 后端就绪 (第${i}s, http=200)"; break; fi
  sleep 1
done
echo "  is-active=$(systemctl is-active $SVC 2>/dev/null)"
echo "  等待摄像头自动重连并抓到首帧 (6s)..."
sleep 6

echo ""
echo "===== 4) 验证: 摄像头连接 + 推理后端 ====="
curl -s --max-time 5 http://127.0.0.1:8000/api/camera/list -o /tmp/cams.json 2>/dev/null
$PY - <<'PYEOF'
import json
try:
    d = json.load(open('/tmp/cams.json'))
    cams = d.get('cameras', []) if isinstance(d, dict) else d
    for c in cams:
        print("  camera:", c.get('id'), "status=", c.get('status'), "url=", c.get('rtsp_url'))
except Exception as e:
    print("  [ERR] camera/list:", e)
try:
    i = json.load(open('/tmp/si.json')).get('inference', {})
    print("  inference: backend=", i.get('backend'), "provider=", i.get('active_provider'), "ort=", i.get('onnxruntime_version'))
except Exception as e:
    print("  [ERR] system/info:", e)
PYEOF

echo ""
echo "===== 5) snapshot 实际分辨率 (期望 640x480, 带重试) ====="
CAM_ID='314e937a'
for t in 1 2 3; do
  curl -s --max-time 6 "http://127.0.0.1:8000/api/camera/$CAM_ID/snapshot" -o /tmp/snap.jpg 2>/dev/null
  sz=$(stat -c%s /tmp/snap.jpg 2>/dev/null || echo 0)
  if [ "$sz" -gt 1000 ]; then break; fi
  sleep 2
done
$PY - <<'PYEOF'
import cv2, os
p = '/tmp/snap.jpg'
if os.path.exists(p) and os.path.getsize(p) > 0:
    img = cv2.imread(p)
    if img is not None:
        print("  [OK] snapshot 分辨率 = %dx%d   JPEG=%dKB" % (img.shape[1], img.shape[0], os.path.getsize(p)//1024))
    else:
        print("  [ERR] snapshot 解码失败")
else:
    print("  [ERR] snapshot 为空/不存在 (摄像头可能未连上)")
PYEOF

echo ""
echo "===== 6) 启动日志尾部 (摄像头重连/provider/报错) ====="
journalctl -u $SVC --no-pager -n 40 2>/dev/null | grep -iE 'camera|摄像|stream|connect|error|provider|cuda|detect|加载' | tail -12 | sed 's/^/  /'
echo "=== SWITCH_DONE ==="
