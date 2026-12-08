"""报警服务"""
import os
import json
import uuid
import threading
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Dict, Callable
import logging

from ..config import ALARM_LOG_PATH, DANGER_CLASSES
from ..models.schemas import AlarmRecord, AlarmLevel, DetectionResult


class AlarmService:
    """报警服务"""
    
    def __init__(self):
        self.alarm_history: List[AlarmRecord] = []
        self.alarm_callbacks: List[Callable] = []
        self.sound_enabled = True
        self.log_enabled = True
        
        # 确保日志目录存在
        ALARM_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        
        # 配置日志
        self.logger = logging.getLogger("alarm")
        self.logger.setLevel(logging.INFO)
        
        # 文件处理器
        file_handler = logging.FileHandler(ALARM_LOG_PATH, encoding='utf-8')
        file_handler.setFormatter(logging.Formatter(
            '%(asctime)s - %(levelname)s - %(message)s'
        ))
        self.logger.addHandler(file_handler)
        
        # 报警冷却时间（秒）- 避免每帧都触发声光/落库
        self.cooldown_time = 2.0
        self.last_alarm_time: Dict[str, datetime] = {}
        
        # 报警计数
        self.alarm_count = 0
        # 注: PLC 寄存器写入已改由 plc_service_auto 信号控制器按检测周期电平驱动
        # (防抖+读回校验+周期对账), 本服务不再事件式写 PLC, 也无超时停报检查器
    
    def register_callback(self, callback: Callable):
        """注册报警回调函数"""
        self.alarm_callbacks.append(callback)
    
    def trigger_alarm(self, detection: DetectionResult, camera_id: str, 
                     frame_path: str = None) -> AlarmRecord:
        """
        触发报警
        
        Args:
            detection: 检测结果
            camera_id: 摄像头ID
            frame_path: 截图路径
            
        Returns:
            报警记录
        """
        # 检查冷却时间
        alarm_key = f"{camera_id}_{detection.class_name}"
        now = datetime.now()
        
        if alarm_key in self.last_alarm_time:
            elapsed = (now - self.last_alarm_time[alarm_key]).total_seconds()
            if elapsed < self.cooldown_time:
                return None  # 冷却中，不触发报警
        
        self.last_alarm_time[alarm_key] = now
        
        # 确定报警级别
        alarm_level = self._get_alarm_level(detection.class_name)
        
        # 创建报警记录
        alarm_record = AlarmRecord(
            id=str(uuid.uuid4())[:8],
            timestamp=now,
            class_name=detection.class_name,
            class_name_zh=detection.class_name_zh,
            confidence=detection.confidence,
            alarm_level=alarm_level,
            camera_id=camera_id,
            image_path=frame_path
        )
        
        # 添加到历史（限制最大长度，防止内存泄漏）
        self.alarm_history.append(alarm_record)
        if len(self.alarm_history) > 1000:
            self.alarm_history = self.alarm_history[-500:]
        self.alarm_count += 1
        
        # 日志记录
        if self.log_enabled:
            self._log_alarm(alarm_record)
        
        # 声音报警（在后台线程中执行）
        if self.sound_enabled:
            self._play_alarm_sound(alarm_record)
        
        # 触发回调（在后台线程中执行，避免阻塞推理线程）
        for callback in self.alarm_callbacks:
            threading.Thread(target=self._safe_callback, args=(callback, alarm_record), daemon=True).start()
        
        print(f"[AlarmService] 报警触发: {alarm_record.class_name_zh} - {alarm_record.alarm_level}")
        
        return alarm_record
    
    def _safe_callback(self, callback: Callable, alarm: AlarmRecord):
        """安全地执行回调"""
        try:
            callback(alarm)
        except Exception as e:
            print(f"[AlarmService] 回调执行错误: {e}")
    
    def _get_alarm_level(self, class_name: str) -> AlarmLevel:
        """根据类别确定报警级别"""
        # 火焰、跌倒、烟雾为高级别（火灾与人身伤害）
        # 注: YOLO26s 类名为 fall（旧 yolov13n 为 fallen）
        if class_name in ['flame', 'fall', 'smoke']:
            return AlarmLevel.HIGH
        # 吸烟为中级别
        elif class_name == 'smoking':
            return AlarmLevel.MEDIUM
        # 其他为低级别
        else:
            return AlarmLevel.LOW
    
    def _log_alarm(self, alarm: AlarmRecord):
        """记录报警日志"""
        log_message = (
            f"ALARM - ID: {alarm.id}, "
            f"Type: {alarm.class_name_zh}, "
            f"Level: {alarm.alarm_level.value}, "
            f"Camera: {alarm.camera_id}, "
            f"Confidence: {alarm.confidence:.2f}"
        )
        self.logger.warning(log_message)
    
    def _play_alarm_sound(self, alarm: AlarmRecord):
        """播放报警声音"""
        # 在后台线程中播放声音，避免阻塞
        thread = threading.Thread(target=self._play_sound_sync, args=(alarm,))
        thread.daemon = True
        thread.start()
    
    def _play_sound_sync(self, alarm: AlarmRecord):
        """同步播放声音"""
        try:
            # Windows系统使用winsound
            import winsound
            # 根据报警级别选择不同的声音
            if alarm.alarm_level == AlarmLevel.HIGH:
                # 高级别：连续3次急促提示音
                for _ in range(3):
                    winsound.Beep(1500, 200)
            elif alarm.alarm_level == AlarmLevel.MEDIUM:
                # 中级别：2次中等提示音
                for _ in range(2):
                    winsound.Beep(1000, 300)
            else:
                # 低级别：1次提示音
                winsound.Beep(800, 400)
        except ImportError:
            # 非Windows系统，打印提示
            print(f"[AlarmService] 声音报警: {alarm.class_name_zh}")
        except Exception as e:
            print(f"[AlarmService] 播放声音失败: {e}")
    
    def get_history(self, limit: int = 100, offset: int = 0,
                   class_name: str = None, level: AlarmLevel = None) -> List[AlarmRecord]:
        """
        获取报警历史
        
        Args:
            limit: 返回数量限制
            offset: 偏移量
            class_name: 过滤类别名称
            level: 过滤报警级别
            
        Returns:
            报警记录列表
        """
        records = self.alarm_history
        
        # 过滤
        if class_name:
            records = [r for r in records if r.class_name == class_name]
        if level:
            records = [r for r in records if r.alarm_level == level]
        
        # 排序（最新的在前）
        records = sorted(records, key=lambda x: x.timestamp, reverse=True)
        
        # 分页
        return records[offset:offset + limit]
    
    def get_alarm_count(self) -> int:
        """获取报警总数"""
        return self.alarm_count
    
    def clear_history(self):
        """清空报警历史"""
        self.alarm_history.clear()
        self.alarm_count = 0
        self.last_alarm_time.clear()
    
    def set_sound_enabled(self, enabled: bool):
        """设置声音报警开关"""
        self.sound_enabled = enabled
    
    def set_log_enabled(self, enabled: bool):
        """设置日志记录开关"""
        self.log_enabled = enabled


# 全局报警服务实例
_alarm_service: Optional[AlarmService] = None


def get_alarm_service() -> AlarmService:
    """获取全局报警服务实例"""
    global _alarm_service
    if _alarm_service is None:
        _alarm_service = AlarmService()
    return _alarm_service
