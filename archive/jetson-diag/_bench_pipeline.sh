#!/bin/bash
# 检测流水线分环节计时基准: 用真实摄像头帧测 解码(软/硬)、预处理、推理、后处理、绘制编码 各耗时
# 只读诊断, 不改后端。会临时新建一个 VideoCapture + 一个 CUDA 会话(短时占内存), 测完即退。
VENV=/home/mic-711on/shi_yan_shi_an_qun1/backend/venv
cd /home/mic-711on/shi_yan_shi_an_qun1/backend || exit 1

$VENV/bin/python - <<'PY'
import time, json, urllib.request, numpy as np, cv2, sys

# ---- 取真实 RTSP 地址(不硬编码/不外泄密码) ----
try:
    d = json.load(urllib.request.urlopen("http://127.0.0.1:8000/api/camera/list", timeout=6))
    cams = d if isinstance(d, list) else d.get('cameras', [])
    RTSP = cams[0]['rtsp_url']
    print(f"[info] 摄像头数={len(cams)}  name={cams[0].get('name')}")
except Exception as e:
    print("[ERR] 取不到摄像头:", e); sys.exit(1)

def bench_decode(label, cap_args, n=40):
    try:
        cap = cv2.VideoCapture(RTSP, *cap_args)
    except Exception as e:
        print(f"  {label}: 打开异常 {e}"); return None
    if not cap.isOpened():
        print(f"  {label}: 打不开(不支持)"); cap.release(); return None
    ok, f = cap.read()  # 预热
    if not ok:
        print(f"  {label}: 读不到帧"); cap.release(); return None
    h, w = f.shape[:2]
    ts = []
    for _ in range(n):
        t0 = time.perf_counter(); ok, fr = cap.read(); ts.append((time.perf_counter()-t0)*1000)
        if not ok: break
    cap.release()
    ts = np.array(ts)
    print(f"  {label}: 分辨率={w}x{h}  读帧均值={ts.mean():.1f}ms  中位={np.median(ts):.1f}ms  p95={np.percentile(ts,95):.1f}ms  =>{1000/max(ts.mean(),0.01):.1f}fps")
    return w, h

print("===== A. 解码耗时: 软件(FFMPEG) vs 硬件(NVDEC) =====")
bench_decode("软解 CAP_FFMPEG      ", (cv2.CAP_FFMPEG,))
# 尝试 OpenCV 硬件加速(FFmpeg 后端 NVDEC / VAAPI 等)
try:
    bench_decode("硬解 HW_ACCELERATION", (cv2.CAP_FFMPEG, [cv2.CAP_PROP_HW_ACCELERATION, cv2.VIDEO_ACCELERATION_ANY]))
except Exception as e:
    print("  硬解尝试异常:", e)

print("")
print("===== B. 取一帧用于推理/编码计时 =====")
cap = cv2.VideoCapture(RTSP, cv2.CAP_FFMPEG)
ok, frame = cap.read(); cap.release()
if not ok:
    print("[ERR] 取帧失败"); sys.exit(1)
print(f"  帧尺寸={frame.shape[1]}x{frame.shape[0]}")

print("")
print("===== C. 推理各环节耗时 (加载 CUDA 会话, 预热后计时) =====")
from app.services.detector import get_detector
det = get_detector()
print(f"  provider={det.active_provider}")
# 预热(EXHAUSTIVE 卷积算法搜索首帧很慢, 必须先预热)
for _ in range(5):
    det.detect(frame.copy(), 0, {})
N = 30
t_pre, t_inf, t_post, t_det = [], [], [], []
last_out = None
for _ in range(N):
    t0=time.perf_counter(); tensor=det.preprocess(frame); t1=time.perf_counter()
    out=det.session.run(det.output_names, {det.input_name: tensor}); t2=time.perf_counter()
    dets=det.postprocess(out[0], class_thresholds={}); t3=time.perf_counter()
    last_out=out
    t_pre.append((t1-t0)*1000); t_inf.append((t2-t1)*1000); t_post.append((t3-t2)*1000)
    t_det.append((t3-t0)*1000)
def rep(name, arr):
    a=np.array(arr); print(f"  {name:<14} 均值={a.mean():6.1f}ms  中位={np.median(a):6.1f}ms  p95={np.percentile(a,95):6.1f}ms")
rep("预处理 pre", t_pre); rep("GPU推理 infer", t_inf); rep("后处理 post", t_post); rep("单次 detect 合计", t_det)
print(f"  => 纯推理链路约 {1000/max(np.mean(t_det),0.01):.1f} fps 上限; 候选框数={ (last_out[0].shape) }")

print("")
print("===== D. 绘制+缩放+JPEG编码+base64 耗时 (发送循环每帧的活) =====")
import base64
from app.routers.detection import _encode_frame
for _ in range(3): _encode_frame(frame, [], det)
t_enc=[]
for _ in range(30):
    t0=time.perf_counter(); _encode_frame(frame, [], det); t_enc.append((time.perf_counter()-t0)*1000)
a=np.array(t_enc); print(f"  编码(0检测框) 均值={a.mean():.1f}ms 中位={np.median(a):.1f}ms p95={np.percentile(a,95):.1f}ms =>{1000/max(a.mean(),0.01):.1f}fps上限")
b64len=len(_encode_frame(frame, [], det)); print(f"  单帧base64体积≈{b64len/1024:.0f}KB  (30fps≈{b64len*30/1024/1024:.1f}MB/s 下行)")

print("")
print("===== E. 结论提示 =====")
print("  若 后处理post 或 编码 占比高 => 优先向量化postprocess/限制发送帧率")
print("  若 硬解可用且远快于软解 => 优先换硬解管线")
print("BENCH_DONE")
PY
