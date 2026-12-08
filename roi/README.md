# ROI（工具归位区域）算法

实验室安全检测系统的**工具归位判定**算法：判断"工具是否回到了指定归位区域"，输出未归位列表、
超时报警，并驱动 PLC 寄存器 D682（`tool_back`：在区域=1 报警，离开=0）。

本目录是**参考实现 + 证据脚本**，生产代码未 import 任何文件。生产侧现有逻辑在
`backend/app/services/tool_detection_service.py` 与 `backend/app/routers/tool_detection.py`。

## 目录

| 文件 | 作用 |
|---|---|
| `roi_algorithm.py` | 核心算法：几何判定 + 时序迟滞 + 超时 + PLC 电平。直接运行可看演示输出 |
| `selftest.py` | 48 项断言自测，退出码 0=全过 / 1=有失败，可直接接 CI |
| `repro_current_impl.py` | 用**仓库现有服务代码**复现 4 处缺陷（只读，PLC 已 stub，不发网络包） |
| `__init__.py` | 包导出，支持 `from roi.roi_algorithm import RoiTracker` |

## 快速运行

```bash
python roi/selftest.py              # 断言自测（48/48 通过）
python roi/roi_algorithm.py         # 算法演示（几何表 + 时序表 + 超时实测）
python roi/repro_current_impl.py    # 复现现有实现的缺陷
```

## 算法三步

### 1. ROI 生成 —— 与前端显示形状一致的正方形

```python
roi_from_bbox(bbox, scale=1.0, min_side=0.0)
# ROI = 以标记时检测框中心为心、边长 = max(w, h) * scale 的正方形
```

`scale` 即前端"区域缩放"配置项（`ToolDetectionConfig.scale`），用于给归位位置留容差。

### 2. 成员判定 —— 真 IoU，无中心点短路

```python
in_roi(det, roi, iou_thr=0.3, max_area_ratio=4.0)  # -> (是否在区域内, 真IoU, 覆盖率)
```

- **主判据**：真 IoU = `inter / union` ≥ `iou_thr`
- **纵深防御**：面积比 `det_area / roi_area > max_area_ratio` 直接判否

> 实测提醒：`iou_thr=0.3` 时面积门是**冗余**的——面积比 r 的框最大可能 IoU ≤ 1/r，
> 故 r > 1/0.3 = 3.33 必然过不了 IoU 门。面积门的价值在把 `iou_thr` 调低追召回时
> 仍能挡住大物体。主判据始终是真 IoU，别指望面积门当主判据。

### 3. 时序 —— 显式迟滞，单一状态源

```python
tr = RoiTracker(enter_cycles=5, exit_cycles=3, timeout_s=15.0)
tr.mark("screwdriver", bbox, scale=1.2)
snap = tr.update([("screwdriver", det_bbox), ...])
# snap = {"in_region": [...], "unreturned": [...], "timeout": [...], "tool_back_level": bool}
```

- 连续 `enter_cycles` 帧在 ROI 内 → 认定**已归位**（抗单帧漏检）
- 连续 `exit_cycles` 帧不在 → 认定**未归位**（抗瞬时遮挡）
- 未归位持续 `timeout_s` 秒 → 进 `timeout` 列表（驱动报警）
- `tool_back_level` 与 `in_region` **同源**，不再出现"记忆说未归位、PLC 却已置 1"

## 与现有实现的差异（4 处，均有实测证据）

| # | 现有实现 | 实测证据 | 本实现 |
|---|---|---|---|
| 1 | 存裸 bbox 当 ROI，却画成中心正方形 | 存 `[100,200,180,260]`，画 `[100,190,180,270]`；中心 (140,195) 的探针画面上在框内、算法判 out | ROI 一律正方形，决策框 = 显示框 |
| 2 | 名为 IoU，实为 `inter/det_area`（分母缺并集） | 同一对框真 IoU=0.120，旧口径给 0.250 → "阈值 0.3"实际等价真 IoU≈0.15，判定宽松一倍多 | 真 IoU `inter/union` |
| 3 | `center_in_box or iou > 0.3` 中心点短路 | 360×200 大框盖住 ROI，旧口径比值仅 0.092 却因中心在框内被判 `in_region=True` | 去掉中心点短路，只看真 IoU |
| 4 | 负计数滑窗 + PLC 跟当帧原始检测走 | 计数重置为 -5 后冻结（55 周期 `min=max=-4`，永不重评）；第 1-5 周期记忆=未归位而 PLC 已置 1 | 显式 enter/exit 迟滞，单一状态源 |

### 关于缺陷 4 的补充

现有实现"连续多少帧在 ROI 内才算归位"的答案是 **`short_memory_frames + 1` = 6 帧**
（实测：第 6 帧才转为已归位），而 PLC 电平第 1 帧就置 1 —— 两条时间线不一致。

## 接入现有系统的步骤

1. **换判定**：把 `ToolDetectionService.process_frame()` 内的
   `_check_in_region / _update_memory / _get_unreturned / _update_timeout / _send_in_region_alarm`
   五段替换为一次 `tracker.update()`。
2. **ROI 配置**：`RoiTracker.load_rois()` 直接吃现有
   `backend/data/tool_regions/{camera_id}_regions.json` 的 `{label: {box: [...]}}` 结构，
   无需改磁盘格式；`dump_rois()` 输出同结构。
   > 注意：旧配置里 `box` 是标记时的**检测框**，本实现会把它当正方形边长源使用。
   > 若要保留原有归位位置语义，建议在页面上重新"标记工具区域"一次。
3. **PLC 电平**：用 `snap["tool_back_level"]` 调 `plc_service.update_signal('tool_back', level)`，
   替换原先直接用 `in_region` 的那一行。
4. **参数映射**：前端"短期记忆帧" → `enter_cycles`；新增 `exit_cycles`（建议 2-3，抗遮挡）；
   "超时时间" → `timeout_s`；"区域缩放" → `scale`（现已真正生效）。

## 未定义项

`ToolDetectionConfig.width_ratio`（区宽比）在现有实现中**完全不参与运算**——实测
`scale=4/width_ratio=3` 与 `scale=1/width_ratio=0` 判定结果一致，且 ROI box 不受影响。
本实现同样未使用它，因为无法从代码推断其原始语义（推测是给 ROI 加"宽高比"约束，
但没有任何调用点或注释支撑）。**需要业务侧确认它想表达什么**，再决定是否并入
`roi_from_bbox()`。
