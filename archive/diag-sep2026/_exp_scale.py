"""尺度/阈值敏感性实验（不重训，仅推理侧）：量化 conf/iou/imgsz/切片TTA 对检出数量的影响。
用法: python artifacts/tmp/_exp_scale.py
"""
import os
os.environ['KMP_DUPLICATE_LIB_OK'] = 'TRUE'
import cv2
import numpy as np
import onnxruntime as ort
import time

NAMES = {0: 'flame', 1: 'flipflop', 2: 'multimeter', 3: 'longnosepliers', 4: 'screwdriver',
         5: 'fall', 6: 'smoking', 7: 'wirestripper', 8: 'smoke', 9: 'head', 10: 'helmet'}
NC = len(NAMES)
IMGS = ['tree_hard_hat_workers1774_png.rf.ab2815610ac19a8e62b2644e0213ecc3.jpg',
        'tree_hard_hat_workers239_png.rf.42e9bd5a6bbe29e03f451835679b97ad.jpg']


def sess(path):
    return ort.InferenceSession(path, providers=['CPUExecutionProvider'])


def letterbox(img, size):
    h, w = img.shape[:2]
    s = min(size / w, size / h)
    nw, nh = int(w * s), int(h * s)
    r = cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2RGB), (nw, nh), interpolation=cv2.INTER_LINEAR)
    pad = np.full((size, size, 3), 114, np.uint8)
    px, py = (size - nw) // 2, (size - nh) // 2
    pad[py:py + nh, px:px + nw] = r
    t = pad.astype(np.float32) / 255.0
    return t.transpose(2, 0, 1)[None], s, px, py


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
    p = np.asarray(raw)[0].T                      # (boxes, 4+nc)
    cs = p[:, 4:]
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


def run(ses, size, img, conf, iou, ox=0.0, oy=0.0):
    """对 img(或其切片) 推理并把框映射回 img 局部坐标 + 偏移(ox,oy)"""
    t, s, px, py = letterbox(img, size)
    t0 = time.time()
    raw = ses.run(None, {ses.get_inputs()[0].name: t})[0]
    ms = (time.time() - t0) * 1000
    h, w = img.shape[:2]
    b, c, f = post(raw, s, px, py, w, h, conf, iou)
    if len(b):
        b = b + np.array([ox, oy, ox, oy])
    return b, c, f, ms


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


def summarize(tag, b, c, f, min_area=800):
    areas = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1]) if len(b) else np.zeros(0)
    killed = int((areas < min_area).sum()) if len(b) else 0
    cnt = {}
    for i in range(len(c)):
        if areas[i] >= min_area:
            cnt[NAMES[int(c[i])]] = cnt.get(NAMES[int(c[i])], 0) + 1
    hel = sorted([round(float(a)) for a in areas[(c == 10)]]) if len(c) else []
    hd = sorted([round(float(a)) for a in areas[(c == 9)]]) if len(c) else []
    print(f"  {tag:34s} det={len(b):3d} killed_by_MIN_AREA={killed:2d} "
          f"counts={cnt if cnt else '{}'}")
    if hel:
        print(f"      helmet_areas={hel}")
    if hd:
        print(f"      head_areas  ={hd}")
    return cnt


def main():
    s640 = sess(r'模型/yolov26n_best.onnx')
    s1280 = sess(r'模型/yolov26n_best_1280.onnx')
    for path in IMGS:
        img = cv2.imread(path)
        H, W = img.shape[:2]
        print(f"\n===== {path} ({W}x{H}) =====")
        for tag, ses, size in [('full@640', s640, 640), ('full@1280', s1280, 1280)]:
            for conf in (0.25, 0.40, 0.50):
                for iou in (0.45, 0.70):
                    b, c, f, ms = run(ses, size, img, conf, iou)
                    summarize(f"{tag} conf={conf} iou={iou} [{ms:.0f}ms]", b, c, f)
        # hflip TTA @1280 conf=0.25
        fb, fc, ff, _ = run(s1280, 1280, img, 0.25, 0.70)
        fl = cv2.flip(img, 1)
        b2, c2, f2, _ = run(s1280, 1280, fl, 0.25, 0.70)
        if len(b2):
            b2 = np.stack([W - b2[:, 2], b2[:, 1], W - b2[:, 0], b2[:, 3]], 1)
        mb, mc, mf = merge([fb, b2], [fc, c2], [ff, f2])
        summarize("TTA hflip@1280 conf=0.25", mb, mc, mf)
        # 2x2 切片 @640 conf=0.25 (等效2x数字变焦)
        bs, cs, fs = [], [], []
        for tile, ox, oy in tiles2x2(img):
            b, c, f, _ = run(s640, 640, tile, 0.25, 0.70, ox, oy)
            bs.append(b); cs.append(c); fs.append(f)
        fb2, fc2, ff2, _ = run(s640, 640, img, 0.25, 0.70)
        mb, mc, mf = merge([fb2] + bs, [fc2] + cs, [ff2] + fs)
        summarize("SAHI 2x2@640 + full conf=0.25", mb, mc, mf)


if __name__ == '__main__':
    main()
