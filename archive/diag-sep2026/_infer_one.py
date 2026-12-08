"""单图推理：用 模型/yolo26n_11cls2/weights/yolo26n_best.onnx 推理 模型/infer_frame_20260907.png。
后处理逻辑与 backend/app/services/detector.py 保持一致(letterbox + 逐类阈值 + 逐类NMS + 最小面积)。
用法: python artifacts/tmp/_infer_one.py
"""
import os
os.environ['KMP_DUPLICATE_LIB_OK'] = 'TRUE'
import cv2
import numpy as np
import onnxruntime as ort

import sys

IMG = sys.argv[1] if len(sys.argv) > 1 else r'image.png'
ONNX = r'模型/yolo26n_11cls2/weights/yolo26n_best.onnx'
OUT = sys.argv[2] if len(sys.argv) > 2 else r'image_annotated.jpg'

NAMES = {0: 'flame', 1: 'flipflop', 2: 'multimeter', 3: 'longnosepliers', 4: 'screwdriver',
         5: 'fall', 6: 'smoking', 7: 'wirestripper', 8: 'smoke', 9: 'head', 10: 'helmet'}
NAMES_ZH = {'flame': '火焰', 'flipflop': '拖鞋', 'multimeter': '万用表', 'longnosepliers': '尖嘴钳',
            'screwdriver': '螺丝刀', 'fall': '跌倒', 'smoking': '吸烟', 'wirestripper': '剥线钳',
            'smoke': '烟雾', 'head': '头部', 'helmet': '安全帽'}
# 与 backend/app/config.py 当前生产阈值一致
PROD_THR = {0: 0.50, 1: 0.50, 2: 0.50, 3: 0.60, 4: 0.55, 5: 0.50, 6: 0.50, 7: 0.65,
            8: 0.50, 9: 0.50, 10: 0.50}
MIN_BBOX_AREA = 800
SIZE = 640
# 输入契约 = ultralytics 标准: RGB + float [0,1] (与 detector.py preprocess 一致)。
# 教训: 忘做 BGR->RGB 或错除/不除 255 都会产生全灭或 conf=1.0 退化框的假象。
INPUT_DIV = 255.0


def letterbox(img, size):
    h, w = img.shape[:2]
    s = min(size / w, size / h)
    nw, nh = int(w * s), int(h * s)
    r = cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2RGB), (nw, nh), interpolation=cv2.INTER_LINEAR)
    pad = np.full((size, size, 3), 114, np.uint8)
    px, py = (size - nw) // 2, (size - nh) // 2
    pad[py:py + nh, px:px + nw] = r
    return pad.astype(np.float32) / INPUT_DIV, s, px, py


def nms_per_class(boxes, cids, cfs, iou=0.45):
    keep = []
    for c in np.unique(cids):
        idx = np.where(cids == c)[0]
        bb = boxes[idx].astype(np.float32)
        sc = cfs[idx].astype(np.float32)
        order = sc.argsort()[::-1]
        while order.size:
            i = order[0]
            keep.append(idx[i])
            if order.size == 1:
                break
            rest = order[1:]
            xx1 = np.maximum(bb[i, 0], bb[rest, 0]); yy1 = np.maximum(bb[i, 1], bb[rest, 1])
            xx2 = np.minimum(bb[i, 2], bb[rest, 2]); yy2 = np.minimum(bb[i, 3], bb[rest, 3])
            inter = np.maximum(0, xx2 - xx1) * np.maximum(0, yy2 - yy1)
            a1 = (bb[i, 2] - bb[i, 0]) * (bb[i, 3] - bb[i, 1])
            a2 = (bb[rest, 2] - bb[rest, 0]) * (bb[rest, 3] - bb[rest, 1])
            order = rest[inter / (a1 + a2 - inter + 1e-9) < iou]
    return np.array(sorted(keep), dtype=int)


def post(raw, s, px, py, W, H, conf):
    p = np.asarray(raw)[0].T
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
    k = nms_per_class(boxes, cid, cf)
    return boxes[k], cid[k], cf[k]


def draw(img, boxes, cids, cfs):
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype('C:/Windows/Fonts/msyh.ttc', 22)
    out = img.copy()
    for (x1, y1, x2, y2), c, f in zip(boxes, cids, cfs):
        name = NAMES[int(c)]
        color = (0, 0, 255) if name in ('fall', 'flame', 'smoke', 'smoking') else (0, 165, 255)
        cv2.rectangle(out, (int(x1), int(y1)), (int(x2), int(y2)), color, 2)
        label = f"{NAMES_ZH[name]} {f:.2f}"
        pil = Image.fromarray(cv2.cvtColor(out, cv2.COLOR_BGR2RGB))
        d = ImageDraw.Draw(pil)
        tw, th = d.textbbox((0, 0), label, font=font)[2:]
        d.rectangle([x1, y1 - th - 6, x1 + tw + 8, y1], fill=color)
        d.text((x1 + 4, y1 - th - 4), label, font=font, fill=(255, 255, 255))
        out = cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)
    return out


def imread_u(path):
    """Windows 下 cv2.imread 不支持中文路径，用 fromfile+imdecode 兜底"""
    return cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)


def imwrite_u(path, img):
    ok, buf = cv2.imencode('.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, 92])
    buf.tofile(path)
    return ok


def main():
    img = imread_u(IMG)
    H, W = img.shape[:2]
    ses = ort.InferenceSession(ONNX, providers=['CPUExecutionProvider'])
    t, s, px, py = letterbox(img, SIZE)
    x = t.transpose(2, 0, 1)[None]
    raw = ses.run(None, {ses.get_inputs()[0].name: x})[0]
    print(f"image={W}x{H}  onnx_out={np.asarray(raw).shape}")

    for conf in (0.001, 0.25, 0.50):
        b, c, f = post(raw, s, px, py, W, H, conf)
        area = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1]) if len(b) else np.zeros(0)
        print(f"\n--- conf={conf}  raw_det={len(b)}  killed_by_MIN_AREA={int((area < MIN_BBOX_AREA).sum())} ---")
        for i in np.argsort(-f):
            if area[i] < MIN_BBOX_AREA:
                tag = '  [被MIN_BBOX_AREA=800过滤]'
            elif f[i] >= PROD_THR[int(c[i])]:
                tag = '  [通过生产阈值]'
            else:
                tag = f'  [低于生产阈值{PROD_THR[int(c[i])]:.2f}]'
            print(f"  {NAMES[int(c[i])]:14s} conf={f[i]:.3f} box=({b[i,0]:.0f},{b[i,1]:.0f},{b[i,2]:.0f},{b[i,3]:.0f}) area={area[i]:.0f}{tag}")

    # 出图: conf=0.001 全候选标注(本帧分数普遍极低, 用最低阈值展示模型"看到了什么")
    b, c, f = post(raw, s, px, py, W, H, 0.001)
    keep = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1]) >= MIN_BBOX_AREA
    imwrite_u(OUT, draw(img, b[keep], c[keep], f[keep]))
    print(f"\nannotated -> {OUT} (conf>=0.001, {int(keep.sum())} boxes)")


if __name__ == '__main__':
    main()
