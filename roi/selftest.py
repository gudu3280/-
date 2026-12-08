"""ROI 算法断言式自测 —— 退出码 0=全部通过, 1=有失败。

运行：
    python roi/selftest.py            # 本目录
    python -m roi.selftest            # 仓库根目录（roi/ 含 __init__.py）
"""
import sys
import time
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from roi_algorithm import (  # noqa: E402
    roi_from_bbox, true_iou, containment, in_roi, RoiTracker, LabelState,
)

PASS, FAIL = [], []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print("  %s %s%s" % ("PASS" if cond else "FAIL", name, ("  <- " + detail) if detail else ""))


def approx(a, b, tol=1e-6):
    return abs(a - b) <= tol


MARK = [100, 200, 180, 260]          # 标记时检测框: w=80 h=60
ROI = roi_from_bbox(MARK, scale=1.0)  # 边长 80 的正方形, 中心 (140,230)


def test_geometry():
    print("\n[1] ROI 生成：正方形、与显示框一致、scale 生效")
    check("边长为 max(w,h) = 80", approx(ROI[2] - ROI[0], 80.0), str(ROI))
    check("严格正方形（宽=高）", approx((ROI[2] - ROI[0]), (ROI[3] - ROI[1])))
    check("中心 = 标记框中心 (140,230)",
          approx((ROI[0] + ROI[2]) / 2, 140.0) and approx((ROI[1] + ROI[3]) / 2, 230.0))
    check("旧实现存的是裸 bbox，本实现不是",
          not (approx(ROI[0], 100) and approx(ROI[1], 200)), "roi=%s" % ROI)
    r12 = roi_from_bbox(MARK, scale=1.2)
    check("scale=1.2 → 边长 96", approx(r12[2] - r12[0], 96.0), str(r12))
    check("scale=1.2 仍以同一点为中心",
          approx((r12[0] + r12[2]) / 2, 140.0) and approx((r12[1] + r12[3]) / 2, 230.0))
    check("min_side 下限生效", approx(roi_from_bbox(MARK, scale=0.1, min_side=50)[2]
                                      - roi_from_bbox(MARK, scale=0.1, min_side=50)[0], 50.0))
    check("退化框（零面积）不抛异常", roi_from_bbox([10, 10, 10, 10]) is not None)


def test_metrics():
    print("\n[2] 度量：真 IoU 与旧实现（inter/det_area）数值不同")
    # ROI(scale=1.0) = [100,190,180,270] 面积 6400；det 面积 4800；交 30*40=1200
    #   真 IoU   = 1200 / (4800 + 6400 - 1200) = 0.120
    #   旧口径   = 1200 / 4800                = 0.250（分母只有检测框面积）
    det = [150, 230, 230, 290]
    check("真 IoU = 0.120 (inter/union)", approx(round(true_iou(det, ROI), 3), 0.120),
          "%.4f" % true_iou(det, ROI))
    check("旧口径 inter/det_area = 0.250", approx(round(containment(det, ROI), 3), 0.250),
          "%.4f" % containment(det, ROI))
    check("两者确实不等（旧代码命名有误）", not approx(true_iou(det, ROI), containment(det, ROI)))
    check("IoU 对称", approx(true_iou(det, ROI), true_iou(ROI, det)))
    check("完全重合 IoU = 1", approx(true_iou(ROI, ROI), 1.0))
    check("无交集 IoU = 0", approx(true_iou([0, 0, 10, 10], ROI), 0.0))


def test_area_gate():
    print("\n[3] 超大框不再算作已归位（旧实现靠中心点短路放行）")
    huge = [40, 140, 300, 340]       # 360x200，面积 8.1x ROI；中心 (170,240) 落在 ROI 内
    ok, iou, cov = in_roi(huge, ROI)
    check("超大框判为 out", ok is False, "iou=%.3f cover=%.3f" % (iou, cov))
    check("其中心确实在 ROI 内（旧实现的 center_in_box 会短路成 IN）",
          ROI[0] <= (huge[0] + huge[2]) / 2 <= ROI[2] and ROI[1] <= (huge[1] + huge[3]) / 2 <= ROI[3],
          "中心=(170,240)  ROI=%s" % ROI)
    check("本实现无中心点短路：该框真 IoU 只有 %.3f，过不了 0.3 门" % iou, iou < 0.3)

    band = [0, 225, 1280, 235]       # 横贯画面的长条
    check("细长条判为 out", in_roi(band, ROI)[0] is False)
    check("工具本体判为 IN", in_roi([105, 205, 175, 255], ROI)[0] is True)
    check("挪开一半判为 out", in_roi([150, 230, 230, 290], ROI)[0] is False)
    check("远处目标判为 out", in_roi([900, 500, 1000, 600], ROI)[0] is False)

    # 面积比门在 iou_thr=0.3 下是冗余的（r>1/0.3 时最大 IoU ≤ 1/r 必然过不了），
    # 它的价值在低阈值追召回时体现：用 ratio≈5、IoU≈0.20 的框演示。
    mid = [50, 140, 230, 320]
    check("该框面积比 > 4（面积门应拦）", ((mid[2] - mid[0]) * (mid[3] - mid[1])) / (80.0 * 80.0) > 4.0)
    check("低阈值 0.15 且关掉面积门 → 放行", in_roi(mid, ROI, iou_thr=0.15, max_area_ratio=1e9)[0] is True)
    check("低阈值 0.15 但面积门=4 → 拦住（纵深防御生效）",
          in_roi(mid, ROI, iou_thr=0.15, max_area_ratio=4.0)[0] is False)
    check("iou_thr=0.3 时面积门对超大框冗余（去掉门仍判 out）",
          in_roi(huge, ROI, iou_thr=0.3, max_area_ratio=1e9)[0] is False)


def test_hysteresis():
    print("\n[4] 迟滞：enter/exit 连续计数，抗单帧抖动")
    tr = RoiTracker(enter_cycles=5, exit_cycles=3, timeout_s=999)
    tr.mark("screwdriver", MARK, scale=1.0)
    IN = [("screwdriver", [105, 205, 175, 255])]
    OUT = [("screwdriver", [900, 500, 1000, 600])]

    r = tr.update(IN)
    check("第 1 帧在 ROI 内不立即翻转为已归位（需 5 帧）",
          tr.states["screwdriver"].verdict is False and r["unreturned"] == ["screwdriver"])
    for _ in range(4):
        r = tr.update(IN)
    check("第 5 帧达到 enter 门 → 已归位", tr.states["screwdriver"].verdict is True)
    check("已归位时 PLC tool_back = 1", r["tool_back_level"] is True)
    check("已归位时 unreturned 为空", r["unreturned"] == [])

    for _ in range(2):
        r = tr.update(OUT)
    check("连续 2 帧移出仍保持已归位（抗瞬时遮挡）",
          tr.states["screwdriver"].verdict is True and r["tool_back_level"] is True)
    r = tr.update(OUT)
    check("第 3 帧达到 exit 门 → 未归位", tr.states["screwdriver"].verdict is False)
    check("未归位时 PLC tool_back = 0（与告警同源）", r["tool_back_level"] is False)
    check("未归位出现在 unreturned 列表", r["unreturned"] == ["screwdriver"])

    for _ in range(20):
        r = tr.update(OUT)
    check("持续缺席 20 帧后判定仍是未归位（旧实现计数会冻结在负值不再评估）",
          r["unreturned"] == ["screwdriver"] and r["tool_back_level"] is False)

    r = tr.update(IN)
    check("重新出现 1 帧不立即判归位（hit 需重新累积）", r["unreturned"] == ["screwdriver"])


def test_timeout():
    print("\n[5] 超时：按真实墙钟计时，未归位超时后标记 timeout")
    tr = RoiTracker(enter_cycles=1, exit_cycles=1, timeout_s=0.5)
    tr.mark("screwdriver", MARK)
    OUT = [("screwdriver", [900, 500, 1000, 600])]
    t0 = time.monotonic()
    hit_at = None
    for _ in range(200):
        r = tr.update(OUT)
        if r["timeout"]:
            hit_at = time.monotonic() - t0
            break
        time.sleep(0.02)
    check("超时被触发", hit_at is not None)
    check("触发时刻 >= 0.5s 且不过度滞后（< 1.5s）",
          hit_at is not None and 0.5 <= hit_at < 1.5,
          "实测 %.2fs" % (hit_at if hit_at else -1))
    check("timeout 与 unreturned 同时出现", r["unreturned"] == ["screwdriver"])


def test_plc_single_source():
    print("\n[6] PLC 电平与记忆判定同源（旧实现两者打架：记忆未归位而 PLC 已置 1）")
    tr = RoiTracker(enter_cycles=6, exit_cycles=2, timeout_s=999)
    tr.mark("screwdriver", MARK)
    IN = [("screwdriver", [105, 205, 175, 255])]
    OUT = [("screwdriver", [900, 500, 1000, 600])]
    inconsistent = []
    for i in range(1, 15):
        r = tr.update(IN if i <= 6 else OUT)
        verdict_returned = tr.states["screwdriver"].verdict
        if bool(r["tool_back_level"]) != verdict_returned:
            inconsistent.append(i)
    check("全程 PLC 电平 == 归位判定（无自相矛盾周期）", inconsistent == [], str(inconsistent))


def test_io_and_edge_cases():
    print("\n[7] 配置读写 / 边界 / 多框")
    tr = RoiTracker()
    tr.mark("screwdriver", MARK)
    tr.mark("multimeter", [400, 200, 500, 300])
    dump = tr.dump_rois()
    check("dump_rois 覆盖两个类别", set(dump) == {"screwdriver", "multimeter"})
    check("dump 结构兼容现有 {label:{box:[...]}}", isinstance(dump["screwdriver"]["box"], list))

    tr2 = RoiTracker()
    tr2.load_rois(dump)                                  # 新格式
    check("load_rois 回读一致", tr2.rois["screwdriver"] == tr.rois["screwdriver"])
    tr3 = RoiTracker()
    tr3.load_rois({"screwdriver": [100, 200, 180, 260]})  # 裸列表也接受
    check("load_rois 接受裸 box 列表", tr3.rois["screwdriver"] == [100.0, 200.0, 180.0, 260.0])

    r = tr.update([("screwdriver", [105, 205, 175, 255]),
                   ("screwdriver", [108, 208, 172, 252])])
    check("同类多框只计一次（取 IoU 最大者）",
          r["in_region"].count("screwdriver") <= 1 and len(tr.states) == 2)
    r = tr.update([("flame", [10, 10, 20, 20])])
    check("未标记 ROI 的类别不参与判定（flame 不出现）",
          "flame" not in r["in_region"] and "flame" not in r["unreturned"])

    r = tr.update([])
    check("空检测帧不抛异常", isinstance(r["in_region"], list))
    tr.clear()
    check("clear() 重置状态但保留 ROI", tr.states["screwdriver"].verdict is False
          and "screwdriver" in tr.rois)
    tr.clear(with_rois=True)
    check("clear(with_rois=True) 清空 ROI", tr.rois == {})


def main():
    print("ROI 算法自测 —— roi/roi_algorithm.py")
    for fn in (test_geometry, test_metrics, test_area_gate, test_hysteresis,
               test_timeout, test_plc_single_source, test_io_and_edge_cases):
        fn()
    total = len(PASS) + len(FAIL)
    print("\n%s  %d/%d 通过" % ("ALL PASS" if not FAIL else "FAILURES", len(PASS), total))
    if FAIL:
        print("失败项：" + ", ".join(FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
