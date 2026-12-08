#!/bin/bash
# TensorRT 部署(单脚本, 安全): 
#   0.后端存活时取RTSP -> 1.停后端(避免GPU争用) -> 2.加TimeoutStartSec drop-in
#   -> 3.离线构建TRT引擎+实测推理 -> 4.重启后端(从缓存秒级加载) -> 5.验证provider
# TRT 若构建失败, detector.py 逐级回退 CUDA/CPU, 后端照常起, 不影响可用性。
set -u
BASE=/home/mic-711on/shi_yan_shi_an_qun1
VENV=$BASE/backend/venv
cd "$BASE/backend" || exit 1

echo "=== 0. 取 RTSP 地址(后端仍存活时) ==="
curl -s --max-time 6 http://127.0.0.1:8000/api/camera/list -o /tmp/cam.json
python3 -c "import json;d=json.load(open('/tmp/cam.json'));c=d if isinstance(d,list) else d.get('cameras',[]);print('  摄像头:',c[0].get('name'),'  有RTSP:',bool(c[0].get('rtsp_url')))" 2>/dev/null || { echo '  [ERR] 取不到摄像头'; }

echo ""
echo "=== 1. 停后端(离线构建期间避免 GPU 争用) ==="
sudo systemctl stop lab-safety-backend
sleep 2
echo "  is-active=$(systemctl is-active lab-safety-backend 2>/dev/null)"

echo ""
echo "=== 2. 加 systemd TimeoutStartSec=600 drop-in(防冷启动TRT构建被杀) ==="
sudo mkdir -p /etc/systemd/system/lab-safety-backend.service.d
printf '[Service]\nTimeoutStartSec=600\n' | sudo tee /etc/systemd/system/lab-safety-backend.service.d/timeout.conf >/dev/null
sudo systemctl daemon-reload
echo "  drop-in:"; systemctl cat lab-safety-backend 2>/dev/null | grep -i TimeoutStartSec | sed 's/^/    /'

echo ""
echo "=== 3. 离线构建 TRT 引擎 + 实测推理 (首次构建可能 1-5 分钟, 耐心等) ==="
$VENV/bin/python - <<'PY'
import time, json, numpy as np, cv2
RTSP = json.load(open('/tmp/cam.json'))
RTSP = (RTSP if isinstance(RTSP, list) else RTSP.get('cameras', []))[0]['rtsp_url']

t0 = time.time()
from app.services.detector import get_detector
det = get_detector()          # 触发 TRT 引擎构建(首次慢, 缓存到 backend/trt_cache)
build = time.time() - t0
print(f"  会话构建耗时={build:.1f}s   provider={det.active_provider}")
print(f"  可用providers={det.ort.get_available_providers()}")

# 取一帧
cap = cv2.VideoCapture(RTSP, cv2.CAP_FFMPEG)
ok, frame = cap.read(); cap.release()
if not ok:
    print("  [ERR] 取帧失败, 无法实测"); raise SystemExit
print(f"  帧尺寸={frame.shape[1]}x{frame.shape[0]}")

# 预热(TRT 首次推理也有惰性初始化)
for _ in range(10):
    det.detect(frame, 0, {})
N = 40
t_pre, t_inf, t_post, t_det = [], [], [], []
for _ in range(N):
    a = time.perf_counter(); tensor = det.preprocess(frame); b = time.perf_counter()
    out = det.session.run(det.output_names, {det.input_name: tensor}); c = time.perf_counter()
    dets = det.postprocess(out[0], class_thresholds={}); d = time.perf_counter()
    t_pre.append((b-a)*1e3); t_inf.append((c-b)*1e3); t_post.append((d-c)*1e3); t_det.append((d-a)*1e3)
def rep(nm, arr):
    x = np.array(arr); print(f"  {nm:<12} 均值={x.mean():6.1f}ms 中位={np.median(x):6.1f}ms p95={np.percentile(x,95):6.1f}ms")
print("  --- 实测(无后端争用, 单路纯性能) ---")
rep("预处理", t_pre); rep("GPU推理", t_inf); rep("后处理", t_post); rep("detect合计", t_det)
print(f"  => 单路检测约 {1000/max(np.mean(t_det),1e-6):.1f} fps 上限")
print(f"  TRT引擎缓存文件:")
import os
cd = os.path.join(os.path.dirname(os.path.abspath('.')), 'backend', 'trt_cache')
for p in ['trt_cache', os.path.join('trt_cache')]:
    if os.path.isdir(p):
        for f in os.listdir(p): print(f"    {f} ({os.path.getsize(os.path.join(p,f))//1024}KB)")
PY
echo "  离线构建/实测结束 rc=$?"

echo ""
echo "=== 4. 重启后端(从 TRT 缓存加载, 应较快) ==="
sudo systemctl start lab-safety-backend
for i in $(seq 1 90); do
  code=$(curl -s --max-time 3 -o /tmp/si.json -w '%{http_code}' http://127.0.0.1:8000/api/system/info 2>/dev/null)
  if [ "$code" = "200" ]; then echo "  ✓ 后端就绪 (第${i}s)"; break; fi
  sleep 1
done

echo ""
echo "=== 5. 验证生产态 provider ==="
echo "  is-active=$(systemctl is-active lab-safety-backend 2>/dev/null)"
python3 -c "import json;i=json.load(open('/tmp/si.json')).get('inference',{});print('  backend=',i.get('backend'),' provider=',i.get('active_provider'),' ort=',i.get('onnxruntime_version'))" 2>/dev/null
journalctl -u lab-safety-backend --no-pager -n 40 2>/dev/null | grep -iE 'TensorRT|CUDA|provider|Detector|error|traceback' | tail -8 | sed 's/^/  /'
rm -f /tmp/cam.json
echo "=== TRT_DEPLOY_DONE ==="
