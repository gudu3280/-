"""摄像头管理服务"""
import os
# RTSP 走 TCP：2K 主码流在 UDP 下易丢包，导致 FFmpeg 解码卡死、采集线程停摆（画面永久冻结、
# frame_count 不再推进）。必须在创建任何 VideoCapture 之前设置——FFmpeg 后端在构造时读取此环境变量。
os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")
import cv2
import asyncio
import time
import uuid
from typing import Dict, Optional, Callable, Tuple
from datetime import datetime
import threading
import numpy as np

from ..config import CAMERA_TIMEOUT, FRAME_SKIP
from ..models.schemas import CameraStatus, CameraInfo
from ..database import SessionLocal, CameraConfig


class CameraManager:
    """摄像头管理器"""
    
    def __init__(self):
        self.cameras: Dict[str, CameraInfo] = {}
        self.video_captures: Dict[str, cv2.VideoCapture] = {}
        self.capture_threads: Dict[str, threading.Thread] = {}
        self.frame_buffers: Dict[str, np.ndarray] = {}
        self.frame_locks: Dict[str, threading.Lock] = {}
        self.running_flags: Dict[str, bool] = {}
        self.frame_counts: Dict[str, int] = {}
        self.last_frame_time: Dict[str, float] = {}  # 每摄像头最近一次成功取帧时间戳(健康检查用)
    
    def connect(self, rtsp_url: str, name: str = "默认摄像头") -> CameraInfo:
        """
        连接摄像头
        
        Args:
            rtsp_url: RTSP流地址
            name: 摄像头名称
            
        Returns:
            摄像头信息
        """
        camera_id = str(uuid.uuid4())[:8]
        
        # 创建摄像头信息
        camera_info = CameraInfo(
            id=camera_id,
            name=name,
            rtsp_url=rtsp_url,
            status=CameraStatus.CONNECTING
        )
        
        self.cameras[camera_id] = camera_info
        
        try:
            # 创建VideoCapture（统一走 _open_capture：RTSP over TCP + 低缓冲 + 打开超时）
            cap = self._open_capture(rtsp_url)
            
            if not cap.isOpened():
                camera_info.status = CameraStatus.ERROR
                raise Exception(f"无法打开摄像头: {rtsp_url}")
            
            self.video_captures[camera_id] = cap
            self.frame_locks[camera_id] = threading.Lock()
            self.frame_counts[camera_id] = 0
            self.last_frame_time[camera_id] = time.time()
            
            # 启动捕获线程
            self.running_flags[camera_id] = True
            thread = threading.Thread(target=self._capture_loop, args=(camera_id,))
            thread.daemon = True
            thread.start()
            self.capture_threads[camera_id] = thread
            
            camera_info.status = CameraStatus.CONNECTED
            camera_info.connected_at = datetime.now()
            
            # 保存摄像头配置到数据库
            self._save_camera_config(camera_id, name, rtsp_url)
            
            print(f"[CameraManager] 摄像头连接成功: {camera_id} - {name}")
            
        except Exception as e:
            camera_info.status = CameraStatus.ERROR
            print(f"[CameraManager] 连接失败: {e}")
            raise
        
        return camera_info
    
    def _save_camera_config(self, camera_id: str, name: str, rtsp_url: str):
        """保存摄像头配置到数据库"""
        try:
            with SessionLocal() as db:
                config = CameraConfig(
                    camera_id=camera_id,
                    name=name,
                    rtsp_url=rtsp_url,
                    auto_connect=True,
                    created_at=datetime.now(),
                    last_connected=datetime.now()
                )
                db.add(config)
                db.commit()
            print(f"[CameraManager] 已保存摄像头配置: {camera_id}")
        except Exception as e:
            print(f"[CameraManager] 保存配置失败: {e}")
    
    def load_saved_cameras(self):
        """加载已保存的摄像头配置并自动连接"""
        try:
            with SessionLocal() as db:
                configs = db.query(CameraConfig).filter(CameraConfig.auto_connect == True).all()
            
            print(f"[CameraManager] 发现 {len(configs)} 个已保存的摄像头配置")
            
            for config in configs:
                try:
                    print(f"[CameraManager] 正在自动连接: {config.name} ({config.rtsp_url})")
                    self._connect_with_id(config.camera_id, config.name, config.rtsp_url)
                except Exception as e:
                    print(f"[CameraManager] 自动连接失败: {config.name} - {e}")
        except Exception as e:
            print(f"[CameraManager] 加载配置失败: {e}")
    
    def _connect_with_id(self, camera_id: str, name: str, rtsp_url: str) -> CameraInfo:
        """使用指定ID连接摄像头"""
        # 创建摄像头信息
        camera_info = CameraInfo(
            id=camera_id,
            name=name,
            rtsp_url=rtsp_url,
            status=CameraStatus.CONNECTING
        )
        
        self.cameras[camera_id] = camera_info
        
        # 创建VideoCapture（统一走 _open_capture）
        cap = self._open_capture(rtsp_url)
        
        if not cap.isOpened():
            camera_info.status = CameraStatus.ERROR
            raise Exception(f"无法打开摄像头: {rtsp_url}")
        
        self.video_captures[camera_id] = cap
        self.frame_locks[camera_id] = threading.Lock()
        self.frame_counts[camera_id] = 0
        self.last_frame_time[camera_id] = time.time()
        
        # 启动捕获线程
        self.running_flags[camera_id] = True
        thread = threading.Thread(target=self._capture_loop, args=(camera_id,))
        thread.daemon = True
        thread.start()
        self.capture_threads[camera_id] = thread
        
        camera_info.status = CameraStatus.CONNECTED
        camera_info.connected_at = datetime.now()
        
        print(f"[CameraManager] 摄像头自动连接成功: {camera_id} - {name}")
        
        return camera_info
    
    def _open_capture(self, rtsp_url: str) -> cv2.VideoCapture:
        """创建并配置 VideoCapture（低延迟/抗断流）。
        RTSP 已通过模块级环境变量强制走 TCP；此处再压低缓冲并设置打开超时。
        """
        cap = cv2.VideoCapture(rtsp_url, cv2.CAP_FFMPEG)
        try:
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)          # 只保留最新帧，降低端到端延迟
            cap.set(cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 8000)  # 打开超时，避免连不上时无限阻塞
        except Exception:
            pass
        return cap

    def _capture_loop(self, camera_id: str):
        """捕获循环（带断流自恢复）。

        旧实现：cap.read() 一旦持续返回 False（RTSP 断流/丢包）就 break 退出线程，
        frame_count 永久冻结，WS 推流因“帧号未变”而一帧不发（画面死冻），
        同时上层循环仍对 2K 帧不断做 11MB 拷贝而空转 CPU。

        新实现：连续读帧失败达阈值则释放并重新打开流（指数退避）；失败时短暂 sleep
        避免空转打满 CPU；记录 last_frame_time 供健康检查；断流时置 CONNECTING，恢复后置 CONNECTED。
        """
        info = self.cameras.get(camera_id)
        rtsp_url = info.rtsp_url if info is not None else None
        lock = self.frame_locks.get(camera_id) or threading.Lock()
        self.frame_locks[camera_id] = lock

        consecutive_fail = 0
        reopen_attempts = 0
        MAX_FAIL = 15  # 连续15帧失败(约1s@15fps)判定断流

        while self.running_flags.get(camera_id, False):
            cap = self.video_captures.get(camera_id)
            if cap is None:
                # 无可用 capture：尝试重开
                if rtsp_url:
                    try:
                        new_cap = self._open_capture(rtsp_url)
                        if new_cap.isOpened():
                            self.video_captures[camera_id] = new_cap
                            consecutive_fail = 0
                            reopen_attempts = 0
                            if info is not None:
                                info.status = CameraStatus.CONNECTED
                            print(f"[CameraManager] 流重开成功: {camera_id}")
                            continue
                        new_cap.release()
                    except Exception as e:
                        print(f"[CameraManager] 流重开异常: {camera_id} - {e}")
                reopen_attempts += 1
                if info is not None and info.status == CameraStatus.CONNECTED:
                    info.status = CameraStatus.CONNECTING
                time.sleep(min(5.0, 0.5 * reopen_attempts))
                continue

            try:
                ret, frame = cap.read()
            except Exception as e:
                print(f"[CameraManager] 捕获异常: {camera_id} - {e}")
                ret, frame = False, None

            if ret and frame is not None:
                consecutive_fail = 0
                reopen_attempts = 0
                with lock:
                    self.frame_buffers[camera_id] = frame
                    self.frame_counts[camera_id] = self.frame_counts.get(camera_id, 0) + 1
                    self.last_frame_time[camera_id] = time.time()
                if info is not None and info.status != CameraStatus.CONNECTED:
                    info.status = CameraStatus.CONNECTED
                    print(f"[CameraManager] 流已恢复: {camera_id}")
            else:
                consecutive_fail += 1
                time.sleep(0.02)  # 读失败短暂休眠，避免空转打满 CPU
                if consecutive_fail >= MAX_FAIL:
                    print(f"[CameraManager] 检测到断流(连续{consecutive_fail}帧失败)，释放并重开: {camera_id}")
                    try:
                        cap.release()
                    except Exception:
                        pass
                    self.video_captures[camera_id] = None
                    consecutive_fail = 0
                    reopen_attempts += 1
                    if info is not None:
                        info.status = CameraStatus.CONNECTING
                    time.sleep(min(5.0, 0.5 * reopen_attempts))

        print(f"[CameraManager] 捕获线程结束: {camera_id}")
    
    def get_frame(self, camera_id: str) -> Optional[np.ndarray]:
        """
        获取最新帧
        
        Args:
            camera_id: 摄像头ID
            
        Returns:
            图像帧，如果不可用则返回None
        """
        if camera_id not in self.frame_locks:
            return None
        
        with self.frame_locks[camera_id]:
            frame = self.frame_buffers.get(camera_id)
            if frame is not None:
                return frame.copy()
        return None
    
    def get_frame_count(self, camera_id: str) -> int:
        """获取帧计数"""
        return self.frame_counts.get(camera_id, 0)

    def get_frame_if_new(self, camera_id: str, last_count: int) -> Tuple[Optional[np.ndarray], int]:
        """仅当帧号前进时才拷贝并返回新帧。

        避免推流循环在空闲轮询（帧未更新）时对 2K 帧做无谓的 ~11MB 拷贝。
        返回 (frame_or_None, current_count)；frame 为 None 表示无新帧。
        """
        cur = self.frame_counts.get(camera_id, 0)
        if cur == last_count:
            return None, cur
        lock = self.frame_locks.get(camera_id)
        if lock is None:
            return None, cur
        with lock:
            frame = self.frame_buffers.get(camera_id)
            if frame is not None:
                return frame.copy(), cur
        return None, cur

    def get_last_frame_time(self, camera_id: str) -> float:
        """返回最近一次成功取帧的时间戳（无记录返回0）"""
        return self.last_frame_time.get(camera_id, 0.0)

    def is_stream_healthy(self, camera_id: str, max_age: float = 3.0) -> bool:
        """采集流是否健康：最近 max_age 秒内有新帧。供上层判断是否卡死/重连中。"""
        t = self.last_frame_time.get(camera_id, 0.0)
        if t <= 0:
            return False
        return (time.time() - t) <= max_age
    
    def disconnect(self, camera_id: str) -> bool:
        """
        断开摄像头连接
        
        Args:
            camera_id: 摄像头ID
            
        Returns:
            是否成功断开
        """
        if camera_id not in self.cameras:
            return False
        
        # 停止捕获线程
        if camera_id in self.running_flags:
            self.running_flags[camera_id] = False
        
        # 等待线程结束
        if camera_id in self.capture_threads:
            self.capture_threads[camera_id].join(timeout=2)
        
        # 释放VideoCapture
        if camera_id in self.video_captures:
            self.video_captures[camera_id].release()
        
        # 清理资源
        self.cameras[camera_id].status = CameraStatus.DISCONNECTED
        self.video_captures.pop(camera_id, None)
        self.capture_threads.pop(camera_id, None)
        self.frame_buffers.pop(camera_id, None)
        self.frame_locks.pop(camera_id, None)
        self.frame_counts.pop(camera_id, None)
        self.last_frame_time.pop(camera_id, None)
        self.running_flags.pop(camera_id, None)
        
        print(f"[CameraManager] 摄像头已断开: {camera_id}")
        return True
    
    def delete(self, camera_id: str) -> bool:
        """
        删除摄像头（断开连接并从列表和数据库中移除）
        
        Args:
            camera_id: 摄像头ID
            
        Returns:
            是否成功删除
        """
        if camera_id not in self.cameras:
            return False
        
        # 先断开连接
        self.disconnect(camera_id)
        
        # 从列表中移除
        del self.cameras[camera_id]
        
        # 从数据库中删除
        try:
            with SessionLocal() as db:
                config = db.query(CameraConfig).filter(CameraConfig.camera_id == camera_id).first()
                if config:
                    db.delete(config)
                    db.commit()
                    print(f"[CameraManager] 已从数据库删除摄像头配置: {camera_id}")
        except Exception as e:
            print(f"[CameraManager] 删除数据库配置失败: {e}")
        
        print(f"[CameraManager] 摄像头已删除: {camera_id}")
        return True
    
    def get_camera_info(self, camera_id: str) -> Optional[CameraInfo]:
        """获取摄像头信息"""
        return self.cameras.get(camera_id)
    
    def get_all_cameras(self) -> Dict[str, CameraInfo]:
        """获取所有摄像头"""
        return self.cameras
    
    def disconnect_all(self):
        """断开所有摄像头"""
        for camera_id in list(self.cameras.keys()):
            self.disconnect(camera_id)


# 全局摄像头管理器实例
_camera_manager: Optional[CameraManager] = None


def get_camera_manager() -> CameraManager:
    """获取全局摄像头管理器实例"""
    global _camera_manager
    if _camera_manager is None:
        _camera_manager = CameraManager()
    return _camera_manager
