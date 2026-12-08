"""检测API路由"""
from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect, Depends, Body
from typing import Dict, Optional
import cv2
import base64
import asyncio
import json
import re
import numpy as np
import threading
import time
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor

# IO线程池：专门用于JPEG编码等IO操作
_io_executor = ThreadPoolExecutor(max_workers=3, thread_name_prefix="io")

# 推理线程池：专门用于AI模型推理（移动端上传帧检测）
_detect_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="detect")

# 发送帧最大宽度：2560×1440主码流等比缩到960×540（像素量较旧800×450 +44%），
# 配合 q72 在"可辨细节"与"隧道带宽/编码耗时"之间平衡（与 ToolDetection 的 960/q72 同配方，已验证稳定）
DISPLAY_WIDTH = 960

# 检测流发送帧率上限（公网档基线）：避免不限速狂编 JPEG+base64 打满 CPU、灌爆客户端
# 源15fps；960/q72 每帧约75KB，cap10 → 约6Mbps，压在 cloudflared 隧道稳定承载区内
# （实测 >8Mbps 域名访问会周期性冻结，且 CameraMonitor 前端无 jitter buffer 兜底）
# 局域网(IP直连)在 handler 内按 Host 切超清档(1440p原图/q80/cap10)，见 detection_stream
STREAM_MAX_FPS = 10
_STREAM_MIN_INTERVAL = 1.0 / STREAM_MAX_FPS


def _encode_frame(frame, detections, detector, jpeg_quality=72, max_width=DISPLAY_WIDTH):
    """在IO线程池中执行：绘制检测框 + 缩放 + JPEG编码 + base64"""
    if detections:
        annotated = detector.draw_detections(frame, detections)
    else:
        annotated = frame
    # 缩放到合适尺寸，平衡画质和编码耗时
    h, w = annotated.shape[:2]
    if w > max_width:
        new_w = max_width
        new_h = int(h * new_w / w)
        annotated = cv2.resize(annotated, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
    _, buffer = cv2.imencode('.jpg', annotated, [cv2.IMWRITE_JPEG_QUALITY, jpeg_quality])
    return base64.b64encode(buffer).decode('utf-8')

from ..models.schemas import (
    DetectionStartRequest, DetectionStatus, DetectionResult, 
    FrameDetectionResult
)
from ..services.camera_manager import get_camera_manager
from ..services.detector import get_detector
from ..services.alarm_service import get_alarm_service
from ..services.plc_service_auto import plc_service
from ..services.statistics_service import statistics_service
from ..database import SessionLocal
from ..config import FRAME_SKIP, TEMPORAL_SMOOTHING_FRAMES
from ..services.runtime_thresholds import (
    get_class_thresholds as get_runtime_class_thresholds,
    get_ensemble_tool_conf, set_class_thresholds, set_ensemble_tool_conf,
)

router = APIRouter(prefix="/api/detection", tags=["检测管理"])


# 检测状态存储
detection_states: Dict[str, DetectionStatus] = {}

# 活跃检测流集合，防止同一摄像头并发
_active_detection_streams: set = set()


@router.post("/start", response_model=DetectionStatus)
async def start_detection(request: DetectionStartRequest):
    """开始检测"""
    camera_id = request.camera_id
    
    # 检查摄像头是否存在
    manager = get_camera_manager()
    camera_info = manager.get_camera_info(camera_id)
    if not camera_info:
        raise HTTPException(status_code=404, detail="摄像头不存在")
    
    # 创建检测状态
    status = DetectionStatus(
        camera_id=camera_id,
        is_detecting=True,
        detection_count=0,
        alarm_count=0,
        started_at=datetime.now()
    )
    detection_states[camera_id] = status
    
    return status


@router.post("/stop/{camera_id}", response_model=DetectionStatus)
async def stop_detection(camera_id: str):
    """停止检测"""
    if camera_id not in detection_states:
        raise HTTPException(status_code=404, detail="检测任务不存在")
    
    status = detection_states[camera_id]
    status.is_detecting = False
    
    return status


@router.get("/status/{camera_id}", response_model=DetectionStatus)
async def get_detection_status(camera_id: str):
    """获取检测状态"""
    if camera_id not in detection_states:
        raise HTTPException(status_code=404, detail="检测任务不存在")
    
    return detection_states[camera_id]


@router.get("/thresholds")
async def get_thresholds():
    """获取运行时全局阈值(报警/统计/PLC 链路 + v13 补充路)"""
    return {
        "class_thresholds": {str(k): v for k, v in get_runtime_class_thresholds().items()},
        "ensemble_tool_conf": get_ensemble_tool_conf(),
    }


@router.put("/thresholds")
async def update_thresholds(payload: dict = Body(default={})):
    """更新运行时全局阈值并持久化(重启不丢)。
    body: {"class_thresholds": {"0": 0.5, ...}, "ensemble_tool_conf": 0.2} 两键均可选。"""
    result = {}
    if "class_thresholds" in payload:
        ct = payload.get("class_thresholds")
        if not isinstance(ct, dict):
            raise HTTPException(status_code=422, detail="class_thresholds 必须是字典 {class_id: 阈值}")
        result["class_thresholds"] = {str(k): v for k, v in set_class_thresholds(ct).items()}
    if "ensemble_tool_conf" in payload:
        try:
            etc = float(payload.get("ensemble_tool_conf"))
        except (TypeError, ValueError):
            raise HTTPException(status_code=422, detail="ensemble_tool_conf 必须是数字")
        result["ensemble_tool_conf"] = set_ensemble_tool_conf(etc)
    if not result:
        raise HTTPException(status_code=422, detail="未提供 class_thresholds 或 ensemble_tool_conf")
    return result


@router.websocket("/stream/{camera_id}")
async def detection_stream(websocket: WebSocket, camera_id: str, 
                          enable_alarm: bool = True):
    """WebSocket检测流 - 返回带检测框的视频流"""
    # 拒绝同一摄像头的并发检测流
    if camera_id in _active_detection_streams:
        await websocket.accept()
        print(f"[Detection] 拒绝并发连接: {camera_id} (已有活跃流)")
        await websocket.send_json({"error": "该摄像头已有活跃的检测流"})
        await websocket.close()
        return
    
    _active_detection_streams.add(camera_id)
    await websocket.accept()

    # === 画质自适应：按请求Host区分局域网/公网（同一条流，两条路各自最优）===
    # 局域网(IP直连): 2560×1440原图不缩放+q80，局域网带宽无压力；cap10fps给编码留余量(1440p编码约80ms/帧)
    # 公网(隧道域名): 960/q72/cap10，约5.1Mbps压在cloudflared 5.5Mbps承载线内，防周期性冻结(备用链路求稳)
    _host = (websocket.headers.get("host") or "").split(":")[0].lower()
    if re.match(r"^\d+\.\d+\.\d+\.\d+$", _host) or _host.startswith("localhost"):
        enc_quality, enc_width, min_interval = 80, 2560, 1.0 / 10
        print(f"[Detection] 访问路径=局域网 host={websocket.headers.get('host')}, 画质档=1440p原图/q80/cap10", flush=True)
    else:
        enc_quality, enc_width, min_interval = 72, 960, _STREAM_MIN_INTERVAL
        print(f"[Detection] 访问路径=公网 host={websocket.headers.get('host')}, 画质档=960/q72/cap10", flush=True)

    manager = get_camera_manager()
    detector = get_detector()
    alarm_service = get_alarm_service()
    
    camera_info = manager.get_camera_info(camera_id)
    if not camera_info:
        await websocket.send_json({"error": "摄像头不存在"})
        _active_detection_streams.discard(camera_id)
        await websocket.close()
        return
    
    print(f"[Detection] 开始检测流: {camera_id}")
    
    # === 共享状态：推理线程写入，发送线程读取 ===
    _lock = threading.Lock()
    _state = {
        "detections": [],
        "has_danger": False,
        "danger_types": [],
        "frame_id": 0,
    }
    _stop_infer = threading.Event()
    _class_thresholds = {}  # 可被主循环更新
    _infer_busy = threading.Event()  # 推理是否正在运行
    
    # === 时序平滑：记录每类别连续检测到的帧数 ===
    # {class_name: consecutive_count}
    _detection_history = {}
    _confirmed_detections = []  # 经过时序确认的检测结果
    
    def _apply_temporal_smoothing(raw_detections):
        """时序平滑过滤：要求连续N帧检测到才确认"""
        current_classes = set(d.class_name for d in raw_detections)
        
        # 更新计数
        new_history = {}
        for det in raw_detections:
            class_name = det.class_name
            prev_count = _detection_history.get(class_name, 0)
            new_history[class_name] = prev_count + 1
        
        # 衰减未检测到的类别
        for class_name, count in _detection_history.items():
            if class_name not in current_classes:
                if count > 1:
                    new_history[class_name] = count - 1  # 逐步衰减而非立即清零
        
        _detection_history.clear()
        _detection_history.update(new_history)
        
        # 只保留连续检测到 N 帧以上的目标
        confirmed = []
        for det in raw_detections:
            if _detection_history.get(det.class_name, 0) >= TEMPORAL_SMOOTHING_FRAMES:
                confirmed.append(det)
            elif det.is_danger:
                # 危险类别（火焰/跌倒/吸烟）不滤波，立即确认
                confirmed.append(det)
        
        return confirmed
    
    def _inference_loop():
        """后台线程：独立运行RKNN推理，结果写入共享状态"""
        local_frame_count = 0
        _no_frame_count = 0
        while not _stop_infer.is_set():
            frame = manager.get_frame(camera_id)
            if frame is None:
                _no_frame_count += 1
                # 摄像头连续不可用超过2秒（40次 x 0.05s），清除旧检测结果
                if _no_frame_count == 40:
                    with _lock:
                        _state["detections"] = []
                        _state["has_danger"] = False
                        _state["danger_types"] = []
                        _detection_history.clear()
                        _confirmed_detections.clear()
                # 无帧也喂空电平: fire/smoking 尽快回落(不等看门狗超时), 根治断流期间信号卡死
                plc_service.update_from_detections([])
                time.sleep(0.05)
                continue
            _no_frame_count = 0
            local_frame_count += 1
            if local_frame_count % FRAME_SKIP != 0:
                continue
            
            _infer_busy.set()
            try:
                with _lock:
                    thresholds = dict(_class_thresholds)
                # 如果前端未传阈值，回落到运行时全局阈值(前端可在线调并持久化)
                if not thresholds:
                    thresholds = get_runtime_class_thresholds()
                # get_frame 已返回副本，无需再 copy（省一次 1440p 大帧内存拷贝）
                result = detector.detect(frame, local_frame_count, thresholds)
                # 诊断：显示阈值和检测结果
                if local_frame_count % 30 == 0:
                    det_info = [(d.class_name_zh, round(d.confidence, 2)) for d in result.detections]
                    print(f"[Infer] thresholds={thresholds}, detections={det_info}", flush=True)
                
                # 时序平滑过滤
                smoothed = _apply_temporal_smoothing(result.detections)
                # PLC 信号控制器: 每周期喂火灾/吸烟电平, 无危险连续2周期即自动发0(与无头检测链路一致)
                plc_service.update_from_detections(smoothed)
                danger_types = list(set(d.class_name_zh for d in smoothed if d.is_danger))
                
                with _lock:
                    _state["detections"] = smoothed
                    _state["has_danger"] = len(danger_types) > 0
                    _state["danger_types"] = danger_types
                    _state["frame_id"] = local_frame_count
                
                # 保存到数据库（使用平滑后的结果）
                if smoothed:
                    try:
                        with SessionLocal() as db:
                            detections_data = [d.model_dump() for d in smoothed]
                            statistics_service.save_detections_batch(db, detections_data, camera_id)
                    except Exception as e:
                        print(f"[Detection] 保存统计数据失败: {e}")
                
                # 处理报警（使用平滑后的结果）
                if enable_alarm and danger_types:
                    for det in smoothed:
                        if det.is_danger:
                            alarm_service.trigger_alarm(det, camera_id)
            except Exception as e:
                print(f"[Detection] 推理异常: {e}")
            finally:
                _infer_busy.clear()
            # 等下一帧，避免空转浪费CPU
            time.sleep(0.03)
    
    # 启动后台推理线程
    infer_thread = threading.Thread(target=_inference_loop, daemon=True, name=f"infer-{camera_id[:8]}")
    infer_thread.start()
    print(f"[Detection] 推理线程已启动: {camera_id}")
    
    frame_count = 0
    last_send_ts = 0.0
    last_cam_count = -1     # 上次发送时的摄像头帧计数：去重用，只在有新帧时才编码发送
    idle_ms = 0             # 连续无新帧累计毫秒，超阈值则放行以触发断连清理
    loop = asyncio.get_event_loop()
    
    try:
        while True:
            # 批量读取配置消息，只保留最新一条
            latest_config = None
            for _ in range(20):
                try:
                    msg = await asyncio.wait_for(websocket.receive_text(), timeout=0.001)
                    data = json.loads(msg)
                    if data.get('type') == 'config':
                        latest_config = data
                except asyncio.TimeoutError:
                    break
                except json.JSONDecodeError:
                    continue
            if latest_config:
                new_thresholds = latest_config.get('class_thresholds', {})
                with _lock:
                    _class_thresholds.clear()
                    _class_thresholds.update({int(k): v for k, v in new_thresholds.items()})
                # 诊断：确认阈值解析结果
                parsed = {int(k): v for k, v in new_thresholds.items()}
                non_default = {k: v for k, v in parsed.items() if v != 0.5}
                if non_default:
                    print(f"[Detection] 收到阈值更新: 非默认值={non_default}, 完整dict keys={list(parsed.keys())}", flush=True)
            
            # 去重：仅当摄像头采集到新帧才发送，避免重复帧灌爆前端(降 React 重渲染/带宽/CPU)
            cam_count = manager.get_frame_count(camera_id)
            if cam_count == last_cam_count:
                idle_ms += 4
                if idle_ms < 1000:            # 1s 内无新帧：短睡轮询，不发重复帧
                    await asyncio.sleep(0.004)
                    continue
                # 超过 1s 仍无新帧：放行到 get_frame 以触发断连清理
            else:
                idle_ms = 0
            last_cam_count = cam_count

            # 获取最新帧
            frame = manager.get_frame(camera_id)
            if frame is None:
                # 摄像头不可用，清除过期的检测结果并发送空帧
                with _lock:
                    if _state["detections"]:
                        _state["detections"] = []
                        _state["has_danger"] = False
                        _state["danger_types"] = []
                await asyncio.sleep(0.05)
                continue
            
            # 读取当前检测结果（不阻塞）
            with _lock:
                dets = list(_state["detections"])
                has_danger = _state["has_danger"]
                danger_types = list(_state["danger_types"])
            
            # 调试日志（每30帧打印一次）
            if frame_count % 30 == 0:
                busy = "推理中" if _infer_busy.is_set() else "空闲"
                with _lock:
                    current_thresholds = dict(_class_thresholds)
                print(f"[Detection] 帧#{frame_count}, 检测结果:{len(dets)}, 推理状态:{busy}, 阈值:{current_thresholds}", flush=True)
            
            # 在IO线程池中编码（绘制检测框+JPEG+base64），参数按访问路径自适应
            frame_base64 = await loop.run_in_executor(
                _io_executor, _encode_frame, frame, dets, detector,
                enc_quality, enc_width
            )
            await asyncio.sleep(0)  # 让出事件循环
            
            # 发送
            await websocket.send_json({
                "type": "detection",
                "frame": frame_base64,
                "frame_id": frame_count,
                "detections": [d.model_dump() for d in dets],
                "has_danger": has_danger,
                "danger_types": danger_types,
                "timestamp": datetime.now().isoformat()
            })
            
            frame_count += 1
            # 限速到 STREAM_MAX_FPS（高帧率摄像头的安全上限；去重后实际速率由摄像头帧率决定）
            # 修正自引用误差：以“上次发送完成时刻”为基准睡满最小间隔，避免实际超过上限
            if last_send_ts > 0:
                elapsed = time.monotonic() - last_send_ts
                if elapsed < min_interval:
                    await asyncio.sleep(min_interval - elapsed)
            last_send_ts = time.monotonic()
            
    except WebSocketDisconnect:
        print(f"[Detection] 客户端断开: {camera_id}")
    except Exception as e:
        print(f"[Detection] 错误: {e}")
    finally:
        _stop_infer.set()  # 通知推理线程退出
        _active_detection_streams.discard(camera_id)
        try:
            await websocket.close()
        except:
            pass
    
    # 等待推理线程结束（最多1秒）
    infer_thread.join(timeout=1.0)


@router.websocket("/mobile/{session_id}")
async def mobile_detection_stream(websocket: WebSocket, session_id: str,
                                  enable_alarm: bool = True):
    """
    手机端WebSocket检测流 - 接收手机上传的帧并返回检测结果
    
    流程:
    1. 手机端通过WebSocket发送Base64编码的图像帧
    2. 后端解码并执行AI检测
    3. 返回检测结果（包含检测框坐标）
    4. 手机端绘制检测框并显示
    """
    await websocket.accept()
    
    detector = get_detector()
    alarm_service = get_alarm_service()
    
    print(f"[MobileDetection] 手机端连接: {session_id}")
    
    frame_count = 0
    class_thresholds = {}
    
    try:
        while True:
            # 接收手机上传的帧
            try:
                msg = await asyncio.wait_for(websocket.receive_text(), timeout=30.0)
                data = json.loads(msg)
            except asyncio.TimeoutError:
                print(f"[MobileDetection] 超时断开: {session_id}")
                break
            except json.JSONDecodeError:
                continue
            
            # 处理配置消息
            if data.get('type') == 'config':
                class_thresholds = data.get('class_thresholds', {})
                class_thresholds = {int(k): v for k, v in class_thresholds.items()}
                print(f"[MobileDetection] 更新置信度阈值: {class_thresholds}")
                continue
            
            # 处理帧数据
            if data.get('type') == 'frame':
                frame_base64 = data.get('frame')
                if not frame_base64:
                    continue
                
                try:
                    # 解码Base64图像
                    frame_bytes = base64.b64decode(frame_base64)
                    nparr = np.frombuffer(frame_bytes, np.uint8)
                    frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
                    
                    if frame is None:
                        continue
                    
                    # 在线程池中执行检测
                    loop = asyncio.get_event_loop()
                    detection_result = await loop.run_in_executor(
                        _detect_executor, detector.detect, frame, frame_count, class_thresholds
                    )
                    await asyncio.sleep(0)  # 推理后让出事件循环
                    detections = detection_result.detections
                    has_danger = detection_result.has_danger
                    danger_types = detection_result.danger_types
                    
                    # 保存检测结果到数据库
                    if detections:
                        try:
                            detections_data = [d.model_dump() for d in detections]
                            with SessionLocal() as db:
                                await loop.run_in_executor(
                                    _io_executor, statistics_service.save_detections_batch, db, detections_data, f"mobile_{session_id}"
                                )
                        except Exception as e:
                            print(f"[MobileDetection] 保存统计数据失败: {e}")
                    
                    # 处理报警
                    if enable_alarm and has_danger:
                        for det in detections:
                            if det.is_danger:
                                alarm_service.trigger_alarm(det, f"mobile_{session_id}")
                    
                    # 绘制检测框 + 编码（在IO线程池中执行）
                    result_base64 = await loop.run_in_executor(
                        _io_executor, _encode_frame,
                        frame, detections, detector
                    )
                    
                    # 发送检测结果
                    await websocket.send_json({
                        "type": "detection",
                        "frame": result_base64,
                        "frame_id": frame_count,
                        "detections": [d.model_dump() for d in detections],
                        "has_danger": has_danger,
                        "danger_types": danger_types,
                        "timestamp": datetime.now().isoformat()
                    })
                    
                    frame_count += 1
                    
                except Exception as e:
                    print(f"[MobileDetection] 帧处理错误: {e}")
                    continue
            
    except WebSocketDisconnect:
        print(f"[MobileDetection] 手机端断开: {session_id}")
    except Exception as e:
        print(f"[MobileDetection] 错误: {e}")
    finally:
        try:
            await websocket.close()
        except:
            pass


# ==================== 移动摄像头会话管理 ====================
# 存储移动摄像头的会话：{session_id: {"camera_ws": websocket, "viewer_wss": [websocket, ...]}}
mobile_camera_sessions: Dict[str, dict] = {}


@router.websocket("/mobile-camera/{session_id}")
async def mobile_camera_stream(websocket: WebSocket, session_id: str):
    """
    小程序摄像头流 - 接收小程序上传的帧，检测后广播给所有viewer
    
    小程序通过此接口发送摄像头画面
    """
    await websocket.accept()
    
    detector = get_detector()
    alarm_service = get_alarm_service()
    
    # 注册会话
    if session_id not in mobile_camera_sessions:
        mobile_camera_sessions[session_id] = {"camera_ws": None, "viewer_wss": []}
    mobile_camera_sessions[session_id]["camera_ws"] = websocket
    
    print(f"[MobileCamera] 小程序摄像头连接: {session_id}")
    
    frame_count = 0
    class_thresholds = {}
    
    try:
        while True:
            # 接收小程序上传的帧
            try:
                msg = await asyncio.wait_for(websocket.receive_text(), timeout=60.0)
                data = json.loads(msg)
            except asyncio.TimeoutError:
                print(f"[MobileCamera] 超时断开: {session_id}")
                break
            except json.JSONDecodeError:
                continue
            
            # 处理配置消息
            if data.get('type') == 'config':
                class_thresholds = data.get('class_thresholds', {})
                class_thresholds = {int(k): v for k, v in class_thresholds.items()}
                continue
            
            # 处理帧数据
            if data.get('type') == 'frame':
                frame_base64 = data.get('frame')
                if not frame_base64:
                    continue
                
                try:
                    # 解码Base64图像
                    frame_bytes = base64.b64decode(frame_base64)
                    nparr = np.frombuffer(frame_bytes, np.uint8)
                    frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
                    
                    if frame is None:
                        continue
                    
                    # 在线程池中执行检测
                    loop = asyncio.get_event_loop()
                    detection_result = await loop.run_in_executor(
                        _detect_executor, detector.detect, frame, frame_count, class_thresholds
                    )
                    await asyncio.sleep(0)  # 推理后让出事件循环
                    detections = detection_result.detections
                    has_danger = detection_result.has_danger
                    danger_types = detection_result.danger_types
                    
                    # 保存检测结果到数据库
                    if detections:
                        try:
                            detections_data = [d.model_dump() for d in detections]
                            with SessionLocal() as db:
                                await loop.run_in_executor(
                                    _io_executor, statistics_service.save_detections_batch, db, detections_data, f"mobile_camera_{session_id}"
                                )
                        except Exception as e:
                            print(f"[MobileCamera] 保存统计数据失败: {e}")
                    
                    # 处理报警
                    if has_danger:
                        for det in detections:
                            if det.is_danger:
                                alarm_service.trigger_alarm(det, f"mobile_camera_{session_id}")
                    
                    # 绘制检测框 + 编码（在IO线程池中执行）
                    result_base64 = await loop.run_in_executor(
                        _io_executor, _encode_frame,
                        frame, detections, detector
                    )
                    
                    # 构建结果消息
                    result_msg = json.dumps({
                        "type": "detection",
                        "frame": result_base64,
                        "frame_id": frame_count,
                        "detections": [d.model_dump() for d in detections],
                        "has_danger": has_danger,
                        "danger_types": danger_types,
                        "timestamp": datetime.now().isoformat()
                    }, ensure_ascii=False)
                    
                    # 广播给所有viewer
                    session = mobile_camera_sessions.get(session_id)
                    if session:
                        dead_viewers = []
                        for viewer_ws in session["viewer_wss"]:
                            try:
                                await viewer_ws.send_text(result_msg)
                            except:
                                dead_viewers.append(viewer_ws)
                        # 清理断开的viewer
                        for dead in dead_viewers:
                            session["viewer_wss"].remove(dead)
                    
                    frame_count += 1
                    
                except Exception as e:
                    print(f"[MobileCamera] 帧处理错误: {e}")
                    continue
            
    except WebSocketDisconnect:
        print(f"[MobileCamera] 小程序断开: {session_id}")
    except Exception as e:
        print(f"[MobileCamera] 错误: {e}")
    finally:
        # 清理会话
        if session_id in mobile_camera_sessions:
            mobile_camera_sessions[session_id]["camera_ws"] = None
            if not mobile_camera_sessions[session_id]["viewer_wss"]:
                del mobile_camera_sessions[session_id]
        try:
            await websocket.close()
        except:
            pass


@router.websocket("/mobile-viewer/{session_id}")
async def mobile_viewer_stream(websocket: WebSocket, session_id: str):
    """
    移动摄像头查看器 - Web前端通过此接口接收检测结果
    
    Web前端连接后等待接收小程序摄像头的检测结果
    """
    await websocket.accept()
    
    # 注册会话
    if session_id not in mobile_camera_sessions:
        mobile_camera_sessions[session_id] = {"camera_ws": None, "viewer_wss": []}
    mobile_camera_sessions[session_id]["viewer_wss"].append(websocket)
    
    print(f"[MobileViewer] Web查看器连接: {session_id}")
    
    try:
        # 保持连接，等待广播消息
        while True:
            # 接收心跳或配置消息
            try:
                msg = await asyncio.wait_for(websocket.receive_text(), timeout=30.0)
                # 可以处理配置消息
            except asyncio.TimeoutError:
                # 发送心跳
                try:
                    await websocket.send_text(json.dumps({"type": "heartbeat"}))
                except:
                    break
    except WebSocketDisconnect:
        print(f"[MobileViewer] Web查看器断开: {session_id}")
    except Exception as e:
        print(f"[MobileViewer] 错误: {e}")
    finally:
        # 从会话中移除
        if session_id in mobile_camera_sessions:
            try:
                mobile_camera_sessions[session_id]["viewer_wss"].remove(websocket)
            except:
                pass
            # 如果没有摄像头也没有查看器，删除会话
            if (not mobile_camera_sessions[session_id]["camera_ws"] and 
                not mobile_camera_sessions[session_id]["viewer_wss"]):
                del mobile_camera_sessions[session_id]
        try:
            await websocket.close()
        except:
            pass


@router.get("/mobile-sessions")
async def list_mobile_sessions():
    """列出当前活跃的移动摄像头会话"""
    sessions = []
    for session_id, session in mobile_camera_sessions.items():
        sessions.append({
            "session_id": session_id,
            "has_camera": session["camera_ws"] is not None,
            "viewer_count": len(session["viewer_wss"])
        })
    return {"sessions": sessions}
