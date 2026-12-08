"""把 ultralytics .pt 权重导出为 ONNX，并做输出规格校验 + 本地 ORT 冒烟测试。

用法: python tools/_export_pt_to_onnx.py <weights.pt> [opset ...]
示例: python tools/_export_pt_to_onnx.py 模型/yolov26_jie_gou_tu/weights/yolov26best.pt 13

流程:
  1) 打印权重内嵌 names(类别索引映射) —— 换模型时必须与 labels.yaml 严格对齐，
     否则 CLASS_THRESHOLDS/danger_classes 等按 id 或按名匹配的逻辑会全部错位
  2) ultralytics 导出 ONNX(imgsz=640, 静态 batch, FP32, simplify)
  3) 本地 onnxruntime 加载，打印 input/output 名称与 shape
  4) 随机张量跑一次推理，判定输出布局:
     - (N,6)          => YOLO26 end-to-end(NMS-free)，detector.py 走 _postprocess_end2end
     - (4+nc, boxes)  => 原始 one-to-many，detector.py 走转置+NMS 分支
  5) opset 不兼容时按给定顺序逐个回退重试

注意: 导出与校验全程仅用 CPUExecutionProvider，不触发任何 GPU/TensorRT 构建。
"""
import os
import sys

import numpy as np


def export(pt, opset):
    """导出 ONNX 并返回 (onnx路径, names字典)。输入尺寸由 ENV EXPORT_IMGSZ 指定(默认640)。"""
    from ultralytics import YOLO

    imgsz = int(os.environ.get("EXPORT_IMGSZ", "640"))
    m = YOLO(pt)
    names = m.names
    print(f"=== 权重内嵌 names (nc={len(names)}) ===")
    for k in sorted(names):
        print(f"  {k}: {names[k]}")

    out = m.export(format="onnx", imgsz=imgsz, opset=opset,
                   simplify=True, dynamic=False, half=False)
    return out, names


def classify_layout(a, nc):
    """判定 2D 规整后的输出属于哪种布局，返回说明文字。"""
    if a.ndim != 2:
        return "[WARN] 非 2D 输出，需人工检查 detector.py 兼容性"
    if a.shape[1] == 6 and 6 not in (4 + nc, 5 + nc):
        return ("YOLO26 end-to-end (N,6)=[x1,y1,x2,y2,conf,cls]，xyxy 已免 NMS "
                "-> detector.py 走 _postprocess_end2end")
    if a.shape[0] in (4 + nc, 5 + nc):
        return (f"原始 one-to-many ({a.shape[0]}=4/5+nc, boxes) "
                "-> detector.py 走转置+NMS 分支")
    if a.shape[1] in (4 + nc, 5 + nc):
        return (f"原始 one-to-many (boxes, {a.shape[1]}=4/5+nc) "
                "-> detector.py 走 NMS 分支")
    return "[WARN] 输出布局未识别，需人工检查 detector.py 兼容性"


def verify(onnx_path, nc):
    """本地 ORT 加载 + 单帧冒烟推理，打印输入输出规格与布局判定。"""
    import onnxruntime as ort

    print(f"\n=== 本地 ORT 校验: {onnx_path} ===")
    print(f"  ort version : {ort.__version__}")
    s = ort.InferenceSession(onnx_path, providers=["CPUExecutionProvider"])
    ins, outs = s.get_inputs(), s.get_outputs()
    for i in ins:
        print(f"  INPUT  {i.name} shape={i.shape} type={i.type}")
    for o in outs:
        print(f"  OUTPUT {o.name} shape={o.shape} type={o.type}")

    # 动态维度按 1 兜底，构造随机输入
    shape = [d if isinstance(d, int) and d > 0 else 1 for d in ins[0].shape]
    x = np.random.rand(*shape).astype(np.float32)
    arr = np.asarray(s.run(None, {ins[0].name: x})[0])
    print(f"  推理输出 shape={arr.shape} dtype={arr.dtype}")

    a = arr
    while a.ndim > 2:
        a = a[0]
    print(f"  2D 规整后 shape={a.shape}")
    print(f"  => 判定: {classify_layout(a, nc)}")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    pt = sys.argv[1]
    opsets = [int(x) for x in sys.argv[2:]] or [13, 12, 17]

    last_err = None
    for op in opsets:
        print(f"\n########## 尝试 opset={op} ##########")
        try:
            out, names = export(pt, op)
            verify(out, len(names))
            print(f"\n=== EXPORT_OK opset={op} -> {out} ===")
            return
        except Exception as e:
            last_err = e
            print(f"  [FAIL] opset={op}: {type(e).__name__}: {e}")

    print(f"\n=== EXPORT_FAILED 全部 opset 均失败: {last_err} ===")
    sys.exit(2)


if __name__ == "__main__":
    main()
