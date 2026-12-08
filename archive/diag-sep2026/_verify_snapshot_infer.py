"""快速验证：snapshot 取帧 + 直接推理，隔离"通道顺序(RGB/BGR)"这一唯一变量对工具检出的影响。

背景：实时管线 detector.py 做了 cvtColor(BGR2RGB) 再喂模型；图片脚本 _exp_scale.py 直接喂 BGR。
两条管线其余部分(letterbox/pad114/居中/÷255/NCHW)完全一致，唯一差异就是 R、B 通道是否互换。
本脚本在【同一帧】上对比 {RGB(实时), BGR(图片)} × {640,1280} + SAHI 2x2，
报告每类"原始最高置信度"(未经阈值过滤，能看到 0.03 这种低分)、检出数、单帧耗时。

用法:
  本地(校验 harness + tree_hard_hat 图):  python artifacts/tmp/_verify_snapshot_infer.py
  板端(真实俯拍 snapshot 帧):             cd $BASE && ./venv/bin/python /tmp/_verify_snapshot_infer.py
ENV:
  CAM_ID       snapshot 摄像头 id  (默认 d205bac8)
  BACKEND      snapshot 基址        (默认 http://127.0.0.1:8000)
  VERIFY_BASE  仓库根(定位 模型/ 与 tree_hard_hat*.jpg, 默认 CWD)
"""
import os
os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')
import sys
import time
import glob
import urllib.request
import numpy as np
import cv2
import onnxruntime as ort

NAMES = {0: 'flame', 1: 'flipflop', 2: 'multimeter', 3: 'longnosepliers', 4: 'screwdriver',
         5: 'fall', 6: 'smoking', 7: 'wirestripper', 8: 'smoke', 9: 'head', 10: 'helmet'}
ZH = {'flame': '火焰', 'flipflop': '拖鞋', 'multimeter': '万用表', 'longnosepliers': '尖嘴钳',
      'screwdriver': '螺丝刀', 'fall': '跌倒', 'smoking': '吸烟', 'wirestripper': '剥线钳',
      'smoke': '烟雾', 'head': '人头', 'helmet': '安全帽'}
NC = len(NAMES)
TOOL_CLS = [2, 3, 4, 7]   # 万用表/尖嘴钳/螺丝刀/剥线钳 —— 关注的工具类

BASE = os.environ.get('VERIFY_BASE', os.getcwd())
CAM_ID = os.environ.get('CAM_ID', 'd205bac8')
BACKEND = os.environ.get('BACKEND', 'http://127.0.0.1:8000')
M640 = os.path.join(BASE, '模型', 'yolov26n_best.onnx')
M1280 = os.path.join(BASE, '模型', 'yolov26n_best_1280.onnx')


def make_sess(path):
    provs = ort.get_available_providers()
    want = [p for p in ('TensorrtExecutionProvider', 'CUDAExecutionProvider', 'CPUExecutionProvider')
            if p in provs]
    s = ort.InferenceSession(path, providers=want or None)
    return s, (s.get_providers()[0] if s.get_providers() else '?')


def letterbox(img, size, to_rgb):
    """与 _exp_scale.py 一致的 letterbox；to_rgb=True 复刻 detector.py(喂RGB)，False 复刻图片脚本(喂BGR)。"""
    if to_rgb:
        img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    h, w = img.shape[:2]
    s = min(size / w, size / h)
    nw, nh = int(w * s), int(h * s)
    r = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_LINEAR)
    pad = np.full((size, size, 3), 114, np.uint8)
    px, py = (size - nw) // 2, (size - nh) // 2
    pad[py:py + nh, px:px + nw] = r
    t = pad.astype(np.float32) / 255.0
    return t.transpose(2, 0, 1)[None], s, px, py


def norm_out(out):
    """统一成 (boxes, 4+NC)：squeeze batch，必要时转置 one-to-many 布局。"""
    out = np.asarray(out)
    while out.ndim > 2:
        out = out[0]
    if out.shape[0] in (4 + NC, 5 + NC) and out.shape[1] not in (4 + NC, 5 + NC):
        out = out.T
    return out


def infer(sess, t):
    return sess.run(None, {sess.get_inputs()[0].name: t})[0]


def nms_per_class(boxes, cids, cfs, iou):
    keep = []
    for c in np.unique(cids):
        idx = np.where(cids == c)[0]
        bb = boxes[idx].astype(np.float32)
        sc = cfs[idx].astype(np.float32)
        order = sc.argsort()[::-1]
        pick = []
        while order.size:
            i = order[0]
            pick.append(idx[i])
            if order.size == 1:
                break
            rest = order[1:]
            xx1 = np.maximum(bb[i, 0], bb[rest, 0]); yy1 = np.maximum(bb[i, 1], bb[rest, 1])
            xx2 = np.minimum(bb[i, 2], bb[rest, 2]); yy2 = np.minimum(bb[i, 3], bb[rest, 3])
            inter = np.maximum(0, xx2 - xx1) * np.maximum(0, yy2 - yy1)
            a1 = (bb[i, 2] - bb[i, 0]) * (bb[i, 3] - bb[i, 1])
            a2 = (bb[rest, 2] - bb[rest, 0]) * (bb[rest, 3] - bb[rest, 1])
            iou_v = inter / (a1 + a2 - inter + 1e-9)
            order = rest[iou_v < iou]
        keep.extend(pick)
    return np.array(sorted(keep), dtype=int)


def post(raw, s, px, py, W, H, conf, iou):
    p = norm_out(raw)
    cs = p[:, -NC:]
    cid = cs.argmax(1); cf = cs.max(1)
    m = cf >= conf
    p, cid, cf = p[m], cid[m], cf[m]
    if len(p) == 0:
        return np.zeros((0, 4)), np.zeros(0, int), np.zeros(0)
    cx, cy, w, h = p[:, 0], p[:, 1], p[:, 2], p[:, 3]
    x1 = np.clip((cx - w / 2 - px) / s, 0, W); y1 = np.clip((cy - h / 2 - py) / s, 0, H)
    x2 = np.clip((cx + w / 2 - px) / s, 0, W); y2 = np.clip((cy + h / 2 - py) / s, 0, H)
    boxes = np.stack([x1, y1, x2, y2], 1)
    k = nms_per_class(boxes, cid, cf, iou)
    return boxes[k], cid[k], cf[k]


def tiles2x2(img, overlap=0.15):
    h, w = img.shape[:2]
    th, tw = int(h * (0.5 + overlap)), int(w * (0.5 + overlap))
    out = []
    for iy in (0, 1):
        for ix in (0, 1):
            x0 = 0 if ix == 0 else w - tw
            y0 = 0 if iy == 0 else h - th
            out.append((img[y0:y0 + th, x0:x0 + tw], x0, y0))
    return out


def merge(all_b, all_c, all_f, iou=0.5):
    if not all_b:
        return np.zeros((0, 4)), np.zeros(0, int), np.zeros(0)
    b = np.concatenate(all_b); c = np.concatenate(all_c); f = np.concatenate(all_f)
    k = nms_per_class(b, c, f, iou)
    return b[k], c[k], f[k]


def hist(cids):
    d = {}
    for i in cids:
        d[ZH[NAMES[int(i)]]] = d.get(ZH[NAMES[int(i)]], 0) + 1
    return d


def raw_top(sess, size, img, to_rgb, k=6):
    """每类原始最高置信度(未过滤) + 工具类专项 + 推理耗时。"""
    t, _, _, _ = letterbox(img, size, to_rgb)
    t0 = time.perf_counter()
    out = norm_out(infer(sess, t))
    ms = (time.perf_counter() - t0) * 1000
    cmax = out[:, -NC:].max(axis=0)
    order = np.argsort(cmax)[::-1][:k]
    tops = [(ZH[NAMES[int(c)]], round(float(cmax[c]), 3)) for c in order]
    tool = {ZH[NAMES[c]]: round(float(cmax[c]), 3) for c in TOOL_CLS}
    return tops, tool, ms


def run_det(sess, size, img, to_rgb, conf, iou, ox=0.0, oy=0.0):
    t, s, px, py = letterbox(img, size, to_rgb)
    t0 = time.perf_counter()
    raw = infer(sess, t)
    ms = (time.perf_counter() - t0) * 1000
    h, w = img.shape[:2]
    b, c, f = post(raw, s, px, py, w, h, conf, iou)
    if len(b):
        b = b + np.array([ox, oy, ox, oy])
    return b, c, f, ms


def process_frame(tag, img, s640, s1280):
    H, W = img.shape[:2]
    print(f"\n===== {tag} ({W}x{H}) =====")
    for size, sess in ((640, s640), (1280, s1280)):
        if sess is None:
            print(f"  [{size}] 模型缺失，跳过")
            continue
        for chan, to_rgb in (('RGB实时', True), ('BGR图片', False)):
            tops, tool, ms = raw_top(sess, size, img, to_rgb)
            _, c, _, _ = run_det(sess, size, img, to_rgb, 0.25, 0.45)
            print(f"  [{size} {chan}] infer {ms:6.1f}ms  raw_top={tops}")
            print(f"        工具类原始分={tool}  det@0.25={hist(c)}")
        for chan, to_rgb in (('RGB', True), ('BGR', False)):
            bs, cs, fs = [], [], []
            for tile, ox, oy in tiles2x2(img):
                b, c, f, _ = run_det(sess, size, tile, to_rgb, 0.25, 0.70, ox, oy)
                bs.append(b); cs.append(c); fs.append(f)
            fb, fc, ff, _ = run_det(sess, size, img, to_rgb, 0.25, 0.70)
            mb, mc, mf = merge([fb] + bs, [fc] + cs, [ff] + fs)
            print(f"  [SAHI 2x2@{size} {chan}] det@0.25={hist(mc)}")


def timing(img, sess):
    """端到端(letterbox+infer)@640 生产 provider 的吞吐，验证 <50ms / ≥20fps。"""
    if sess is None:
        return
    for _ in range(3):
        t, _, _, _ = letterbox(img, 640, True)
        infer(sess, t)
    t0 = time.perf_counter()
    N = 20
    for _ in range(N):
        t, _, _, _ = letterbox(img, 640, True)
        infer(sess, t)
    ms = (time.perf_counter() - t0) / N * 1000
    print(f"\n[timing] 640 letterbox+infer {ms:.1f}ms/帧  =>  {1000.0 / ms:.1f} fps "
          f"({'达标<50ms' if ms < 50 else '未达标'})")


def main():
    print("providers avail:", ort.get_available_providers())
    s640, p640 = make_sess(M640) if os.path.isfile(M640) else (None, '-')
    s1280, p1280 = make_sess(M1280) if os.path.isfile(M1280) else (None, '-')
    print(f"640 model : {M640}  exists={s640 is not None}  provider={p640}")
    print(f"1280 model: {M1280}  exists={s1280 is not None}  provider={p1280}")

    # 1) 真实俯拍 snapshot（板端可取；本地无后端会跳过）
    try:
        t0 = time.perf_counter()
        raw = urllib.request.urlopen(f"{BACKEND}/api/camera/{CAM_ID}/snapshot", timeout=10).read()
        dt = (time.perf_counter() - t0) * 1000
        frame = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
        print(f"\n[snapshot] {CAM_ID} bytes={len(raw)} fetch={dt:.0f}ms shape={frame.shape}")
        process_frame(f"live_snapshot({CAM_ID})", frame, s640, s1280)
        timing(frame, s640)
    except Exception as e:
        print(f"\n[snapshot] 不可用({type(e).__name__}: {e}) — 本地无后端属正常，板端应能取到")

    # 2) 待测图：显式传入的路径(sys.argv) 优先，其次本地 tree_hard_hat(harness 校验)
    imgs = [a for a in sys.argv[1:] if os.path.isfile(a)]
    if not imgs:
        imgs = sorted(glob.glob(os.path.join(BASE, 'tree_hard_hat*.jpg')))
        imgs += sorted(glob.glob(os.path.join(BASE, 'artifacts', 'tmp', 'tree_hard_hat*.jpg')))
    seen = set()
    for p in imgs:
        rp = os.path.realpath(p)
        if rp in seen or p.endswith('_ann640.jpg'):
            continue
        seen.add(rp)
        im = cv2.imread(p)
        if im is None:
            continue
        process_frame(os.path.basename(p), im, s640, s1280)

    print("\n=== VERIFY_DONE ===")


if __name__ == '__main__':
    main()
