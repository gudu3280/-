"""YOLO目标检测服务"""
import logging
import numpy as np
import os
from typing import List, Tuple, Optional
from datetime import datetime
import cv2

from ..config import (
    MODEL_PATH, CLASS_NAMES, CLASS_NAMES_ZH, DANGER_CLASSES,
    MODEL_INPUT_SIZE, CONFIDENCE_THRESHOLD, NMS_THRESHOLD,
    MIN_BBOX_AREA,
    ENSEMBLE_TOOL_ENABLED, ENSEMBLE_TOOL_MODEL_PATH,
    ENSEMBLE_TOOL_STRIDE, V13_TOOL_TO_V26, ENSEMBLE_TOOL_SMOKING_CONF, ENSEMBLE_TOOL_SCREWDRIVER_CONF,
    ENSEMBLE_HIRES_ENABLED, ENSEMBLE_HIRES_MODEL_PATH, ENSEMBLE_HIRES_STRIDE,
    ENSEMBLE_HIRES_CONF_SCALE, ENSEMBLE_HIRES_MIN_AREA, ENSEMBLE_HIRES_FALL_SCALE,
    FP_GATE_MODE, FP_GATE_FALL_AR, FP_GATE_FALL_CONF_HIGH,
    FP_GATE_SMOKING_CONF_HIGH, FP_GATE_HEAD_DIST_RATIO
)
from .runtime_thresholds import get_ensemble_tool_conf
from ..models.schemas import DetectionResult, FrameDetectionResult

logger = logging.getLogger("detector")

# 检测是否在 RK3588 上运行
# 设置为 True 启用 RKNN 模式，False 使用 ONNX 模式
IS_RK3588 = os.path.exists('/usr/lib/librknnrt.so')


# 检测是否在 Jetson (tegra) 平台运行 —— 用于日志与 CUDA 推理后端选择
def _is_jetson() -> bool:
    try:
        if os.path.exists('/etc/nv_tegra_release') or 'tegra' in os.uname().release.lower():
            return True
    except Exception:
        pass
    return False


IS_JETSON = _is_jetson()
# 优先使用量化模型，回退到非量化模型
_RKNN_QUANTIZED = MODEL_PATH.parent / "yolov13n_rk3588_quantized.rknn"
_RKNN_FALLBACK = MODEL_PATH.parent / "yolov13n_rk3588.rknn"
RKNN_MODEL_PATH = _RKNN_QUANTIZED if _RKNN_QUANTIZED.exists() else _RKNN_FALLBACK


class BaseDetector:
    """检测器基类，包含公共的预处理、NMS、IoU计算和绘制方法"""

    def _letterbox(self, image: np.ndarray, size: int):
        """Letterbox缩放到 size x size，返回 (padded RGB uint8, scale, pad_x, pad_y)；不修改 self 状态"""
        orig_h, orig_w = image.shape[:2]
        image_rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        scale = min(size / orig_w, size / orig_h)
        new_width = int(orig_w * scale)
        new_height = int(orig_h * scale)
        resized = cv2.resize(image_rgb, (new_width, new_height), interpolation=cv2.INTER_LINEAR)
        padded = np.full((size, size, 3), 114, dtype=np.uint8)
        pad_x = (size - new_width) // 2
        pad_y = (size - new_height) // 2
        padded[pad_y:pad_y + new_height, pad_x:pad_x + new_width] = resized
        return padded, scale, pad_x, pad_y

    def preprocess(self, image: np.ndarray) -> np.ndarray:
        """
        图像预处理 - Letterbox缩放

        Args:
            image: BGR格式图像

        Returns:
            预处理后的张量（格式由 _format_tensor 决定）
        """
        # 保存原始尺寸用于后处理
        self.orig_height, self.orig_width = image.shape[:2]
        padded, self.scale, self.pad_x, self.pad_y = self._letterbox(image, self.input_size)

        # 子类可重写 _format_tensor 以改变张量格式
        return self._format_tensor(padded)

    def _format_tensor(self, padded: np.ndarray) -> np.ndarray:
        """将填充后的图像转换为模型输入张量，子类可重写"""
        # 默认: NHWC (RKNN格式)
        return np.expand_dims(padded, axis=0)

    def _apply_nms(self, detections: List[DetectionResult],
                   nms_threshold: float) -> List[DetectionResult]:
        """应用非极大值抑制"""
        if not detections:
            return detections

        # 按类别分组应用NMS
        result = []
        class_groups = {}

        for det in detections:
            if det.class_id not in class_groups:
                class_groups[det.class_id] = []
            class_groups[det.class_id].append(det)

        for class_id, group in class_groups.items():
            # 按置信度排序
            group.sort(key=lambda x: x.confidence, reverse=True)

            keep = []
            while group:
                best = group.pop(0)
                keep.append(best)

                remaining = []
                for det in group:
                    iou = self._calculate_iou(best.bbox, det.bbox)
                    if iou < nms_threshold:
                        remaining.append(det)
                group = remaining

            result.extend(keep)

        return result

    def _calculate_iou(self, box1: List[float], box2: List[float]) -> float:
        """计算两个边界框的IoU"""
        x1 = max(box1[0], box2[0])
        y1 = max(box1[1], box2[1])
        x2 = min(box1[2], box2[2])
        y2 = min(box1[3], box2[3])

        inter_area = max(0, x2 - x1) * max(0, y2 - y1)

        area1 = (box1[2] - box1[0]) * (box1[3] - box1[1])
        area2 = (box2[2] - box2[0]) * (box2[3] - box2[1])

        union_area = area1 + area2 - inter_area

        return inter_area / union_area if union_area > 0 else 0

    def draw_detections(self, image: np.ndarray,
                       detections: List[DetectionResult]) -> np.ndarray:
        """在图像上绘制检测结果 - 使用OpenCV绘制框 + PIL局部渲染中文文字"""
        from PIL import Image, ImageDraw, ImageFont

        img_height, img_width = image.shape[:2]

        # 自适应参数
        if img_height >= 1080:
            font_size = 48
            box_width = 4
            padding = 16
        elif img_height >= 720:
            font_size = 32
            box_width = 3
            padding = 12
        else:
            font_size = 20
            box_width = 2
            padding = 8

        # 加载字体（只加载一次）
        if not hasattr(self, '_pil_font') or self._pil_font_size != font_size:
            self._pil_font_size = font_size
            for font_path in [
                "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                "C:/Windows/Fonts/msyh.ttc",
                "C:/Windows/Fonts/simhei.ttf",
            ]:
                try:
                    self._pil_font = ImageFont.truetype(font_path, font_size)
                    break
                except:
                    continue
            else:
                self._pil_font = ImageFont.load_default()

        # 复制图像避免修改原图
        result = image.copy()

        for det in detections:
            x1, y1, x2, y2 = [int(v) for v in det.bbox]

            # BGR颜色
            if det.is_danger:
                box_color_bgr = (0, 0, 255)   # 红色
                bg_color_bgr = (0, 0, 200)    # 深红色
            else:
                box_color_bgr = (255, 165, 0)  # 橙色/蓝色
                bg_color_bgr = (200, 130, 0)   # 深橙色

            # OpenCV画框
            cv2.rectangle(result, (x1, y1), (x2, y2), box_color_bgr, box_width)

            # 用PIL在小区域渲染中文文字
            label = f"{det.class_name_zh} {det.confidence:.0%}"

            # 测量文字尺寸
            dummy_img = Image.new('RGB', (200, font_size + 10), (0, 0, 0))
            dummy_draw = ImageDraw.Draw(dummy_img)
            text_bbox = dummy_draw.textbbox((0, 0), label, font=self._pil_font)
            text_w = text_bbox[2] - text_bbox[0] + padding * 2
            text_h = text_bbox[3] - text_bbox[1] + padding

            # 标签背景位置
            label_y1 = max(0, y1 - text_h - 4)
            label_y2 = label_y1 + text_h
            label_x2 = min(img_width, x1 + text_w)

            # OpenCV画标签背景
            cv2.rectangle(result, (x1, label_y1), (label_x2, label_y2), bg_color_bgr, -1)
            cv2.rectangle(result, (x1, label_y1), (label_x2, label_y2), box_color_bgr, 1)

            # 提取背景区域，用PIL渲染文字，贴回去
            bg_region = result[label_y1:label_y2, x1:label_x2]
            if bg_region.size > 0:
                pil_region = Image.fromarray(cv2.cvtColor(bg_region, cv2.COLOR_BGR2RGB))
                pil_draw = ImageDraw.Draw(pil_region)
                pil_draw.text((padding // 2, padding // 4), label, font=self._pil_font, fill=(255, 255, 255))
                result[label_y1:label_y2, x1:label_x2] = cv2.cvtColor(np.array(pil_region), cv2.COLOR_RGB2BGR)

        return result


class RKNNDetector(BaseDetector):
    """RKNN NPU 加速检测器（RK3588专用）"""

    def __init__(self, model_path: str = None):
        self.model_path = model_path or str(RKNN_MODEL_PATH)
        self.rknn = None
        self.input_size = MODEL_INPUT_SIZE
        self._load_model()

    def _load_model(self):
        """加载RKNN模型"""
        logger.info(f"[RKNN] 加载模型: {self.model_path}")

        try:
            from rknnlite.api import RKNNLite
            self.rknn = RKNNLite()

            # 加载模型
            ret = self.rknn.load_rknn(self.model_path)
            if ret != 0:
                raise RuntimeError(f"加载RKNN模型失败: {ret}")

            # 初始化运行时 - RK3588 使用 core_mask 参数
            # RKNN_LITE_SOC_ALL = 0, RKNN_LITE_SOC_RK3588 = 1
            ret = self.rknn.init_runtime(target=None, core_mask=RKNNLite.NPU_CORE_AUTO)
            if ret != 0:
                # 尝试不指定 core_mask
                ret = self.rknn.init_runtime(target=None)
                if ret != 0:
                    raise RuntimeError(f"初始化RKNN运行时失败: {ret}")

            logger.info("[RKNN] 模型加载成功，使用NPU加速")

        except ImportError:
            raise RuntimeError("RKNN Toolkit Lite2 未安装，请运行: pip install rknn-toolkit-lite2")

    def detect(self, image: np.ndarray, frame_id: int = 0,
               class_thresholds: dict = None) -> FrameDetectionResult:
        """执行检测 - 接口与YOLODetector一致"""
        conf_threshold = CONFIDENCE_THRESHOLD
        nms_threshold = NMS_THRESHOLD
        class_thresholds = class_thresholds or {}

        # 预处理
        input_tensor = self.preprocess(image)

        # RKNN推理
        outputs = self.rknn.inference(inputs=[input_tensor])

        # 后处理
        detections = self.postprocess(outputs, conf_threshold, nms_threshold, class_thresholds)

        # 判断是否有危险
        danger_types = list(set(d.class_name_zh for d in detections if d.is_danger))

        # 调试日志
        if frame_id % 30 == 0:
            logger.debug(f"[RKNN] 检测结果数量: {len(detections)}")
            if detections:
                for d in detections[:3]:
                    logger.debug(f"  - {d.class_name_zh}: {d.confidence:.2f}")

        return FrameDetectionResult(
            timestamp=datetime.now(),
            frame_id=frame_id,
            detections=detections,
            has_danger=len(danger_types) > 0,
            danger_types=danger_types
        )

    def postprocess(self, outputs: np.ndarray, conf_threshold: float,
                    nms_threshold: float, class_thresholds: dict) -> List[DetectionResult]:
        """后处理检测结果"""
        detections = []

        # RKNN输出格式处理
        predictions = outputs[0]

        # 处理不同维度的输出
        if len(predictions.shape) == 3:
            predictions = predictions[0]

        # YOLOv13输出格式: (num_attrs, num_boxes) 需要转置
        if predictions.shape[0] == 4 + len(CLASS_NAMES):
            predictions = predictions.T

        # 过滤低置信度检测
        _diag_printed = False
        _raw_bboxes = []  # 收集原始bbox用于范围诊断
        for pred in predictions:
            if pred.shape[0] < 4 + len(CLASS_NAMES):
                continue

            bbox = pred[:4]
            class_scores = pred[4:4+len(CLASS_NAMES)]

            class_id = np.argmax(class_scores)
            confidence = class_scores[class_id]

            threshold = class_thresholds.get(int(class_id), conf_threshold)

            # 诊断：首次检测到高置信度目标时打印关键信息
            if not _diag_printed and confidence > 0.4:
                _diag_printed = True
                logger.debug(f"[RKNN] 检测: {CLASS_NAMES.get(int(class_id), '?')}(conf={confidence:.3f}, "
                      f"threshold={threshold:.3f}, is_danger={CLASS_NAMES.get(int(class_id), '') in DANGER_CLASSES})"
                      f" raw_bbox=[{bbox[0]:.4f},{bbox[1]:.4f},{bbox[2]:.4f},{bbox[3]:.4f}]"
                      f" input_size={self.input_size} orig={self.orig_width}x{self.orig_height} scale={self.scale:.4f}")

            if confidence < threshold:
                continue

            # 收集原始bbox用于范围诊断
            if len(_raw_bboxes) < 10:
                _raw_bboxes.append(bbox.copy())

            # 转换边界框坐标
            cx, cy, w, h = bbox

            x1 = (cx - w / 2 - self.pad_x) / self.scale
            y1 = (cy - h / 2 - self.pad_y) / self.scale
            x2 = (cx + w / 2 - self.pad_x) / self.scale
            y2 = (cy + h / 2 - self.pad_y) / self.scale

            x1 = max(0, min(x1, self.orig_width))
            y1 = max(0, min(y1, self.orig_height))
            x2 = max(0, min(x2, self.orig_width))
            y2 = max(0, min(y2, self.orig_height))

            # 过滤过小的检测框（噪声/背景干扰）
            bbox_area = (x2 - x1) * (y2 - y1)
            if bbox_area < MIN_BBOX_AREA:
                continue

            class_name = CLASS_NAMES.get(class_id, f"class_{class_id}")
            class_name_zh = CLASS_NAMES_ZH.get(class_name, class_name)
            is_danger = class_name in DANGER_CLASSES

            detections.append(DetectionResult(
                class_id=int(class_id),
                class_name=class_name,
                class_name_zh=class_name_zh,
                confidence=float(confidence),
                bbox=[float(x1), float(y1), float(x2), float(y2)],
                is_danger=is_danger
            ))

        # 一次性bbox范围诊断（判断RKNN输出是归一化[0,1]还是像素空间[0,640]）
        if _raw_bboxes and not hasattr(self, '_bbox_range_logged'):
            self._bbox_range_logged = True
            all_vals = np.concatenate(_raw_bboxes)
            max_val = float(np.max(np.abs(all_vals)))
            min_val = float(np.min(all_vals))
            logger.debug(f"[RKNN] === bbox范围诊断 === min={min_val:.4f}, max={max_val:.4f}, input_size={self.input_size}")
            if max_val <= 1.5:
                logger.debug(f"[RKNN] ⚠️ bbox值在[0,1]范围，模型输出归一化坐标！当前代码假设像素空间，标记位置会错误！")
            elif max_val <= self.input_size * 1.2:
                logger.debug(f"[RKNN] ✓ bbox在像素空间(0-{self.input_size})，坐标转换正确")
            else:
                logger.debug(f"[RKNN] ⚠️ bbox超出预期范围，请检查模型输出格式")

        # 应用NMS
        if detections:
            detections = self._apply_nms(detections, nms_threshold)

        return detections


class YOLODetector(BaseDetector):
    """YOLO检测器（ONNX版本）"""

    def __init__(self, model_path: str = None):
        """
        初始化检测器

        Args:
            model_path: ONNX模型路径，默认使用配置中的路径
        """
        import onnxruntime as ort  # 延迟导入
        self.ort = ort
        self.model_path = model_path or str(MODEL_PATH)
        self.session = None
        self.input_name = None
        self.output_names = None
        self.input_size = MODEL_INPUT_SIZE
        self.active_provider = ''   # 实际生效的推理后端（CUDAExecutionProvider / CPUExecutionProvider）
        self.tool_session = None    # ensemble: v13 工具补充模型会话(未启用/加载失败为 None)
        self.tool_input_name = None
        self.tool_input_size = 0    # ensemble: v13 输入空间尺寸(可与主模型不同, 不同时单独建张量)
        self.hires_session = None   # ensemble: 高分(1280)补充模型会话(未启用/加载失败为 None)
        self.hires_input_name = None
        self.hires_input_size = 0
        self._hires_cache = []      # ensemble: 上一帧高分补充结果(stride 复用以降本)
        self._tool_cache = []       # ensemble: 上一帧 v13 工具补充结果(stride 复用以降本)
        self._load_model()

    def _format_tensor(self, padded: np.ndarray) -> np.ndarray:
        """ONNX模型输入: 归一化 + NCHW格式"""
        input_tensor = padded.astype(np.float32) / 255.0
        input_tensor = np.transpose(input_tensor, (2, 0, 1))  # HWC -> CHW
        input_tensor = np.expand_dims(input_tensor, axis=0)  # CHW -> BCHW
        return input_tensor

    def _load_model(self):
        """加载ONNX模型（Jetson 优先 TensorRT FP16 → CUDA → CPU，逐级回退保证可用）"""
        logger.info(f"[Detector] 加载模型: {self.model_path}")
        available = self.ort.get_available_providers()
        logger.info(f"[Detector] ONNXRuntime 可用 providers: {available}")

        cuda_opts = {
            'device_id': 0,
            'arena_extend_strategy': 'kNextPowerOfTwo',
            # HEURISTIC 而非 EXHAUSTIVE：EXHAUSTIVE 会在首次推理时穷举基准所有 cuDNN 卷积算法，
            # 导致首帧耗时数秒（实测工具检测首帧延迟 5.7s）；HEURISTIC 瞬时选定近似最优算法。
            'cudnn_conv_algo_search': 'HEURISTIC',
            'do_copy_in_default_stream': True,
        }

        providers = []
        # 1) TensorRT：仅当引擎缓存已存在时启用，避免服务启动触发数分钟冷构建而卡死。
        #    冷构建由 deploy/jetson 离线脚本单独完成，生成 backend/trt_cache/*.engine 后重启即自动走 TRT。
        if 'TensorrtExecutionProvider' in available:
            backend_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            cand = os.path.join(backend_dir, 'trt_cache')
            try:
                has_engine = os.path.isdir(cand) and any(f.endswith('.engine') for f in os.listdir(cand))
            except Exception:
                has_engine = False
            if has_engine:
                trt_opts = {
                    'device_id': 0,
                    'trt_fp16_enable': True,
                    'trt_engine_cache_enable': True,
                    'trt_engine_cache_path': cand,
                    'trt_timing_cache_enable': True,
                }
                providers.append(('TensorrtExecutionProvider', trt_opts))
                logger.info(f"[Detector] 发现 TRT 引擎缓存，启用 TensorRT FP16: {cand}")
            else:
                logger.info("[Detector] 未发现 TRT 引擎缓存，跳过 TensorRT（避免服务启动冷构建数分钟），改用 CUDA")
        # 2) CUDA（TensorRT 不可用/无缓存时的高性能回退）
        if 'CUDAExecutionProvider' in available:
            providers.append(('CUDAExecutionProvider', cuda_opts))
        # 3) CPU（最终兜底）
        providers.append('CPUExecutionProvider')

        # 逐级回退创建会话：首选列表 → CUDA+CPU → 纯CPU，任一成功即用
        attempt_lists = [providers]
        if 'CUDAExecutionProvider' in available:
            attempt_lists.append([('CUDAExecutionProvider', cuda_opts), 'CPUExecutionProvider'])
        attempt_lists.append(['CPUExecutionProvider'])
        self.session = None
        for plist in attempt_lists:
            try:
                self.session = self.ort.InferenceSession(self.model_path, providers=plist)
                names = [p[0] if isinstance(p, tuple) else p for p in plist]
                logger.info(f"[Detector] 会话创建成功，尝试的 providers={names}")
                break
            except Exception as e:
                logger.warning(f"[Detector] providers={plist} 创建会话失败: {e}，回退下一级")
        if self.session is None:
            raise RuntimeError("[Detector] 所有 provider 均无法创建推理会话")

        # 记录实际生效的 provider（会话可能忽略不可用的 EP）
        active = self.session.get_providers()
        self.active_provider = active[0] if active else 'CPUExecutionProvider'
        if 'Tensorrt' in self.active_provider:
            logger.info(f"[Detector] ✓ 使用 TensorRT FP16 加速推理 ({self.active_provider})")
        elif 'CUDA' in self.active_provider:
            logger.info(f"[Detector] ✓ 使用 CUDA GPU 加速推理 ({self.active_provider})")
        else:
            logger.info(f"[Detector] 使用 CPU 推理 ({self.active_provider})；如需 GPU 请安装 onnxruntime-gpu")

        # 获取输入输出信息
        input_info = self.session.get_inputs()[0]
        self.input_name = input_info.name
        self.output_names = [o.name for o in self.session.get_outputs()]

        logger.info(f"[Detector] 模型加载成功，输入: {self.input_name}, 输出: {self.output_names}, provider: {self.active_provider}")

        # 预热：在加载阶段跑几次空推理，提前触发 cuDNN 算法选择与 CUDA 内核加载/显存分配，
        # 否则首个真实帧会因冷启动付出数秒延迟（实测首帧 5.7s）。形状与 preprocess 输出一致(NCHW)。
        try:
            dummy = np.zeros((1, 3, self.input_size, self.input_size), dtype=np.float32)
            for _ in range(3):
                self.session.run(self.output_names, {self.input_name: dummy})
            logger.info("[Detector] 预热完成(3次空推理)，首帧冷启动延迟已消除")
        except Exception as e:
            logger.warning(f"[Detector] 预热失败(不影响功能): {e}")

        # ensemble: 加载 v13 工具补充模型(失败自动降级为单模型)
        self._load_tool_model()
        # ensemble: 加载 1280 高分补充模型(失败自动跳过高分路)
        self._load_hires_model()

    def postprocess(self, outputs: np.ndarray, conf_threshold: float = None,
                    nms_threshold: float = None,
                    class_thresholds: dict = None,
                    meta=None, min_area: float = None) -> List[DetectionResult]:
        """
        后处理检测结果

        Args:
            outputs: 模型输出
            conf_threshold: 默认置信度阈值
            nms_threshold: NMS阈值
            class_thresholds: 按类别的置信度阈值字典 {class_id: threshold}
            meta: (scale, pad_x, pad_y) 该输出对应的 letterbox 参数; 默认用本实例最近一次
                  preprocess 的状态(主路); 高分补充路传自己那份, 避免坐标映射错位
            min_area: 最小框面积门(原图坐标系); 默认 MIN_BBOX_AREA; 高分路传独立较低值放行远距离小目标

        Returns:
            检测结果列表
        """
        conf_threshold = conf_threshold or CONFIDENCE_THRESHOLD
        nms_threshold = nms_threshold or NMS_THRESHOLD
        class_thresholds = class_thresholds or {}
        scale, pad_x, pad_y = meta if meta is not None else (self.scale, self.pad_x, self.pad_y)

        num_cls = len(CLASS_NAMES)

        # ---- 1. 规整为 2D: (num_boxes, num_attrs) ----
        pred = np.asarray(outputs)
        while pred.ndim > 2:            # (1, attrs, boxes) -> (attrs, boxes)
            pred = pred[0]
        if pred.ndim != 2:
            return []

        attrs_4 = 4 + num_cls           # x,y,w,h + 各类别分数（原始 one-to-many）
        attrs_5 = 5 + num_cls           # x,y,w,h,obj_conf + 各类别分数
        a0, a1 = pred.shape
        if a0 in (attrs_4, attrs_5) and a1 not in (attrs_4, attrs_5):
            pred = pred.T               # (attrs, boxes) -> (boxes, attrs)

        num_attrs = pred.shape[1]
        # ---- YOLO26 end-to-end(nms=False) 输出 (N,300,6): [x1,y1,x2,y2,conf,cls]，xyxy，已免 NMS ----
        # 仅当列数=6 且不等于原始格式列数时判定（本项目 9 类 attrs_4=13，无歧义）
        if num_attrs == 6 and num_attrs not in (attrs_4, attrs_5):
            return self._postprocess_end2end(pred, conf_threshold, class_thresholds)
        if num_attrs < attrs_4:
            return []                   # 列数不足，异常布局直接返回

        boxes = pred[:, :4]
        if num_attrs == attrs_5:
            class_scores = pred[:, 5:] * pred[:, 4:5]   # 乘以 obj_conf
        else:
            class_scores = pred[:, -num_cls:]

        # ---- 2. 向量化求每框最高分类别与置信度（C 级批量，替代逐框 Python 循环）----
        class_ids = np.argmax(class_scores, axis=1)
        confidences = np.max(class_scores, axis=1)

        # ---- 3. 逐类别阈值（仅 num_cls 次查表）后向量化过滤 ----
        if class_thresholds:
            thr_lut = np.array([class_thresholds.get(c, conf_threshold) for c in range(num_cls)],
                               dtype=np.float32)
            thr_vec = thr_lut[class_ids]
        else:
            thr_vec = conf_threshold
        mask = confidences >= thr_vec
        if not np.any(mask):
            return []
        boxes = boxes[mask]
        class_ids = class_ids[mask]
        confidences = confidences[mask]

        # ---- 4. letterbox -> 原图坐标（向量化）----
        cx, cy, w, h = boxes[:, 0], boxes[:, 1], boxes[:, 2], boxes[:, 3]
        x1 = np.clip((cx - w / 2 - pad_x) / scale, 0, self.orig_width)
        y1 = np.clip((cy - h / 2 - pad_y) / scale, 0, self.orig_height)
        x2 = np.clip((cx + w / 2 - pad_x) / scale, 0, self.orig_width)
        y2 = np.clip((cy + h / 2 - pad_y) / scale, 0, self.orig_height)

        # ---- 5. 过滤过小框（噪声/背景干扰）----
        _min_area = MIN_BBOX_AREA if min_area is None else min_area
        keep = (x2 - x1) * (y2 - y1) >= _min_area
        if not np.any(keep):
            return []
        x1, y1, x2, y2 = x1[keep], y1[keep], x2[keep], y2[keep]
        class_ids, confidences = class_ids[keep], confidences[keep]

        # ---- 6. 仅对存活的少量框（通常 0~几十个）构造结果 ----
        detections = []
        for i in range(class_ids.shape[0]):
            cid = int(class_ids[i])
            class_name = CLASS_NAMES.get(cid, f"class_{cid}")
            detections.append(DetectionResult(
                class_id=cid,
                class_name=class_name,
                class_name_zh=CLASS_NAMES_ZH.get(class_name, class_name),
                confidence=float(confidences[i]),
                bbox=[float(x1[i]), float(y1[i]), float(x2[i]), float(y2[i])],
                is_danger=class_name in DANGER_CLASSES
            ))

        # 调试统计：仅 DEBUG 级别才计算，避免生产环境每帧空跑全量循环
        if logger.isEnabledFor(logging.DEBUG):
            cmax = class_scores.max(axis=0)
            top5 = np.argsort(cmax)[::-1][:5]
            logger.debug("[Detector] 各类别最高分: " + ", ".join(
                f"{CLASS_NAMES_ZH.get(CLASS_NAMES.get(int(c), ''), CLASS_NAMES.get(int(c), c))}={cmax[c]:.3f}"
                for c in top5))
            logger.debug(f"[Detector] 存活框数={len(detections)}, 输出形状={np.asarray(outputs).shape}")

        # ---- 7. NMS（仅作用于少量存活框）----
        if detections:
            detections = self._apply_nms(detections, nms_threshold)

        return detections

    def _postprocess_end2end(self, pred: np.ndarray, conf_threshold: float,
                             class_thresholds: dict) -> List[DetectionResult]:
        """
        YOLO26 end-to-end(nms=False) 输出后处理。

        pred: (N, 6)，每行 [x1, y1, x2, y2, confidence, class_id]，坐标位于
        letterbox 后的模型输入空间(xyxy)，模型已免 NMS，故此处仅做置信度过滤 +
        反映射回原图，不再调用 _apply_nms。
        """
        num_cls = len(CLASS_NAMES)
        confidences = pred[:, 4]
        class_ids = pred[:, 5].astype(np.int32)

        # 合法类别 + 逐类别阈值过滤（向量化）
        valid = (class_ids >= 0) & (class_ids < num_cls)
        if not np.any(valid):
            return []
        if class_thresholds:
            thr_lut = np.array([class_thresholds.get(c, conf_threshold) for c in range(num_cls)],
                               dtype=np.float32)
            thr_vec = thr_lut[np.clip(class_ids, 0, num_cls - 1)]
        else:
            thr_vec = conf_threshold
        mask = valid & (confidences >= thr_vec)
        if not np.any(mask):
            return []
        x1i, y1i, x2i, y2i = pred[mask, 0], pred[mask, 1], pred[mask, 2], pred[mask, 3]
        class_ids, confidences = class_ids[mask], confidences[mask]

        # letterbox -> 原图坐标（xyxy，直接减 pad 除 scale）
        x1 = np.clip((x1i - self.pad_x) / self.scale, 0, self.orig_width)
        y1 = np.clip((y1i - self.pad_y) / self.scale, 0, self.orig_height)
        x2 = np.clip((x2i - self.pad_x) / self.scale, 0, self.orig_width)
        y2 = np.clip((y2i - self.pad_y) / self.scale, 0, self.orig_height)

        # 过滤过小框（噪声/背景干扰）
        keep = (x2 - x1) * (y2 - y1) >= MIN_BBOX_AREA
        if not np.any(keep):
            return []

        detections = []
        for i in np.nonzero(keep)[0]:
            cid = int(class_ids[i])
            class_name = CLASS_NAMES.get(cid, f"class_{cid}")
            detections.append(DetectionResult(
                class_id=cid,
                class_name=class_name,
                class_name_zh=CLASS_NAMES_ZH.get(class_name, class_name),
                confidence=float(confidences[i]),
                bbox=[float(x1[i]), float(y1[i]), float(x2[i]), float(y2[i])],
                is_danger=class_name in DANGER_CLASSES
            ))
        # end-to-end 已免 NMS，无需再 _apply_nms
        return detections

    def _load_tool_model(self):
        """ensemble: 加载 v13(9类) ONNX 作为工具补充模型；未启用/缺失/输入尺寸不符则保持 None。"""
        if not ENSEMBLE_TOOL_ENABLED:
            return
        if not ENSEMBLE_TOOL_MODEL_PATH.exists():
            logger.warning(f"[Detector] ensemble 工具模型不存在: {ENSEMBLE_TOOL_MODEL_PATH}，降级单模型")
            return
        try:
            available = self.ort.get_available_providers()
            providers = [p for p in ('CUDAExecutionProvider', 'CPUExecutionProvider') if p in available]
            sess = self.ort.InferenceSession(str(ENSEMBLE_TOOL_MODEL_PATH), providers=providers or None)
            tin = sess.get_inputs()[0]
            # 工具模型输入尺寸允许与主模型不同(如主 1280 / v13 640): 不同时 _tool_supplement 按工具尺寸单独建张量
            self.tool_input_size = int(tin.shape[2])
            self.tool_session = sess
            self.tool_input_name = tin.name
            try:  # 预热一次，消除首帧冷启动
                sess.run(None, {tin.name: np.zeros(
                    (1, 3, self.tool_input_size, self.tool_input_size), dtype=np.float32)})
            except Exception:
                pass
            logger.info(f"[Detector] ensemble 工具补充模型已加载: "
                        f"{ENSEMBLE_TOOL_MODEL_PATH.name} providers={sess.get_providers()}")
        except Exception as e:
            logger.warning(f"[Detector] ensemble 工具模型加载失败(降级单模型): {e}")
            self.tool_session = None

    def _load_hires_model(self):
        """ensemble 高分补充: 加载同权重 1280 ONNX, 每 stride 帧跑一次补远距离小目标召回; 未启用/缺失/加载失败保持 None。"""
        if not ENSEMBLE_HIRES_ENABLED:
            return
        if not ENSEMBLE_HIRES_MODEL_PATH.exists():
            logger.warning(f"[Detector] ensemble 高分模型不存在: {ENSEMBLE_HIRES_MODEL_PATH}，跳过高分补充")
            return
        try:
            available = self.ort.get_available_providers()
            providers = [p for p in ('CUDAExecutionProvider', 'CPUExecutionProvider') if p in available]
            sess = self.ort.InferenceSession(str(ENSEMBLE_HIRES_MODEL_PATH), providers=providers or None)
            tin = sess.get_inputs()[0]
            self.hires_input_size = int(tin.shape[2])
            self.hires_session = sess
            self.hires_input_name = tin.name
            try:  # 预热一次，消除首帧冷启动
                sess.run(None, {tin.name: np.zeros(
                    (1, 3, self.hires_input_size, self.hires_input_size), dtype=np.float32)})
            except Exception:
                pass
            logger.info(f"[Detector] ensemble 高分补充模型已加载: "
                        f"{ENSEMBLE_HIRES_MODEL_PATH.name} providers={sess.get_providers()}")
        except Exception as e:
            logger.warning(f"[Detector] 高分模型加载失败(跳过高分补充): {e}")
            self.hires_session = None

    def _tool_supplement(self, image: np.ndarray,
                         main_tensor: np.ndarray = None) -> List[DetectionResult]:
        """v13(9类)工具补充：仅取补充类映射回 11 类索引。
        输入尺寸与主模型一致时复用主张量；否则按工具尺寸单独 letterbox 建张量(如主 1280 / v13 640)。
        v13 输出 [1,13,8400](4+9 one-to-many)，转置后 cs=out[:,4:13]。"""
        if main_tensor is not None and self.tool_input_size == self.input_size:
            tensor, scale, pad_x, pad_y = main_tensor, self.scale, self.pad_x, self.pad_y
        else:
            padded, scale, pad_x, pad_y = self._letterbox(image, self.tool_input_size)
            tensor = self._format_tensor(padded)
        out = np.asarray(self.tool_session.run(None, {self.tool_input_name: tensor})[0])
        while out.ndim > 2:
            out = out[0]
        if out.shape[0] == 13 and out.shape[1] != 13:
            out = out.T
        if out.ndim != 2 or out.shape[1] < 13:
            return []
        cs = out[:, 4:13]
        cid9 = np.argmax(cs, axis=1)
        conf = np.max(cs, axis=1)
        valid = np.zeros_like(cid9, dtype=bool)
        for v13cid in V13_TOOL_TO_V26:
            valid |= (cid9 == v13cid)
        # v13 补充路阈值运行时可调(runtime_thresholds), 每次读取以即时生效;
        # smoking(v13 cid 8) 用独立更高门: 远景窗帘/白条物体 0.2~0.4 段误检密集(实测 0.32),
        # 全局抬门会误杀万用表真目标(0.246); 近景真吸烟 v13 典型 0.8+ 不受影响
        _tc = get_ensemble_tool_conf()
        _thr9 = np.full(9, _tc, dtype=np.float32)
        _thr9[8] = ENSEMBLE_TOOL_SMOKING_CONF   # smoking: 门 0.35 放出真烟, 物品误报由 FP-Gate 空间关联门兜底
        _thr9[5] = ENSEMBLE_TOOL_SCREWDRIVER_CONF  # screwdriver: 桌上长条物 0.27~0.41 误检密集, 独立抬门
        mask = valid & (conf >= _thr9[cid9])
        if not np.any(mask):
            return []
        boxes = out[mask, :4]
        cid9m = cid9[mask]
        confm = conf[mask]
        cx, cy, w, h = boxes[:, 0], boxes[:, 1], boxes[:, 2], boxes[:, 3]
        x1 = np.clip((cx - w / 2 - pad_x) / scale, 0, self.orig_width)
        y1 = np.clip((cy - h / 2 - pad_y) / scale, 0, self.orig_height)
        x2 = np.clip((cx + w / 2 - pad_x) / scale, 0, self.orig_width)
        y2 = np.clip((cy + h / 2 - pad_y) / scale, 0, self.orig_height)
        keep = (x2 - x1) * (y2 - y1) >= MIN_BBOX_AREA
        detections = []
        for i in np.nonzero(keep)[0]:
            v26cid = V13_TOOL_TO_V26[int(cid9m[i])]
            class_name = CLASS_NAMES.get(v26cid, f"class_{v26cid}")
            detections.append(DetectionResult(
                class_id=v26cid,
                class_name=class_name,
                class_name_zh=CLASS_NAMES_ZH.get(class_name, class_name),
                confidence=float(confm[i]),
                bbox=[float(x1[i]), float(y1[i]), float(x2[i]), float(y2[i])],
                is_danger=class_name in DANGER_CLASSES
            ))
        return detections

    def _apply_fp_gate(self, detections: List[DetectionResult]) -> List[DetectionResult]:
        """后处理误报门(三路合并后统一过滤, FP_GATE_MODE: on=拦截 / log=仅记录不杀 / off=关闭):
        (1) fall 几何门: 宽高比 < FP_GATE_FALL_AR 的 fall 框为站/坐/弯腰姿态混淆
            (实测站立者被判 fall 0.72, danger 类绕过时序平滑直接报警+联动PLC), 直接拦截;
            超高置信度(≥FP_GATE_FALL_CONF_HIGH)豁免, 兑底极端姿态真跌倒;
        (2) smoking 空间关联门: 真烟在嘴边(同帧 head 附近), 白色小物品/窗帘远离人头——
            与任一 head 中心距 < head 高×FP_GATE_HEAD_DIST_RATIO 保留;
            否则需 conf ≥ FP_GATE_SMOKING_CONF_HIGH 才放行(head 漏检兑底)。"""
        if FP_GATE_MODE == "off" or not detections:
            return detections
        head_boxes = [d.bbox for d in detections if d.class_name == "head"]
        kept = []
        for d in detections:
            if d.class_name == "fall":
                w = max(0.0, d.bbox[2] - d.bbox[0])
                h = max(0.0, d.bbox[3] - d.bbox[1])
                ar = (w / h) if h > 1.0 else 99.0
                if ar >= FP_GATE_FALL_AR or d.confidence >= FP_GATE_FALL_CONF_HIGH:
                    kept.append(d)
                elif FP_GATE_MODE == "log":
                    print(f"[FP-Gate][log] fall ar={ar:.2f} conf={d.confidence:.2f} (shadow 不杀)", flush=True)
                    kept.append(d)
                else:
                    print(f"[FP-Gate] 拦截 fall ar={ar:.2f} conf={d.confidence:.2f}", flush=True)
                continue
            if d.class_name == "smoking" and d.confidence < FP_GATE_SMOKING_CONF_HIGH:
                scx = (d.bbox[0] + d.bbox[2]) / 2
                scy = (d.bbox[1] + d.bbox[3]) / 2
                near = False
                for hb in head_boxes:
                    hh = max(1.0, hb[3] - hb[1])
                    if (abs(scx - (hb[0] + hb[2]) / 2) < hh * FP_GATE_HEAD_DIST_RATIO
                            and abs(scy - (hb[1] + hb[3]) / 2) < hh * FP_GATE_HEAD_DIST_RATIO):
                        near = True
                        break
                if near:
                    kept.append(d)
                elif FP_GATE_MODE == "log":
                    print(f"[FP-Gate][log] smoking conf={d.confidence:.2f} 无关联head (shadow 不杀)", flush=True)
                    kept.append(d)
                else:
                    print(f"[FP-Gate] 拦截 smoking conf={d.confidence:.2f} 无关联head", flush=True)
                continue
            kept.append(d)
        return kept

    def detect(self, image: np.ndarray, frame_id: int = 0,
               class_thresholds: dict = None) -> FrameDetectionResult:
        """
        执行目标检测

        Args:
            image: BGR格式图像
            frame_id: 帧ID
            class_thresholds: 按类别的置信度阈值字典

        Returns:
            帧检测结果
        """
        # 预处理
        input_tensor = self.preprocess(image)

        # 推理
        outputs = self.session.run(self.output_names, {self.input_name: input_tensor})

        # 后处理
        detections = self.postprocess(outputs[0], class_thresholds=class_thresholds)

        # ensemble: v13 工具补充(工具为静态物体, 每 stride 帧重算, 其余帧复用缓存), 跨模型 NMS 去重
        if self.tool_session is not None:
            if frame_id % max(1, ENSEMBLE_TOOL_STRIDE) == 0:
                self._tool_cache = self._tool_supplement(image, input_tensor)
            if self._tool_cache:
                detections = self._apply_nms(detections + list(self._tool_cache), NMS_THRESHOLD)

        # ensemble: 高分补充(1280 同权重模型每 stride 帧跑一次补远距离小目标, 其余帧复用缓存), 与主路 NMS 去重
        if self.hires_session is not None:
            if frame_id % max(1, ENSEMBLE_HIRES_STRIDE) == 0:
                padded, h_scale, h_px, h_py = self._letterbox(image, self.hires_input_size)
                h_out = self.hires_session.run(
                    None, {self.hires_input_name: self._format_tensor(padded)})[0]
                # 高分路独立门控: 远距离小目标在1280上置信度结构性偏低(0.2~0.4), 复用主路阈值会团灭;
                # 按缩放系数自动降阈(fall 用更高门: 报警敏感类误报代价高) + 面积门分路放行原图20~27px小框;
                # 合并NMS时近距目标由主路高分框主导
                scaled_thresholds = ({cid: thr * (ENSEMBLE_HIRES_FALL_SCALE
                                                  if CLASS_NAMES.get(cid) == "fall"
                                                  else ENSEMBLE_HIRES_CONF_SCALE)
                                      for cid, thr in class_thresholds.items()}
                                     if class_thresholds else None)
                self._hires_cache = self.postprocess(
                    h_out, class_thresholds=scaled_thresholds, meta=(h_scale, h_px, h_py),
                    min_area=ENSEMBLE_HIRES_MIN_AREA)
                # 边缘截断过滤: 触及画面左右缘的目标只露局部, 1280分支易把截断人体误判为
                # fall(实测边缘半身人 fall 0.28 直接触发报警), 此类检出不可靠, 直接丢弃
                if self._hires_cache:
                    _ih, _iw = image.shape[:2]
                    _mx = max(8, int(_iw * 0.02))
                    self._hires_cache = [
                        d for d in self._hires_cache
                        if d.bbox[0] > _mx and d.bbox[2] < _iw - _mx]
                if self._hires_cache:
                    print(f"[Detector] 高分路补充检出 {len(self._hires_cache)} 框: "
                          + ", ".join(f"{d.class_name_zh}={d.confidence:.2f}"
                                      for d in self._hires_cache[:3]), flush=True)
            if self._hires_cache:
                detections = self._apply_nms(detections + list(self._hires_cache), NMS_THRESHOLD)

        # FP-Gate: fall 几何误报门(三路合并后统一过滤, 覆盖主路/高分/v13)
        detections = self._apply_fp_gate(detections)

        # 调试日志
        if frame_id % 30 == 0:
            logger.debug(f"[Detector] 检测结果数量: {len(detections)}")
            if detections:
                for d in detections[:3]:  # 只显示前3个
                    logger.debug(f"  - {d.class_name_zh}: {d.confidence:.2f}")

        # 判断是否有危险
        danger_types = list(set(d.class_name_zh for d in detections if d.is_danger))

        return FrameDetectionResult(
            timestamp=datetime.now(),
            frame_id=frame_id,
            detections=detections,
            has_danger=len(danger_types) > 0,
            danger_types=danger_types
        )


# 全局检测器实例
_detector_instance = None


def get_detector():
    """获取全局检测器实例（自动选择RKNN或ONNX）"""
    global _detector_instance
    if _detector_instance is None:
        if IS_RK3588 and RKNN_MODEL_PATH.exists():
            logger.info(f"[Detector] 检测到RK3588平台，使用RKNN NPU加速")
            try:
                _detector_instance = RKNNDetector()
            except Exception as e:
                logger.info(f"[Detector] RKNN加载失败: {e}，回退到ONNX")
                _detector_instance = YOLODetector()
        else:
            if IS_JETSON:
                logger.info(f"[Detector] Jetson 平台，使用 ONNX Runtime 推理（优先 CUDA GPU）")
            else:
                logger.info(f"[Detector] 使用 ONNX 推理")
            _detector_instance = YOLODetector()
    return _detector_instance
