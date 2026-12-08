# -*- coding: utf-8 -*-
"""安全帽漏检诊断: 对指定图片跑生产同源权重(yolo26n_best.pt), 极低 conf 看各类得分分布.

用法: python tools/_diag_helmet_images.py [img1 img2 ...] [--save]
不传参数则用内置默认两张 tree_hard_hat_workers 图.
--save 时额外把 imgsz=640 的标注图写到 artifacts/tmp/<名>_ann640.jpg.
输出: 每张图在 imgsz 640/1280 下, 每个类的框数与最高置信度, 以及 conf>=0.25 的明细.
"""
import os
import sys
from collections import defaultdict

os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PT = os.path.join(REPO, "模型", "yolo26n_11cls2", "weights", "yolo26n_best.pt")

DEFAULT_IMGS = [
    os.path.join(REPO, "tree_hard_hat_workers1774_png.rf.ab2815610ac19a8e62b2644e0213ecc3.jpg"),
    os.path.join(REPO, "tree_hard_hat_workers239_png.rf.42e9bd5a6bbe29e03f451835679b97ad.jpg"),
]

from ultralytics import YOLO  # noqa: E402


def main():
    save = "--save" in sys.argv[1:]
    imgs = [a for a in sys.argv[1:] if not a.startswith("--")] or DEFAULT_IMGS
    m = YOLO(PT)
    names = m.names
    print("model names:", names)
    for img in imgs:
        print("=" * 78)
        print(os.path.basename(img))
        if not os.path.isfile(img):
            print("  [SKIP] 文件不存在")
            continue
        for imgsz in (640, 1280):
            r = m.predict(img, conf=0.001, iou=0.7, imgsz=imgsz, verbose=False)[0]
            if save and imgsz == 640:
                import cv2
                rp = m.predict(img, conf=0.25, iou=0.7, imgsz=640, verbose=False)[0]
                outdir = os.path.join(REPO, "artifacts", "tmp")
                os.makedirs(outdir, exist_ok=True)
                out = os.path.join(outdir, os.path.splitext(os.path.basename(img))[0] + "_ann640.jpg")
                cv2.imwrite(out, rp.plot(conf=True, labels=True, line_width=2))
                print("  [saved]", out)
            boxes = r.boxes
            print("  -- imgsz=%d  raw boxes=%d" % (imgsz, len(boxes)))
            if len(boxes) == 0:
                continue
            best, cnt = defaultdict(float), defaultdict(int)
            for b in boxes:
                c = int(b.cls[0])
                cf = float(b.conf[0])
                cnt[c] += 1
                if cf > best[c]:
                    best[c] = cf
            for c in sorted(best, key=lambda k: -best[k]):
                print("     cls=%-2d %-14s n=%-3d maxconf=%.3f" % (c, names[c], cnt[c], best[c]))
            hi = [(float(b.conf[0]), int(b.cls[0]), [round(float(v)) for v in b.xyxy[0]])
                  for b in boxes if float(b.conf[0]) >= 0.25]
            hi.sort(reverse=True)
            if hi:
                print("     conf>=0.25 明细:")
                for cf, c, xyxy in hi[:12]:
                    print("       %.3f %-14s %s" % (cf, names[c], xyxy))
            else:
                print("     conf>=0.25: 无")


if __name__ == "__main__":
    main()
