#!/bin/bash
# 工具归位检测(ToolDetection)端到端延迟诊断
# 1) WS /api/tool-detection/stream 交付fps + 每帧大小 + 帧间隔抖动 + 重复帧率
# 2) 摄像头真实采集率(源头上限) + 分辨率
# 3) 复现 tool_detection.py 单帧链路各环节耗时: read/pre/infer/post/process_frame/全分辨率绘制/缩放+编码
# 4) 对比"全分辨率绘制→缩放"(现状) vs "先缩放→小图绘制"(优化)
# 5) tegrastats GPU/CPU/内存
VENV=/home/mic-711on/shi_yan_shi_an_qun1/backend/venv
cd /home/mic-711on/shi_yan_shi_an_qun1/backend || exit 1

echo "===== 0) 环境 ====="
echo "provider检测/TRT缓存:"
ls -la trt_cache/*.engine 2>/dev/null | head -3 || echo "  无 TRT 引擎缓存(=> 走 CUDA)"
nvpmodel -q 2>/dev/null | grep -i "NV Power Mode" | head -1 || echo "  nvpmodel 未知"

echo ""
echo "===== 启动 tegrastats 后台采样 ====="
timeout 40 tegrastats --interval 500 > /tmp/tegra_tool.log 2>&1 &
TEGRA_PID=$!
sleep 1

$VENV/bin/python - <<'PY'
import asyncio, json, time, urllib.request, sys, os
import numpy as np, cv2
try:
    import websockets
except ImportError:
    print("[ERR] no websockets lib"); sys.exit(0)

BASE = "http://127.0.0.1:8000"

# ---------- 摄像头信息 ----------
try:
    d = json.load(urllib.request.urlopen(BASE + "/api/camera/list", timeout=6))
except Exception as e:
    print("[ERR] 取摄像头列表失败:", e); sys.exit(0)
cams = d if isinstance(d, list) else d.get('cameras', [])
if not cams:
    print("[ERR] 无摄像头"); sys.exit(0)
cam = next((c for c in cams if c.get('status') == 'connected'), cams[0])
cid = cam['id']; RTSP = cam['rtsp_url']
print("[info] cam=%s id=%s status=%s" % (cam.get('name'), cid, cam.get('status')))
print("[info] stream=%s" % RTSP.rsplit('@', 1)[-1])

# ---------- 1) WS 工具检测流基准 ----------
print("")
print("===== 1) WS /api/tool-detection/stream 交付基准 (12s) =====")
async def ws_bench(dur=12):
    uri = "ws://127.0.0.1:8000/api/tool-detection/stream/%s" % cid
    try:
        ws = await websockets.connect(uri, max_size=None, ping_interval=None)
    except Exception as e:
        print("  [ERR] 连接失败:", e); return
    # 模拟前端发送 config
    try:
        await ws.send(json.dumps({"type":"config","config":{
            "confidence":0.3,"scale":1.0,"link_mode":0,"timeout_seconds":15,
            "short_memory_frames":5,"max_memory_frames":100,"width_ratio":0}}))
    except Exception:
        pass
    n=0; sizes=[]; intervals=[]; last_t=None; changes=0; prev=None; types={}
    t0=time.perf_counter()
    while time.perf_counter()-t0 < dur:
        try:
            msg = await asyncio.wait_for(ws.recv(), timeout=6)
        except asyncio.TimeoutError:
            print("  [warn] 6s 未收到消息"); break
        except Exception as e:
            print("  [warn] recv异常:", e); break
        now=time.perf_counter()
        if last_t is not None: intervals.append((now-last_t)*1000)
        last_t=now
        try: data=json.loads(msg)
        except Exception: continue
        t=data.get('type'); types[t]=types.get(t,0)+1
        if t in ('tool_detection','frame'):
            n+=1; sizes.append(len(msg))
            fr=data.get('frame','')
            if prev is not None and fr!=prev: changes+=1
            prev=fr
    durReal=time.perf_counter()-t0
    try: await ws.close()
    except Exception: pass
    print("  消息类型统计:", types)
    if n==0:
        print("  [ERR] 未收到任何视频帧"); return
    print("  视频帧=%d / %.1fs => 交付 %.2f fps" % (n, durReal, n/durReal))
    if sizes:
        s=np.array(sizes)
        print("  单帧消息体积: 均值=%.1fKB 中位=%.1fKB 最大=%.1fKB => 下行≈%.2f MB/s (%.1f Mbps)"
              % (s.mean()/1024, np.median(s)/1024, s.max()/1024,
                 s.mean()*n/durReal/1024/1024, s.mean()*n/durReal*8/1e6))
    if intervals:
        iv=np.array(intervals[1:]) if len(intervals)>1 else np.array(intervals)
        print("  帧间隔: 均值=%.1fms 中位=%.1fms p95=%.1fms 抖动std=%.1fms"
              % (iv.mean(), np.median(iv), np.percentile(iv,95), iv.std()))
    print("  画面变化=%d => 有效新帧 %.2f fps (重复帧占比=%.0f%%)"
          % (changes, changes/durReal, 100*(1-changes/max(n-1,1))))
asyncio.run(ws_bench())

# ---------- 2) 摄像头真实采集率 ----------
print("")
print("===== 2) 摄像头直连采集率 (紧循环 6s = 源头上限) =====")
os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")
cap = cv2.VideoCapture(RTSP, cv2.CAP_FFMPEG)
if cap.isOpened():
    ok, f = cap.read()
    if ok:
        print("  分辨率=%dx%d  声明FPS=%.1f" % (f.shape[1], f.shape[0], cap.get(cv2.CAP_PROP_FPS)))
        grabs=0; t0=time.perf_counter()
        while time.perf_counter()-t0 < 6:
            ok, fr = cap.read()
            if not ok: break
            grabs+=1
        durR=time.perf_counter()-t0
        print("  实际抓取=%d / %.1fs => 摄像头真实产出 %.2f fps (每帧间隔 %.1fms)"
              % (grabs, durR, grabs/durR, 1000*durR/max(grabs,1)))
    else:
        print("  [ERR] 打开但读不到帧")
    cap.release()
else:
    print("  [ERR] 打不开摄像头")

# ---------- 3) 单帧链路各环节耗时 ----------
print("")
print("===== 3) tool_detection.py 单帧链路各环节耗时 (30帧) =====")
from app.services.detector import get_detector
from app.services.tool_detection_service import get_tool_detection_service
from app.routers.tool_detection import (
    _draw_label, TOOL_DISPLAY_WIDTH, TOOL_JPEG_QUALITY,
    TOOL_CLASS_LIST, TOOL_CLASS_NAMES, _safe_detect, _detect_lock
)
det = get_detector()
print("  provider=%s  输入=%d" % (getattr(det,'active_provider','?'), det.input_size))
tservice = get_tool_detection_service()
# 尝试加载区域
try:
    rf = "data/tool_regions/%s_regions.json" % cid
    if os.path.exists(rf):
        tservice.load_regions(cid, json.load(open(rf, encoding='utf-8')))
        print("  已加载区域: %s" % list(tservice.get_state(cid).regions.keys()))
    else:
        print("  无区域配置文件(区域绘制环节按0区域计)")
except Exception as e:
    print("  区域加载异常:", e)

cap = cv2.VideoCapture(RTSP, cv2.CAP_FFMPEG)
ok, frame0 = cap.read()
if not ok:
    print("  [ERR] 取帧失败"); cap.release(); sys.exit(0)
FH, FW = frame0.shape[:2]
# 预热
for _ in range(6): det.detect(frame0.copy(), 0, {})

t_read=[];t_pre=[];t_inf=[];t_post=[];t_pf=[];t_drawfull=[];t_enc=[];t_drawsmall=[];t_encsmall=[]
sz_cur=[];sz_opt=[]
def encode_cur(frm):
    h,w=frm.shape[:2]
    if w>TOOL_DISPLAY_WIDTH:
        nw=TOOL_DISPLAY_WIDTH; nh=int(h*nw/w)
        frm=cv2.resize(frm,(nw,nh),interpolation=cv2.INTER_NEAREST)
    _,buf=cv2.imencode('.jpg',frm,[cv2.IMWRITE_JPEG_QUALITY,TOOL_JPEG_QUALITY])
    return base64_len(buf)
def base64_len(buf):
    import base64; return len(base64.b64encode(buf))
def draw_all(ann, dets, tr, scale_factor):
    st = tservice.get_state(cid)
    box_th=max(1,int(1.5*scale_factor)); line_th=max(1,int(1*scale_factor))
    fs=0.3*scale_factor
    for label,region in st.regions.items():
        rx1,ry1,rx2,ry2=map(int,region.box)
        cx=(rx1+rx2)//2; cy=(ry1+ry2)//2; half=max(rx2-rx1,ry2-ry1)//2
        cv2.rectangle(ann,(cx-half,cy-half),(cx+half,cy+half),(0,165,255),box_th)
        _draw_label(ann,label,cx-half,cy-half,(0,165,255),font_size=max(20,int(28*scale_factor)))
    for d in dets:
        x1,y1,x2,y2=map(int,d.bbox)
        cv2.rectangle(ann,(x1,y1),(x2,y2),(0,255,0),box_th)
        _draw_label(ann,"%s %.0f%%"%(d.class_name,d.confidence*100),x1,y1,(0,255,0),font_size=max(20,int(28*scale_factor)))
    cv2.putText(ann,"Detected: %d"%len(tr.all_detected),(10,int(30*scale_factor)),cv2.FONT_HERSHEY_SIMPLEX,fs,(255,255,255),line_th)

sf = max(0.25, min(1.0, (FH/1080)**0.7))
for _ in range(30):
    ta=time.perf_counter(); ok,fr=cap.read(); tb=time.perf_counter()
    if not ok: break
    tensor=det.preprocess(fr); tc=time.perf_counter()
    out=det.session.run(det.output_names,{det.input_name:tensor}); td=time.perf_counter()
    dets=det.postprocess(out[0],class_thresholds={}); te=time.perf_counter()
    tool_dets=[x for x in dets if x.class_name in TOOL_CLASS_LIST]
    tr=tservice.process_frame(cid, fr, tool_dets, 0); tf=time.perf_counter()
    # 全分辨率绘制
    ann=fr.copy(); draw_all(ann, tool_dets, tr, sf); tg=time.perf_counter()
    b1=encode_cur(ann); th=time.perf_counter(); sz_cur.append(b1/1024)
    # 优化: 先缩放到960再绘制
    nw=TOOL_DISPLAY_WIDTH if FW>TOOL_DISPLAY_WIDTH else FW
    nh=int(FH*nw/FW); small=cv2.resize(fr,(nw,nh),interpolation=cv2.INTER_LINEAR); ti=time.perf_counter()
    draw_all(small, tool_dets, tr, sf); tj=time.perf_counter()
    _,buf2=cv2.imencode('.jpg',small,[cv2.IMWRITE_JPEG_QUALITY,TOOL_JPEG_QUALITY]); b2=base64_len(buf2); tk=time.perf_counter(); sz_opt.append(b2/1024)
    t_read.append((tb-ta)*1e3); t_pre.append((tc-tb)*1e3); t_inf.append((td-tc)*1e3)
    t_post.append((te-td)*1e3); t_pf.append((tf-te)*1e3)
    t_drawfull.append((tg-tf)*1e3); t_enc.append((th-tg)*1e3)
    t_drawsmall.append((tk-ti)*1e3); t_encsmall.append((tj-ti)*1e3)
cap.release()
def rep(nm,a):
    a=np.array(a); print("  %-16s 中位=%6.1fms 均值=%6.1fms p95=%6.1fms"%(nm,np.median(a),a.mean(),np.percentile(a,95)))
rep("read解码",t_read); rep("preprocess",t_pre); rep("GPU infer",t_inf)
rep("postprocess",t_post); rep("process_frame",t_pf); rep("全分辨率绘制",t_drawfull); rep("缩放+编码(现状)",t_enc)
print("  --- 优化路径(先缩放到%d再绘制) ---" % TOOL_DISPLAY_WIDTH)
rep("小图绘制",t_drawsmall); rep("小图编码",t_encsmall)
cur=(np.array(t_pre)+np.array(t_inf)+np.array(t_post)+np.array(t_pf)+np.array(t_drawfull)+np.array(t_enc))
opt=(np.array(t_pre)+np.array(t_inf)+np.array(t_post)+np.array(t_pf)+np.array(t_drawsmall)+np.array(t_encsmall))
print("  单帧后端计算(不含read) 现状 中位=%.1fms => 上限%.1f fps"%(np.median(cur),1000/max(np.median(cur),.01)))
print("  单帧后端计算(不含read) 优化 中位=%.1fms => 上限%.1f fps"%(np.median(opt),1000/max(np.median(opt),.01)))
print("  帧尺寸=%dx%d  编码后base64均值: 现状=%.1fKB 优化=%.1fKB"%(FW,FH,np.mean(sz_cur),np.mean(sz_opt)))
print("[py-done]")
PY

echo ""
echo "===== 4) tegrastats 汇总 (GPU/CPU/内存) ====="
wait $TEGRA_PID 2>/dev/null
if [ -f /tmp/tegra_tool.log ]; then
  echo "  采样条数=$(wc -l < /tmp/tegra_tool.log)"
  grep -oE 'GR3D_FREQ: [0-9]+%' /tmp/tegra_tool.log | grep -oE '[0-9]+' | \
    awk '{s+=$1;n++;if($1>m)m=$1} END{if(n)printf "  GPU(GR3D): 均值=%.0f%% 峰值=%d%%\n",s/n,m; else print "  GPU: 无GR3D数据"}'
  grep -oE 'RAM [0-9]+/[0-9]+MB' /tmp/tegra_tool.log | tail -1 | sed 's/^/  内存 /'
  tail -2 /tmp/tegra_tool.log | grep -oE 'CPU \[[^]]*\]' | tail -1 | sed 's/^/  /'
fi

echo ""
echo "===== 5) 后端进程 CPU/线程 ====="
BPID=$(systemctl show -p MainPID --value lab-safety-backend 2>/dev/null)
if [ -n "$BPID" ] && [ "$BPID" != "0" ]; then
  ps -o pid,%cpu,%mem,nlwp,etime,cmd -p "$BPID" 2>/dev/null | sed 's/^/  /'
  echo "  线程数(nlwp)见上; top线程:"
  top -H -b -n1 -p "$BPID" 2>/dev/null | tail -12 | sed 's/^/    /'
fi
echo "TOOL_LATENCY_DIAG_DONE"
