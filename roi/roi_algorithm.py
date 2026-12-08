"""ROI（工具归位区域）算法 — 独立可运行参考实现。

目录布局：
    roi/roi_algorithm.py       核心算法（几何 + 时序 + 超时 + PLC 电平），自带 __main__ 演示
    roi/selftest.py            断言式自测（退出码 0/1，可直接接 CI）
    roi/repro_current_impl.py  用**仓库现有**服务代码复现 4 处缺陷（证据脚本）
    roi/README.md              算法说明、与现有实现的差异、接入步骤

本模块未被任何生产代码 import —— 它是替换/对照用的参考实现。
生产侧现有逻辑散落在：
    backend/app/services/tool_detection_service.py   (_draw_regions/_check_in_region/_update_memory/_get_unreturned/_update_timeout/_send_in_region_alarm)
    backend/app/routers/tool_detection.py            (_render_tool_frame 的绘制分支)

与现有实现的三处语义差异（证据见 roi/repro_current_impl.py 的实测输出）：
  1. ROI 定义：现有实现直接把"标记时那一次检测的 bbox"当 ROI 用（box=det.bbox），
     而绘制时却画成以 bbox 中心为心、边长 = max(w,h) 的正方形 —— 决策框与显示框不一致，
     画面上看着在框内、算法判为框外。本实现 ROI 一律取正方形（与显示一致）。
  2. 重叠度量：现有实现写的是 IoU，实际算的是 inter / det_area（检测框被 ROI 覆盖的比例），
     分母少了并集，数值系统性偏大：同一对框真 IoU=0.120 而旧口径给 0.250，
     于是"阈值 0.3"实际等价于真 IoU 约 0.15，判定比字面宽松一倍多。
     本实现用真 IoU(inter/union)。
  3. 时序：现有实现的记忆计数器是"负数递减到 0 即视为归位"的滑动窗，一旦某标签计数被重置为
     -short_memory_frames 且此后不再进入 ROI，该计数会**冻结**在负值（实测 55 个周期 min=max=-5），
     不会随时间回落，也不再重新评估；且 PLC 电平 `tool_back` 直接由**当帧原始检测**驱动，
     与记忆判定（需连续 6 帧才认归位）不同源，两者会互相打架。本实现用显式迟滞
     （enter/exit 连续计数）+ 单一状态源同时驱动告警与 PLC 电平。

关于"超大框盖住 ROI 被误判为已归位"（实测 in_region=True）：根因是现有实现的
`center_in_box or iou > 0.3` 里的**中心点短路**——检测框中心恰好落在 ROI 内就直接判 IN，
与重叠比例无关（该框按旧口径算 inter/det_area=0.092，本来是过不了 0.3 的）。
本实现去掉中心点短路，只保留真 IoU 阈值。

补充说明（实测）：在 iou_thr=0.3 下，面积比门其实是**冗余**的——面积比 r 的框理论最大
IoU ≤ 1/r，故 r > 1/0.3 = 3.33 时必然过不了 IoU 门。面积比门 `max_area_ratio` 的价值在于
把 iou_thr 调低（追召回）时仍能挡住大物体，属于纵深防御而非主判据；主判据始终是真 IoU。
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

BBox = Sequence[float]  # [x1, y1, x2, y2]，原图像素坐标


# ---------------------------------------------------------------- 几何
def roi_from_bbox(bbox: BBox, scale: float = 1.0, min_side: float = 0.0) -> List[float]:
    """由"标记时检测到的工具框"生成归位区域 ROI。

    ROI = 以 bbox 中心为心、边长 = max(w, h) * scale 的正方形（与前端绘制形状一致）。
    scale 即前端"区域缩放"配置项（ToolDetectionConfig.scale），用于给归位位置留容差。
    """
    x1, y1, x2, y2 = (float(v) for v in bbox)
    cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
    side = max(x2 - x1, y2 - y1) * max(0.0, float(scale))
    side = max(side, float(min_side))
    half = side / 2.0
    return [cx - half, cy - half, cx + half, cy + half]


def _intersection_area(a: BBox, b: BBox) -> float:
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    return max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)


def _area(b: BBox) -> float:
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def true_iou(a: BBox, b: BBox) -> float:
    """真 IoU = inter / union（现有实现的 _check_in_region 少了并集，见模块 docstring）。"""
    inter = _intersection_area(a, b)
    if inter <= 0:
        return 0.0
    union = _area(a) + _area(b) - inter
    return inter / union if union > 0 else 0.0


def containment(det: BBox, roi: BBox) -> float:
    """检测框被 ROI 覆盖的比例 —— 即现有实现误称作 "IoU" 的那个量，保留用于诊断/兼容。"""
    da = _area(det)
    return _intersection_area(det, roi) / da if da > 0 else 0.0


def in_roi(det: BBox, roi: BBox, iou_thr: float = 0.3, max_area_ratio: float = 4.0
           ) -> Tuple[bool, float, float]:
    """判定单个检测框是否算"在归位区域内"。

    返回 (是否在区域内, 真IoU, 覆盖率)。

    判定：
      1. 面积比门（纵深防御）：det_area / roi_area > max_area_ratio 直接判否。
         注意在 iou_thr=0.3 下这一条其实冗余 —— 面积比 r 的框最大可能 IoU ≤ 1/r，
         r > 3.33 必然过不了 IoU 门。它的作用是把 iou_thr 调低追召回时仍能挡住
         "镜头前一个大物体/整片桌面把 ROI 盖住"被算作工具归位。
      2. 真 IoU >= iou_thr —— 主判据。

    与旧实现的关键区别：**没有中心点短路**。旧实现 `center_in_box or iou > 0.3`
    会让中心恰在 ROI 内的超大框直接判 IN（实测 360x200 的框 in_region=True，
    其旧口径比值只有 0.092，本该过不了门）。中心点短路已移除。
    """
    ra = _area(roi)
    da = _area(det)
    if ra > 0 and da / ra > max_area_ratio:
        return False, true_iou(det, roi), containment(det, roi)
    iou = true_iou(det, roi)
    return iou >= iou_thr, iou, containment(det, roi)


# ---------------------------------------------------------------- 时序
@dataclass
class LabelState:
    """单个工具类别的时序状态。"""
    hit: int = 0                 # 连续在 ROI 内的周期数
    miss: int = 0                # 连续不在 ROI 内的周期数
    verdict: bool = False        # 当前认定：True=已归位, False=未归位
    unreturned_since: Optional[float] = None   # 进入"未归位"的时刻（None=已归位）
    timeout_fired: bool = False  # 本轮是否刚跨过超时门


class RoiTracker:
    """ROI 归位跟踪器：几何判定 + 迟滞 + 超时 + PLC 电平，**单一状态源**。

    enter_cycles: 连续多少周期在 ROI 内才认定"已归位"（抗单帧漏检/抖动）
    exit_cycles:  连续多少周期不在 ROI 内才认定"未归位"（抗瞬时遮挡）
    timeout_s:    未归位持续超过该秒数 → timeout_fired（驱动报警，与 PLC 电平解耦）
    iou_thr / max_area_ratio: 见 in_roi()
    """

    def __init__(self, enter_cycles: int = 5, exit_cycles: int = 3,
                 timeout_s: float = 15.0, iou_thr: float = 0.3,
                 max_area_ratio: float = 4.0) -> None:
        self.enter_cycles = max(1, int(enter_cycles))
        self.exit_cycles = max(1, int(exit_cycles))
        self.timeout_s = float(timeout_s)
        self.iou_thr = float(iou_thr)
        self.max_area_ratio = float(max_area_ratio)
        self.rois: Dict[str, List[float]] = {}
        self.states: Dict[str, LabelState] = {}
        self._now = time.monotonic

    # ---- ROI 管理 ----
    def mark(self, label: str, bbox: BBox, scale: float = 1.0) -> List[float]:
        """把一次检测登记为该类别的归位 ROI（增量：只覆盖本次检测到的类别）。"""
        roi = roi_from_bbox(bbox, scale=scale)
        self.rois[label] = roi
        self.states.setdefault(label, LabelState())
        return roi

    def load_rois(self, data: Dict[str, dict]) -> None:
        """从磁盘配置加载（兼容现有 data/tool_regions/{camera}_regions.json 的 {label: {box: [...]}})"""
        for label, d in data.items():
            box = d["box"] if isinstance(d, dict) else d
            self.rois[label] = list(map(float, box))
            self.states.setdefault(label, LabelState())

    def dump_rois(self) -> Dict[str, dict]:
        return {lbl: {"box": list(map(float, box))} for lbl, box in self.rois.items()}

    # ---- 每周期更新 ----
    def update(self, detections: Iterable[Tuple[str, BBox]]) -> dict:
        """喂入一帧的 (label, bbox) 检测结果，返回本周期状态快照。

        同一类别出现多个检测框时取"最贴近 ROI 的那个"（最大 IoU），避免重复计数。
        """
        now = self._now()
        best: Dict[str, Tuple[float, bool]] = {}
        for label, bbox in detections:
            if label not in self.rois:
                continue                      # 未标记 ROI 的类别不参与归位判定
            ok, iou, _ = in_roi(bbox, self.rois[label], self.iou_thr, self.max_area_ratio)
            prev = best.get(label)
            if prev is None or iou > prev[0]:
                best[label] = (iou, ok)

        in_region: List[str] = []
        unreturned: List[str] = []
        timeout_tools: List[str] = []

        for label in self.rois:
            st = self.states.setdefault(label, LabelState())
            is_in = best.get(label, (0.0, False))[1]
            if is_in:
                st.hit, st.miss = st.hit + 1, 0
            else:
                st.hit, st.miss = 0, st.miss + 1

            # 迟滞：达到 enter/exit 门才翻转，否则保持上一判定
            if st.hit >= self.enter_cycles:
                st.verdict = True
            elif st.miss >= self.exit_cycles:
                st.verdict = False

            st.timeout_fired = False
            if st.verdict:
                st.unreturned_since = None
                in_region.append(label)
            else:
                unreturned.append(label)
                if st.unreturned_since is None:
                    st.unreturned_since = now
                elif now - st.unreturned_since >= self.timeout_s:
                    st.timeout_fired = True
                    timeout_tools.append(label)

        return {
            "in_region": in_region,
            "unreturned": unreturned,
            "timeout": timeout_tools,
            # PLC 电平与告警同源：有任何工具在区域内 → D682 = 1
            "tool_back_level": bool(in_region),
        }

    def clear(self, with_rois: bool = False) -> None:
        self.states = {lbl: LabelState() for lbl in self.rois}
        if with_rois:
            self.rois = {}


# ---------------------------------------------------------------- 演示
if __name__ == "__main__":
    mark_bbox = [100, 200, 180, 260]        # 标记时检测到的螺丝刀框 (w=80 h=60)
    roi = roi_from_bbox(mark_bbox, scale=1.2)
    print("ROI from bbox %s scale=1.2 -> %s  side=%.0f" %
          (mark_bbox, [round(v, 1) for v in roi], roi[2] - roi[0]))

    print("\n[几何] %-30s %-8s %-8s %s" % ("detection bbox", "trueIoU", "cover", "verdict"))
    for d in ([105, 205, 175, 255],      # 工具本体，基本落在 ROI 内
              [150, 230, 230, 290],      # 工具挪开一半
              [40, 140, 300, 340],       # 大框盖住整个 ROI —— 旧实现会误判为已归位
              [0, 225, 1280, 235],       # 横贯画面的长条
              [900, 500, 1000, 600]):    # 完全无关
        ok, iou, cov = in_roi(d, roi)
        print("       %-30s %-8.3f %-8.3f %s" % (d, iou, cov, "IN" if ok else "out"))

    print("\n[时序] enter=5 / exit=3 / timeout=15s；第 1-6 周期在 ROI 内，其后移出 ROI")
    tr = RoiTracker(enter_cycles=5, exit_cycles=3, timeout_s=15.0)
    tr.mark("screwdriver", mark_bbox, scale=1.2)
    inside = [("screwdriver", [105, 205, 175, 255])]
    outside = [("screwdriver", [900, 500, 1000, 600])]
    print("       cycle | hit | miss | verdict    | unreturned | PLC tool_back")
    for i in range(1, 13):
        r = tr.update(inside if i <= 6 else outside)
        st = tr.states["screwdriver"]
        print("       %5d | %3d | %4d | %-10s | %-10s | %s" %
              (i, st.hit, st.miss, "returned" if st.verdict else "UNRETURNED",
               "screwdriver" in r["unreturned"], r["tool_back_level"]))

    print("\n[超时] 未归位持续 2s（timeout_s=2）→ 触发 timeout 标记")
    tr2 = RoiTracker(enter_cycles=1, exit_cycles=1, timeout_s=2.0)
    tr2.mark("screwdriver", mark_bbox)
    t0 = time.monotonic()
    for i in range(1, 60):
        r = tr2.update(outside)
        if r["timeout"]:
            print("       第 %d 周期触发，实测耗时 %.2fs" % (i, time.monotonic() - t0))
            break
        time.sleep(0.1)
