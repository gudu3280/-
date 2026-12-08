"""Pydantic数据模型"""
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
from datetime import datetime
from enum import Enum


class AlarmLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class DetectionResult(BaseModel):
    """单个检测结果"""
    class_id: int
    class_name: str
    class_name_zh: str
    confidence: float
    bbox: List[float]  # [x1, y1, x2, y2]
    is_danger: bool


class FrameDetectionResult(BaseModel):
    """单帧检测结果"""
    timestamp: datetime
    frame_id: int
    detections: List[DetectionResult]
    has_danger: bool
    danger_types: List[str]


class CameraStatus(str, Enum):
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    ERROR = "error"


class CameraInfo(BaseModel):
    """摄像头信息"""
    id: str
    name: str
    rtsp_url: str
    status: CameraStatus
    connected_at: Optional[datetime] = None


class CameraConnectRequest(BaseModel):
    """摄像头连接请求"""
    rtsp_url: str
    name: Optional[str] = "默认摄像头"


class AlarmRecord(BaseModel):
    """报警记录"""
    id: str
    timestamp: datetime
    class_name: str
    class_name_zh: str
    confidence: float
    alarm_level: AlarmLevel
    camera_id: str
    image_path: Optional[str] = None


class AlarmHistoryResponse(BaseModel):
    """报警历史响应"""
    total: int
    records: List[AlarmRecord]


class DetectionStartRequest(BaseModel):
    """开始检测请求"""
    camera_id: str
    enable_alarm: bool = True


class DetectionStatus(BaseModel):
    """检测状态"""
    camera_id: str
    is_detecting: bool
    detection_count: int
    alarm_count: int
    started_at: Optional[datetime] = None


class Statistics(BaseModel):
    """统计数据"""
    total_persons: int
    online_devices: int
    total_devices: int
    offline_devices: int


# ==================== 工具归位检测相关模型 ====================

class ToolRegion(BaseModel):
    """工具区域定义"""
    label: str  # 工具标签/名称
    box: List[float]  # [x1, y1, x2, y2] 区域边界框
    confidence: float = 1.0  # 标记时的置信度
    size: Optional[List[int]] = None  # [height, width, channels] 图像尺寸


class ToolRegionMarkRequest(BaseModel):
    """标记工具区域请求"""
    camera_id: str


class ToolRegionMarkResponse(BaseModel):
    """标记工具区域响应"""
    status: str
    regions: List[str]  # 标记的工具名称列表
    count: int


class ToolDetectionConfig(BaseModel):
    """工具检测配置"""
    confidence: float = 0.3  # 检测置信度
    scale: float = 1.0  # 区域缩放倍数
    link_mode: int = 0  # 0:不连接 1:连接 2:连接框外
    timeout_seconds: int = 15  # 超时时间(秒)
    short_memory_frames: int = 5  # 短期记忆帧
    max_memory_frames: int = 100  # 最大记忆帧
    width_ratio: float = 0.0  # 区宽比


class ToolDetectionStatus(BaseModel):
    """工具检测状态"""
    camera_id: str
    is_detecting: bool
    unreturned_tools: List[str] = []  # 未归还工具
    timeout_tools: List[str] = []  # 超时工具
    regions_count: int = 0
    regions: List[str] = []


class ToolDetectionResult(BaseModel):
    """工具检测结果"""
    timestamp: datetime
    frame_id: int
    unreturned_tools: List[str]  # 未归还工具
    timeout_tools: List[str]  # 超时工具
    all_detected: List[str]  # 所有检测到的工具
    in_region: List[str]  # 在区域内的工具
