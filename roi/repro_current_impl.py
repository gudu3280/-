"""用**仓库现有**服务代码复现 ROI 的 4 处缺陷 —— 证据脚本，不做任何修改。

直接 import 生产模块 backend/app/services/tool_detection_service.py，
只把 PLC 模块 stub 掉（避免真的去连 Modbus 192.168.10.200:502）。

运行：
    python roi/repro_current_impl.py
"""
import os
import sys
import types

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
sys.path.insert(0, os.path.join(_ROOT, "backend"))

import numpy as np  # noqa: E402

# ---- 必须在 import 服务之前 stub 掉 PLC，否则会启动 Modbus/发现线程 ----
plc_stub = types.ModuleType("app.services.plc_service_auto")
FEEDS = []


class _FakePLC:
    def update_signal(self, name, active):
        FEEDS.append((name, bool(active)))


plc_stub.plc_service = _FakePLC()
sys.modules["app.services.plc_service_auto"] = plc_stub

from app.services.tool_detection_service import ToolDetectionService  # noqa: E402
from app.models.schemas import ToolDetectionConfig  # noqa: E402


class D:
    """最小检测结果替身（等价于 models.schemas.DetectionResult 的三字段用法）"""
    def __init__(self, name, bbox, conf=0.9):
        self.class_name = name
        self.bbox = [float(v) for v in bbox]
        self.confidence = conf


FRAME = np.zeros((720, 1280, 3), dtype=np.uint8)
MARK = [100, 200, 180, 260]          # 标记时检测框 w=80 h=60
IN_ROI = [D("screwdriver", [100, 200, 180, 260])]
OUT_ROI = [D("screwdriver", [900, 500, 1000, 600])]


def defect_1_display_vs_decision():
    print("\n[缺陷 1] 决策框 != 显示框：存的是裸 bbox，画的是中心正方形")
    svc = ToolDetectionService()
    regions, _ = svc.mark_regions("c1", FRAME, [D("screwdriver", MARK)])
    box = regions["screwdriver"].box
    x1, y1, x2, y2 = box
    half = max(x2 - x1, y2 - y1) / 2
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    drawn = [cx - half, cy - half, cx + half, cy + half]
    print("   存储/判定用 box      =", box)
    print("   实际绘制（_draw_regions）= [%.0f, %.0f, %.0f, %.0f]" % tuple(drawn))
    probe = [110, 192, 170, 198]                     # 中心 (140,195)
    inside_drawn = drawn[0] <= 140 <= drawn[2] and drawn[1] <= 195 <= drawn[3]
    inside_decision = x1 <= 140 <= x2 and y1 <= 195 <= y2
    verdict = svc._check_in_region([D("screwdriver", probe)], svc.get_state("c1"), FRAME, annotate=False)
    print("   探针 bbox %s 中心=(140,195)" % probe)
    print("   画面上看着在框内? %s | 算法判定在框内? %s | _check_in_region -> %s"
          % (inside_drawn, inside_decision, verdict))
    print("   => 显示与判定不一致，现场标定时会“看着在框里却报未归位”")


def defect_2_iou_denominator():
    print("\n[缺陷 2] 名为 IoU、实为 inter/det_area（分母缺并集），阈值 0.3 语义被放大")
    svc = ToolDetectionService()
    svc.mark_regions("c2", FRAME, [D("screwdriver", MARK)])
    roi = svc.get_state("c2").regions["screwdriver"].box
    rx1, ry1, rx2, ry2 = roi
    print("   ROI(存) =", roi)
    print("   %-32s %-9s %-9s %s" % ("detection", "code", "trueIoU", "verdict"))
    for det in ([105, 205, 175, 255], [150, 230, 230, 290],
                [40, 140, 300, 340], [0, 225, 1280, 235]):
        x1, y1, x2, y2 = det
        inter = max(0, min(x2, rx2) - max(x1, rx1)) * max(0, min(y2, ry2) - max(y1, ry1))
        da = (x2 - x1) * (y2 - y1)
        ra = (rx2 - rx1) * (ry2 - ry1)
        code = inter / da if da else 0
        tious = inter / (da + ra - inter) if (da + ra - inter) else 0
        v = bool(svc._check_in_region([D("screwdriver", det)], svc.get_state("c2"), FRAME, annotate=False))
        print("   %-32s %-9.3f %-9.3f %s" % (det, code, tious, "IN" if v else "out"))


def defect_3_oversized_box():
    print("\n[缺陷 3] 中心点短路放行“远大于 ROI 的框”——大物体盖住桌面即被判为工具已归位")
    svc = ToolDetectionService()
    svc.mark_regions("c3", FRAME, [D("screwdriver", MARK)])
    huge = [40, 140, 300, 340]          # 360x200，面积 72000 vs ROI 6400
    roi = svc.get_state("c3").regions["screwdriver"].box
    rx1, ry1, rx2, ry2 = roi
    x1, y1, x2, y2 = huge
    inter = max(0, min(x2, rx2) - max(x1, rx1)) * max(0, min(y2, ry2) - max(y1, ry1))
    da = (x2 - x1) * (y2 - y1)
    code_ratio = inter / da
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    v = svc._check_in_region([D("screwdriver", huge)], svc.get_state("c3"), FRAME, annotate=False)
    print("   ROI =", roi)
    print("   大框 %s（面积比 %.1fx，中心=(%.0f,%.0f) 落在 ROI 内）" % (huge, da / (80 * 80), cx, cy))
    print("   其旧口径比值 inter/det_area = %.3f  ← 本该过不了 0.3 门" % code_ratio)
    print("   但因 center_in_box 短路，in_region = %s" % v)
    print("   => 根因是 `center_in_box or iou > 0.3` 的中心点短路，不是阈值问题")


def defect_4_counter_freeze_and_split_source():
    print("\n[缺陷 4] 记忆计数冻结 + PLC 电平与记忆判定不同源")
    svc = ToolDetectionService()
    svc.update_config(ToolDetectionConfig(short_memory_frames=5, max_memory_frames=100, timeout_seconds=15))
    svc.mark_regions("c4", FRAME, [D("screwdriver", MARK)])
    FEEDS.clear()
    print("   周期 1-2 在 ROI 内，之后一直不在 ROI 内：")
    print("   cycle | memory_in_region | unreturned? | PLC tool_back")
    mem_trace = []
    for i in range(1, 60):
        dets = IN_ROI if i <= 2 else OUT_ROI
        r = svc.process_frame("c4", FRAME, dets, i, annotate=False)
        mem = svc.get_state("c4").memory_in_region.get("screwdriver")
        mem_trace.append(mem)
        if i <= 12:
            print("   %5d | %-16s | %-11s | %s"
                  % (i, mem, "screwdriver" in r.unreturned_tools, FEEDS[-1][1]))
    print("   第 3-59 周期 memory_in_region: min=%s max=%s（冻结，永不回落/重评）"
          % (min(mem_trace[2:]), max(mem_trace[2:])))
    print("   PLC 电平序列前 8 项:", [v for _, v in FEEDS[:8]])
    print("   => 第 1-5 周期：记忆判定=未归位，而 PLC 已置 1，两者自相矛盾")

    print("\n   另：连续多少帧在 ROI 内才被认作已归位？")
    svc2 = ToolDetectionService()
    svc2.update_config(ToolDetectionConfig(short_memory_frames=5))
    svc2.mark_regions("c5", FRAME, [D("screwdriver", MARK)])
    for i in range(1, 12):
        r = svc2.process_frame("c5", FRAME, IN_ROI, i, annotate=False)
        if "screwdriver" not in r.unreturned_tools:
            print("   第 %d 帧转为已归位（= short_memory_frames + 1）" % i)
            break


def config_knobs_unused():
    print("\n[附] 配置项 scale / width_ratio 在现有算法中完全不参与运算")
    a, b = ToolDetectionService(), ToolDetectionService()
    a.update_config(ToolDetectionConfig(scale=1.0, width_ratio=0.0))
    b.update_config(ToolDetectionConfig(scale=4.0, width_ratio=3.0))
    for s in (a, b):
        s.mark_regions("k", FRAME, [D("screwdriver", MARK)])
    det = [D("screwdriver", [600, 400, 700, 500])]
    ra = a.process_frame("k", FRAME, det, 1, annotate=False)
    rb = b.process_frame("k", FRAME, det, 1, annotate=False)
    print("   scale=1/width_ratio=0 -> in_region", ra.in_region)
    print("   scale=4/width_ratio=3 -> in_region", rb.in_region)
    print("   ROI box 两者均为", a.get_state("k").regions["screwdriver"].box)
    print("   => 前端“区域缩放”滑块实际不影响判定，只影响观感")


def main():
    print("=" * 78)
    print("用仓库现有实现复现 ROI 缺陷（只读，PLC 已 stub，未发起任何网络连接）")
    print("=" * 78)
    defect_1_display_vs_decision()
    defect_2_iou_denominator()
    defect_3_oversized_box()
    defect_4_counter_freeze_and_split_source()
    config_knobs_unused()
    print("\n结论：4 处缺陷均可复现；修正实现见 roi/roi_algorithm.py，断言自测见 roi/selftest.py")


if __name__ == "__main__":
    main()
