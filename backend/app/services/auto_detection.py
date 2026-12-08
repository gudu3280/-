"""开机无头检测服务：无需前端/手机连接检测流，后端自行持续推理、落库统计、触发报警"""
import threading
import time

from ..config import FRAME_SKIP, TEMPORAL_SMOOTHING_FRAMES, AUTO_DETECT_ENABLED
from .runtime_thresholds import get_class_thresholds
from ..database import SessionLocal
from .camera_manager import get_camera_manager
from .detector import get_detector
from .alarm_service import get_alarm_service
from .plc_service_auto import plc_service
from .statistics_service import statistics_service

_started = False
# camera_id -> 无头检测线程
_running = {}


class _Smoother:
    """时序平滑：连续N帧检出才确认，危险类别立即确认（与检测流逻辑一致）"""

    def __init__(self):
        self.history = {}

    def apply(self, raw):
        current = set(d.class_name for d in raw)
        new_history = {}
        for det in raw:
            new_history[det.class_name] = self.history.get(det.class_name, 0) + 1
        for cls, cnt in self.history.items():
            if cls not in current and cnt > 1:
                new_history[cls] = cnt - 1
        self.history = new_history
        return [d for d in raw
                if self.history.get(d.class_name, 0) >= TEMPORAL_SMOOTHING_FRAMES or d.is_danger]


def _loop(camera_id):
    manager = get_camera_manager()
    detector = get_detector()
    alarm_service = get_alarm_service()
    smoother = _Smoother()
    frame_idx = 0
    no_frame = 0
    while True:
        # 摄像头已被移除则退出线程
        if manager.get_camera_info(camera_id) is None:
            print(f"[AutoDetect] 摄像头已移除，退出无头检测: {camera_id}")
            return
        # 有人通过WebSocket观看该路检测时让位，避免重复推理与重复统计
        from ..routers.detection import _active_detection_streams
        if camera_id in _active_detection_streams:
            time.sleep(2)
            smoother = _Smoother()
            continue
        frame = manager.get_frame(camera_id)
        if frame is None:
            no_frame += 1
            # 无帧也喂空电平: fire/smoking 尽快回落(不等看门狗超时), 根治断流期间信号卡死
            plc_service.update_from_detections([])
            time.sleep(1 if no_frame > 5 else 0.05)
            continue
        no_frame = 0
        frame_idx += 1
        if frame_idx % FRAME_SKIP != 0:
            time.sleep(0.03)
            continue
        try:
            # get_frame 已返回副本，无需再 copy（省一次大帧内存拷贝）
            # 阈值走运行时存储(前端"保存为全局阈值"可在线调, 重启不丢)
            result = detector.detect(frame, frame_idx, get_class_thresholds())
            smoothed = smoother.apply(result.detections)
            # PLC 信号控制器: 每周期喂火灾/吸烟电平(防抖+读回+对账在控制器内), 无危险连续2周期即自动发0
            plc_service.update_from_detections(smoothed)
            if smoothed:
                try:
                    with SessionLocal() as db:
                        statistics_service.save_detections_batch(
                            db, [d.model_dump() for d in smoothed], camera_id)
                except Exception as e:
                    print(f"[AutoDetect] 保存统计失败: {e}")
                for det in smoothed:
                    if det.is_danger:
                        alarm_service.trigger_alarm(det, camera_id)
        except Exception as e:
            print(f"[AutoDetect] 推理异常: {e}")
        time.sleep(0.03)


def _supervisor():
    """监督线程：为每个已连接摄像头保证有一个无头检测线程"""
    manager = get_camera_manager()
    while True:
        cameras = manager.get_all_cameras()
        for cid, info in cameras.items():
            if info.status == "connected" and cid not in _running:
                t = threading.Thread(target=_loop, args=(cid,), daemon=True,
                                     name=f"autodet-{cid[:8]}")
                _running[cid] = t
                t.start()
                print(f"[AutoDetect] 已启动无头检测: {cid}")
        for cid in list(_running.keys()):
            if cid not in cameras:
                _running.pop(cid, None)
        time.sleep(15)


def start_auto_detection():
    global _started
    if not AUTO_DETECT_ENABLED or _started:
        return
    _started = True
    threading.Thread(target=_supervisor, daemon=True, name="autodet-supervisor").start()
    print("[AutoDetect] 开机无头检测监督线程已启动")
