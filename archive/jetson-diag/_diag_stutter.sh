#!/bin/bash
# 卡顿诊断: (1)WS交付fps+帧变化率+抖动 (2)摄像头真实采集率(源头上限) (3)640x480各环节耗时 (4)GPU/CPU占用
VENV=/home/mic-711on/shi_yan_shi_an_qun1/backend/venv
cd /home/mic-711on/shi_yan_shi_an_qun1/backend || exit 1

echo "===== 启动 tegrastats 后台采样 (覆盖整个测试) ====="
timeout 30 tegrastats --interval 500 > /tmp/tegra.log 2>&1 &
TEGRA_PID=$!
sleep 1

$VENV/bin/python - <<'PY'
import asyncio, json, time, urllib.request, sys
import numpy as np, cv2
try:
    import websockets
except ImportError:
    print("[ERR] no websockets"); sys.exit(0)

d = json.load(urllib.request.urlopen("http://127.0.0.1:8000/api/camera/list", timeout=6))
cams = d if isinstance(d, list) else d.get('cameras', [])
cid = cams[0]['id']; RTSP = cams[0]['rtsp_url']
print("[info] cam=%s id=%s" % (cams[0].get('name'), cid))
print("[info] stream=%s" % RTSP.rsplit('@', 1)[-1])

print("")
print("===== 1) WS检测流: 交付fps vs 帧变化率 vs 抖动 (10s) =====")
async def ws_bench():
    uri = "ws://127.0.0.1:8000/api/detection/stream/%s" % cid
    async with websockets.connect(uri, max_size=None, ping_interval=None) as ws:
        total = 0; changes = 0; prev = None; intervals = []; last_t = None
        t0 = time.perf_counter()
        while time.perf_counter() - t0 < 10:
            try:
                msg = await asyncio.wait_for(ws.recv(), timeout=5)
            except asyncio.TimeoutError:
                print("  [warn] 5s 未收到帧"); break
            now = time.perf_counter()
            if last_t is not None: intervals.append((now - last_t) * 1000)
            last_t = now
            try: data = json.loads(msg)
            except Exception: continue
            if data.get('type') == 'detection':
                total += 1
                fr = data.get('frame', '')
                if prev is not None and fr != prev: changes += 1
                prev = fr
        dur = time.perf_counter() - t0
        print("  交付消息=%d / %.1fs => 交付 %.1f fps" % (total, dur, total/dur))
        print("  画面变化次数=%d => 有效新帧 %.1f fps  (重复帧占比=%.0f%%)"
              % (changes, changes/dur, 100*(1 - changes/max(total-1,1))))
        if intervals:
            iv = np.array(intervals)
            print("  帧间隔 中位=%.1fms p95=%.1fms 抖动std=%.1fms"
                  % (np.median(iv), np.percentile(iv,95), iv.std()))
asyncio.run(ws_bench())

print("")
print("===== 2) 摄像头直连采集率 (cv2 紧循环 6s = 源头上限) =====")
cap = cv2.VideoCapture(RTSP, cv2.CAP_FFMPEG)
if cap.isOpened():
    ok, f = cap.read()
    if ok:
        print("  分辨率=%dx%d  CAP_PROP_FPS(声明)=%.1f" % (f.shape[1], f.shape[0], cap.get(cv2.CAP_PROP_FPS)))
        grabs = 0; t0 = time.perf_counter()
        while time.perf_counter() - t0 < 6:
            ok, fr = cap.read()
            if not ok: break
            grabs += 1
        dur = time.perf_counter() - t0
        print("  实际抓取=%d / %.1fs => 摄像头真实产出 %.1f fps  (每帧间隔 %.1fms)"
              % (grabs, dur, grabs/dur, 1000*dur/max(grabs,1)))
    else:
        print("  [ERR] 打开但读不到帧")
    cap.release()
else:
    print("  [ERR] 打不开摄像头")

print("")
print("===== 3) 640x480 下各环节耗时 =====")
from app.services.detector import get_detector
from app.routers.detection import _encode_frame
det = get_detector()
cap = cv2.VideoCapture(RTSP, cv2.CAP_FFMPEG); ok, frame = cap.read(); cap.release()
print("  provider=%s  帧=%dx%d" % (det.active_provider, frame.shape[1], frame.shape[0]))
for _ in range(5): det.detect(frame.copy(), 0, {})
t_dec, t_pre, t_inf, t_post, t_enc = [], [], [], [], []
cap = cv2.VideoCapture(RTSP, cv2.CAP_FFMPEG)
for _ in range(30):
    ta=time.perf_counter(); ok,fr=cap.read(); tb=time.perf_counter()
    if not ok: break
    tensor=det.preprocess(fr); tc=time.perf_counter()
    out=det.session.run(det.output_names, {det.input_name: tensor}); td=time.perf_counter()
    dets=det.postprocess(out[0], class_thresholds={}); te=time.perf_counter()
    _encode_frame(fr, dets, det); tf=time.perf_counter()
    t_dec.append((tb-ta)*1e3); t_pre.append((tc-tb)*1e3); t_inf.append((td-tc)*1e3)
    t_post.append((te-td)*1e3); t_enc.append((tf-te)*1e3)
cap.release()
def rep(n,a):
    a=np.array(a); print("  %-14s 中位=%6.1fms 均值=%6.1fms p95=%6.1fms"%(n,np.median(a),a.mean(),np.percentile(a,95)))
rep("解码 read",t_dec); rep("预处理 pre",t_pre); rep("GPU推理 infer",t_inf); rep("后处理 post",t_post); rep("绘制+编码 enc",t_enc)
tot=np.array(t_dec)+np.array(t_pre)+np.array(t_inf)+np.array(t_post)+np.array(t_enc)
print("  单帧全链路 中位=%.1fms => 上限 %.1f fps" % (np.median(tot), 1000/max(np.median(tot),.01)))
print("[py-done]")
PY

echo ""
echo "===== 4) tegrastats 汇总 (期间 GPU/CPU/内存) ====="
wait $TEGRA_PID 2>/dev/null
if [ -f /tmp/tegra.log ]; then
  echo "  采样条数=$(wc -l < /tmp/tegra.log)"
  grep -oE 'GR3D_FREQ: [0-9]+%' /tmp/tegra.log | grep -oE '[0-9]+' | \
    awk '{s+=$1;n++;if($1>m)m=$1} END{if(n)printf "  GPU(GR3D): 均值=%.0f%% 峰值=%d%%\n",s/n,m; else print "  GPU: 无GR3D数据"}'
  grep -oE 'RAM [0-9]+/[0-9]+MB' /tmp/tegra.log | tail -1 | sed 's/^/  内存 /'
  tail -2 /tmp/tegra.log | grep -oE 'CPU \[[^]]*\]' | tail -1 | sed 's/^/  /'
fi
echo "STUTTER_DIAG_DONE"
