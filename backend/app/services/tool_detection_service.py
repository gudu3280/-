"""工具归位检测服务"""
import json
import math
import time
import threading
from typing import Dict, List, Optional, Tuple, Set
from collections import defaultdict
from datetime import datetime
import cv2
import numpy as np

from ..models.schemas import (
    ToolRegion, ToolDetectionConfig, ToolDetectionResult
)

# 工具告警类型 - 历史遗留编号(旧PC代理路径); 现 PLC 走信号控制器 'tool_back' 信号(D682), 见 plc_service_auto.SIGNAL_REGS
TOOL_ALARM_TYPE = 5


class ToolDetectionState:
    """单个摄像头的工具检测状态"""
    def __init__(self):
        self.regions: Dict[str, ToolRegion] = {}  # 工具区域 {label: ToolRegion}
        self.memory_all: Dict[str, int] = {}  # 所有工具记忆帧计数
        self.memory_in_region: Dict[str, int] = {}  # 区域内工具记忆帧计数
        self.timeout_timer: Dict[str, float] = {}  # 超时计时器
        self.unreturned_tools: List[str] = []  # 未归还工具
        self.timeout_tools: List[str] = []  # 超时工具
        self.alarmed_tools: Set[str] = set()  # 已发送告警的工具
        self.is_detecting = False
        self.lock = threading.Lock()


class ToolDetectionService:
    """工具归位检测服务"""
    
    def __init__(self):
        # 每个摄像头的检测状态
        self.states: Dict[str, ToolDetectionState] = {}
        # 全局配置
        self.config = ToolDetectionConfig()
        # 检测器引用（延迟获取）
        self._detector = None
        
    def get_state(self, camera_id: str) -> ToolDetectionState:
        """获取或创建摄像头状态"""
        if camera_id not in self.states:
            self.states[camera_id] = ToolDetectionState()
        return self.states[camera_id]
    
    def update_config(self, config: ToolDetectionConfig):
        """更新检测配置"""
        self.config = config
    
    def mark_regions(self, camera_id: str, frame: np.ndarray, detections: List) -> Tuple[Dict[str, ToolRegion], np.ndarray]:
        """
        标记工具区域
        
        增量更新：仅将本次检测到的工具添加/更新到区域配置中，
        保留之前已标记但本次未检测到的工具区域。
        
        Args:
            camera_id: 摄像头ID
            frame: 当前帧
            detections: 检测结果列表
            
        Returns:
            (标记的区域字典, 绘制后的图像)
        """
        state = self.get_state(camera_id)
        # 不再清空 state.regions，保留已有的区域配置
        
        imgbox = frame.copy()
        
        for det in detections:
            label = det.class_name
            box = det.bbox
            confidence = det.confidence
            
            x1, y1, x2, y2 = map(int, box)
            cv2.rectangle(imgbox, (x1, y1), (x2, y2), (0, 255, 0), 2)
            cv2.putText(imgbox, f"{label}: {confidence:.2f}", 
                       (x1, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)
            
            # 更新或新增区域（保留未检测到的旧区域）
            state.regions[label] = ToolRegion(
                label=label,
                box=box,
                confidence=confidence,
                size=list(frame.shape)
            )
        
        return state.regions, imgbox
    
    def load_regions(self, camera_id: str, regions_data: Dict):
        """加载保存的区域配置"""
        state = self.get_state(camera_id)
        state.regions = {}
        for label, data in regions_data.items():
            state.regions[label] = ToolRegion(
                label=label,
                box=data['box'],
                confidence=data.get('confidence', 1.0),
                size=data.get('size')
            )
    
    def save_regions(self, camera_id: str) -> Dict:
        """保存区域配置"""
        state = self.get_state(camera_id)
        result = {}
        for label, region in state.regions.items():
            result[label] = {
                'box': region.box,
                'confidence': region.confidence,
                'size': region.size
            }
        return result
    
    def process_frame(self, camera_id: str, frame: np.ndarray, 
                     detections: List, frame_id: int = 0,
                     annotate: bool = True) -> ToolDetectionResult:
        """
        处理单帧检测结果
        
        Args:
            camera_id: 摄像头ID
            frame: 当前帧
            detections: 检测结果列表
            frame_id: 帧ID
            annotate: 是否在 frame 上绘制区域/连接线。WS 推流链路会自行绘制更丰富的
                      彩色叠加，传 False 可避免重复绘制（旧行为：在此画黑框后又被 handler 重画）。
            
        Returns:
            ToolDetectionResult
        """
        state = self.get_state(camera_id)
        
        with state.lock:
            # 绘制区域标记（annotate=False 时跳过：调用方自行绘制，避免重复绘制）
            if annotate:
                self._draw_regions(frame, state)
            
            # 获取当前帧检测到的工具
            detected_labels = [d.class_name for d in detections]
            
            # 计算哪些工具在区域内
            in_region = self._check_in_region(detections, state, frame, annotate=annotate)
            
            # 更新记忆帧
            self._update_memory(state, detected_labels, in_region)
            
            # 计算未归还工具
            unreturned = self._get_unreturned(state, in_region)
            
            # 更新超时计时器
            timeout = self._update_timeout(state, unreturned)
            
            state.unreturned_tools = unreturned
            state.timeout_tools = timeout
            
            # 发送告警：工具在区域内就响
            self._send_in_region_alarm(state, in_region)
            
            return ToolDetectionResult(
                timestamp=datetime.now(),
                frame_id=frame_id,
                unreturned_tools=unreturned,
                timeout_tools=timeout,
                all_detected=detected_labels,
                in_region=in_region
            )
    
    def _draw_regions(self, frame: np.ndarray, state: ToolDetectionState):
        """绘制工具区域标记——以bbox中心画正方形，边长=bbox较大边"""
        for label, region in state.regions.items():
            x1, y1, x2, y2 = map(int, region.box)
            center_x = (x1 + x2) // 2
            center_y = (y1 + y2) // 2
            half = max(x2 - x1, y2 - y1) // 2
            
            cv2.rectangle(frame, 
                         (center_x - half, center_y - half),
                         (center_x + half, center_y + half),
                         (0, 0, 0), 2)
            cv2.putText(frame, label, (center_x - half, center_y - half - 10),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 2)
            
            # 绘制区域中心点
            cv2.circle(frame, (center_x, center_y), 5, (0, 0, 255), -1)
    
    def _check_in_region(self, detections: List, state: ToolDetectionState, 
                        frame: np.ndarray, annotate: bool = True) -> List[str]:
        """检查检测到的工具是否在区域内（基于IoU或中心距离判定）"""
        in_region = []
        
        for det in detections:
            label = det.class_name
            if label not in state.regions:
                continue
                
            # 检测框
            x1, y1, x2, y2 = det.bbox
            det_center_x = (x1 + x2) / 2
            det_center_y = (y1 + y2) / 2
            
            # 区域框
            region = state.regions[label]
            rx1, ry1, rx2, ry2 = region.box
            
            # 方法1：检测框中心是否在区域框内（最严格的判定）
            center_in_box = (rx1 <= det_center_x <= rx2 and ry1 <= det_center_y <= ry2)
            
            # 方法2：IoU > 阈值（更宽松的判定）
            inter_x1 = max(x1, rx1)
            inter_y1 = max(y1, ry1)
            inter_x2 = min(x2, rx2)
            inter_y2 = min(y2, ry2)
            inter_area = max(0, inter_x2 - inter_x1) * max(0, inter_y2 - inter_y1)
            det_area = (x2 - x1) * (y2 - y1)
            iou = inter_area / det_area if det_area > 0 else 0
            
            # 判定：中心在区域内 或 IoU > 0.3（30%重叠即认为在区域内）
            is_in = center_in_box or (iou > 0.3)
            
            if is_in:
                in_region.append(label)
            
            # 绘制连接线（annotate=False 时跳过，交给调用方统一绘制）
            if annotate:
                region_center_x = (rx1 + rx2) / 2
                region_center_y = (ry1 + ry2) / 2
                if self.config.link_mode == 1:
                    cv2.line(frame, (int(region_center_x), int(region_center_y)),
                            (int(det_center_x), int(det_center_y)), (0, 0, 255), 2)
                elif self.config.link_mode == 2 and not is_in:
                    cv2.line(frame, (int(region_center_x), int(region_center_y)),
                            (int(det_center_x), int(det_center_y)), (0, 0, 255), 2)
        
        return in_region
    
    def _update_memory(self, state: ToolDetectionState, 
                      detected_labels: List[str], in_region: List[str]):
        """更新记忆帧"""
        # 更新所有工具记忆
        if not state.memory_all:
            for label in detected_labels:
                state.memory_all[label] = -self.config.short_memory_frames
        else:
            # 增加计数
            for label in state.memory_all:
                if state.memory_all[label] >= 0:
                    state.memory_all[label] += 1
            
            # 更新当前检测到的
            for label in detected_labels:
                if label in state.memory_all:
                    if state.memory_all[label] >= 0:
                        state.memory_all[label] = 0
                    else:
                        state.memory_all[label] += 1
                else:
                    state.memory_all[label] = -self.config.short_memory_frames
        
        # 更新区域内工具记忆
        if not state.memory_in_region:
            for label in in_region:
                state.memory_in_region[label] = -self.config.short_memory_frames
        else:
            for label in state.memory_in_region:
                if state.memory_in_region[label] >= 0:
                    state.memory_in_region[label] += 1
            
            for label in in_region:
                if label in state.memory_in_region:
                    if state.memory_in_region[label] >= 0:
                        state.memory_in_region[label] = 0
                    else:
                        state.memory_in_region[label] += 1
                else:
                    state.memory_in_region[label] = -self.config.short_memory_frames
    
    def _get_unreturned(self, state: ToolDetectionState, in_region: List[str]) -> List[str]:
        """获取未归还工具列表"""
        # 清理过期的记忆
        for label in list(state.memory_in_region.keys()):
            if state.memory_in_region[label] > self.config.short_memory_frames:
                if state.memory_in_region[label] > self.config.max_memory_frames:
                    state.memory_in_region[label] = -self.config.short_memory_frames
        
        # 获取稳定在区域内的工具
        stable_in_region = []
        for label, count in state.memory_in_region.items():
            if 0 <= count <= self.config.short_memory_frames:
                stable_in_region.append(label)
        
        # 未归还 = 标记区域中不在区域内的工具
        unreturned = []
        for label in state.regions:
            if label not in stable_in_region:
                unreturned.append(label)
        
        return unreturned
    
    def _update_timeout(self, state: ToolDetectionState, unreturned: List[str]) -> List[str]:
        """更新超时计时器并返回超时工具"""
        current_time = time.time()
        
        # 初始化新出现的未归还工具计时器
        for label in unreturned:
            if label not in state.timeout_timer:
                state.timeout_timer[label] = current_time
        
        # 重置已归还工具的计时器
        for label in list(state.timeout_timer.keys()):
            if label not in unreturned:
                state.timeout_timer[label] = 0
        
        # 检查超时
        timeout = []
        for label, start_time in state.timeout_timer.items():
            if start_time > 0:
                elapsed = current_time - start_time
                if elapsed > self.config.timeout_seconds:
                    timeout.append(label)
        
        return timeout
        
    def _send_in_region_alarm(self, state: ToolDetectionState, in_region_tools: List[str]):
        """工具归位信号: 每周期把"是否有工具在区域内"电平喂入 PLC 信号控制器(D682)。
        归位(在区域)=1 触发报警, 离开=0 停报; 防抖/读回校验/对账补写全在控制器内完成。
        与危险物品信号(fire/smoking)完全解耦, 各自独立状态机。"""
        try:
            from .plc_service_auto import plc_service
            
            # 使用布尔状态：是否有工具在区域内
            has_tools_in_region = len(in_region_tools) > 0
            plc_service.update_signal('tool_back', has_tools_in_region)
            
            # 更新alarmed_tools为当前在区域内的工具（保持状态同步）
            state.alarmed_tools = set(in_region_tools) if has_tools_in_region else set()
                        
        except Exception as e:
            print(f"[ToolDetection] 工具归位信号喂入异常: {e}")

        
    def _clear_timeout_alarm(self, state: ToolDetectionState, tool: str):
        """清除超时告警状态 (PLC D682 由 _send_in_region_alarm 周期电平驱动, 无需单独停发)"""
        state.alarmed_tools.discard(tool)
        print(f"[ToolDetection] 已清除超时告警状态: {tool}")
    
    def clear_memory(self, camera_id: str, mem_type: str = 'all'):
        """清除记忆状态
            
        mem_type='all' 时清除所有状态（包括区域配置），
        避免残留区域导致工具被误报为“未归位”。
        """
        state = self.get_state(camera_id)
        with state.lock:
            if mem_type in ['all', 'memory_all']:
                state.memory_all = {}
            if mem_type in ['all', 'memory_in_region']:
                state.memory_in_region = {}
            if mem_type in ['all', 'timeout']:
                state.timeout_timer = {}
            if mem_type in ['all', 'alarmed']:
                # 清除所有告警
                for tool in list(state.alarmed_tools):
                    self._clear_timeout_alarm(state, tool)
            if mem_type in ['all', 'lists']:
                state.unreturned_tools = []
                state.timeout_tools = []
            if mem_type in ['all', 'regions']:
                # 清除区域配置（内存 + 磁盘文件）
                state.regions = {}
    
    def draw_tool_detection(self, frame: np.ndarray, result: ToolDetectionResult) -> np.ndarray:
        """在图像上绘制工具检测结果"""
        # 绘制未归还工具信息
        if result.unreturned_tools:
            text = f"Unreturned: {', '.join(result.unreturned_tools)}"
            cv2.putText(frame, text, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
        
        # 绘制超时工具信息
        if result.timeout_tools:
            text = f"Timeout: {', '.join(result.timeout_tools)}"
            cv2.putText(frame, text, (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
        
        return frame


# 全局服务实例
_tool_detection_service = None


def get_tool_detection_service() -> ToolDetectionService:
    """获取全局工具检测服务实例"""
    global _tool_detection_service
    if _tool_detection_service is None:
        _tool_detection_service = ToolDetectionService()
    return _tool_detection_service
