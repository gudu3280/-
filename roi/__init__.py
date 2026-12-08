"""ROI（工具归位区域）算法包。

生产代码未 import 本包；它是替换/对照用的参考实现 + 证据脚本。

    from roi.roi_algorithm import RoiTracker, roi_from_bbox, in_roi
"""
from .roi_algorithm import (  # noqa: F401
    BBox,
    LabelState,
    RoiTracker,
    containment,
    in_roi,
    roi_from_bbox,
    true_iou,
)

__all__ = [
    "BBox", "LabelState", "RoiTracker",
    "containment", "in_roi", "roi_from_bbox", "true_iou",
]
