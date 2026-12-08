"""探针：yolov13n_best.onnx 在实拍图上对工具类的原始置信度，判定"用回v13"能否解决漏检。
自动从 ONNX 输出形状推类别数 NC；若 NC==11 则套用现行类别名。
用法: python artifacts/tmp/_probe_v13.py
"""
import os
os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')
import numpy as np
import cv2
import onnxruntime as ort

NAMES = {0: 'flame', 1: 'flipflop', 2: 'multimeter', 3: 'longnosepliers', 4: 'screwdriver',
         5: 'fall', 6: 'smoking', 7: 'wirestripper', 8: 'smoke', 9: 'head', 10: 'helmet'}
ZH = {'flame': '火焰', 'flipflop': '拖鞋', 'multimeter': '万用表', 'longnosepliers': '尖嘴钳',
      'screwdriver': '螺丝刀', 'fall': '跌倒', 'smoking': '吸烟', 'wirestripper': '剥线钳',
      'smoke': '烟雾', 'head': '人头', 'helmet': '安全帽'}
P = os.path.join('模型', 'yolov13n_best.onnx')
IMGS = ['image.png', 'aa8a8e054f4c5c4b396e1a35d09021f0.jpg',
        '95c2a1750db4371b541f58891e7126c2.jpg']


def letterbox(img, size, to_rgb=True):
    if to_rgb:
        img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    h, w = img.shape[:2]
    sc = min(size / w, size / h)
    nw, nh = int(w * sc), int(h * sc)
    r = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_LINEAR)
    pad = np.full((size, size, 3), 114, np.uint8)
    px, py = (size - nw) // 2, (size - nh) // 2
    pad[py:py + nh, px:px + nw] = r
    return np.transpose(pad.astype(np.float32) / 255.0, (2, 0, 1))[None], sc, px, py


def main():
    s = ort.InferenceSession(P, providers=['CPUExecutionProvider'])
    inp = s.get_inputs()[0]
    osh = s.get_outputs()[0].shape
    print(f"v13 onnx input={inp.name} {inp.shape}  output={s.get_outputs()[0].name} {osh}")
    # 从静态输出形状推 NC: [1, 4+NC, N] 或 [1, N, 4+NC]
    dims = [d for d in osh if isinstance(d, int)]
    if len(dims) >= 2:
        a, b = dims[-2], dims[-1]
        NC = (a - 4) if (a < b and a >= 5) else (b - 4)
    else:
        NC = 11
    print(f"推断 NC={NC}  (==11 则套用现行类别名: {NC == 11})")

    def nm(i):
        return ZH[NAMES[i]] if (NC == 11 and i in NAMES) else f"cls{i}"

    for path in IMGS:
        img = cv2.imread(path)
        if img is None:
            print(f"\n{path}: 读取失败")
            continue
        t, sc, px, py = letterbox(img, 640, True)
        out = np.asarray(s.run(None, {inp.name: t})[0])
        while out.ndim > 2:
            out = out[0]
        if out.shape[0] in range(5, 5 + NC + 2) and out.shape[0] < out.shape[1]:
            out = out.T
        cmax = out[:, -NC:].max(axis=0)
        order = np.argsort(cmax)[::-1][:8]
        tops = [(nm(int(c)), round(float(cmax[c]), 3)) for c in order]
        print(f"\n{path} ({img.shape[1]}x{img.shape[0]}) RGB@640 raw_top={tops}")
        if NC == 11:
            tool = {ZH[NAMES[c]]: round(float(cmax[c]), 3) for c in (2, 3, 4, 7)}
            print(f"    工具类原始分={tool}")
    print("\n=== V13_PROBE_DONE ===")


if __name__ == '__main__':
    main()
