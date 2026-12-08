#!/bin/bash
# 检测模型可用性三段验证（只读 + 独立实例推理，不碰运行中服务）
set -u
R=/home/mic-711on/shi_yan_shi_an_qun1

echo "=== [1] 服务自报 /api/system/info ==="
curl -s --max-time 8 http://127.0.0.1:8000/api/system/info | python3 -c "
import sys, json
d = json.load(sys.stdin)
inf = d.get('inference', {})
print('  inference.backend =', inf.get('backend'), ' providers =', inf.get('providers'))
print('  model             =', inf.get('model_path') or inf.get('model'))
print('  uptime/keys       =', sorted(d.keys())[:12])
" 2>/dev/null || echo "  (system/info 解析失败)"

echo ""
echo "=== [2] 检测管线活性: Influx lab_metrics 最近写入 ==="
curl -s --max-time 8 -G http://127.0.0.1:8086/query \
  --data-urlencode "db=labsafety" \
  --data-urlencode "q=SELECT last(head_count) AS h, last(helmet_count) AS hm, last(smoke_count) AS sk FROM lab_metrics" | python3 -c "
import sys, json, time
d = json.load(sys.stdin)
try:
    v = d['results'][0]['series'][0]['values'][-1]
    import datetime
    ts = datetime.datetime.fromisoformat(v[0].replace('Z', '+00:00')).timestamp()
    age = time.time() - ts
    print(f'  最近写入 {age:.0f}s 前  head={v[1]} helmet={v[2]} smoke={v[3]}  =>  管线{\"活跃\" if age < 60 else \"停滞!\"}')
except Exception as e:
    print('  查询失败:', e)
" 2>/dev/null || echo "  (influx 查询失败)"

echo ""
echo "=== [3] 独立加载生产检测器, 真实帧推理 ==="
cd $R/backend
./venv/bin/python - <<'PY'
import time, cv2, numpy as np
from app.services import detector as D
from app.config import CLASS_NAMES_ZH, MODEL_INPUT_SIZE, MODEL_PATH

t0 = time.time()
det = D.YOLODetector()
print(f'  加载 {time.time()-t0:.1f}s  provider={det.active_provider}  input={det.input_size}  model={MODEL_PATH.name}')
print(f'  ensemble: tool={det.tool_session is not None}({det.tool_input_size})  hires={det.hires_session is not None}({det.hires_input_size})')

cap = cv2.VideoCapture('rtsp://admin:Ss3280972048@192.168.10.15:554/stream1', cv2.CAP_FFMPEG)
ok = cap.isOpened()
print('  取流 open=', ok)
frame = None
if ok:
    for _ in range(5):
        r, f = cap.read()
        if r:
            frame = f
cap.release()
if frame is None:
    print('  !! 取帧失败'); raise SystemExit(1)
print(f'  帧 {frame.shape[1]}x{frame.shape[0]}')

for i in range(3):
    t0 = time.time()
    res = det.detect(frame)
    dt = (time.time() - t0) * 1000
    dets = res.detections if hasattr(res, 'detections') else res
    print(f'  infer#{i+1} {dt:6.1f}ms  det={len(dets)}  has_danger={getattr(res, "has_danger", "-")}')
if dets:
    for d in dets[:12]:
        print(f'    {d.class_name_zh} conf={d.confidence:.3f} box=[{d.bbox[0]:.0f},{d.bbox[1]:.0f},{d.bbox[2]:.0f},{d.bbox[3]:.0f}] danger={d.is_danger}')
else:
    print('    (本帧 0 检出 — 与当前实验室画面无目标/低分数一致)')
print('DETECT_CHECK_DONE')
PY
echo "[exit=$?]"
