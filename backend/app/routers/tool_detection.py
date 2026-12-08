"""工具归位检测API路由"""
from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from typing import Dict
import cv2
import base64
import asyncio
import json
import numpy as np
from datetime import datetime
import os
import time
import threading
from concurrent.futures import ThreadPoolExecutor

# IO线程池：用于推理和编码等CPU密集操作，避免阻塞asyncio事件循环
_tool_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="tool")

# RKNN推理锁：确保检测器单例不被并发调用（RKNN不支持多线程同时推理）
_detect_lock = threading.Lock()


def _safe_detect(detector, frame, frame_id, thresholds):
    """线程安全的检测包装器：通过锁确保RKNN不被并发调用"""
    with _detect_lock:
        return detector.detect(frame, frame_id, thresholds)


def _draw_label(frame, text, x, y, color, font_size=24):
    """用cv2绘制带背景色块的标签（高性能，不做色彩空间转换）"""
    font_scale = font_size / 30.0  # cv2 font_scale 近似转换
    thickness = max(1, font_size // 12)
    pad = 4
    
    # 计算文字尺寸
    (tw, th), baseline = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, font_scale, thickness)
    
    # 背景矩形
    bg_color = tuple(max(0, c - 80) for c in color)
    cv2.rectangle(frame, (x, y - th - pad * 2), (x + tw + pad * 2, y), bg_color, -1)
    
    # 白色文字
    cv2.putText(frame, text, (x + pad, y - pad), cv2.FONT_HERSHEY_SIMPLEX, font_scale, (255, 255, 255), thickness)

# 视频流显示参数（缩放显示模式——控制编码发送前的分辨率与画质）
# 推理始终使用原始分辨率帧，此处仅控制前端显示流的缩放与压缩
# 调参历史（逐步逼近端到端最优）：
#  ①1080p不缩放+质量90 → 每帧568KB(~64Mbps)，后端编码跟不上，实测5.7fps(严重卡顿)
#  ②960宽+质量72 → 每帧~96KB，后端localhost 14fps流畅；但经cloudflared隧道下行达11.2Mbps，
#    隧道缓冲积压(bufferbloat)使帧突发交付：浏览器实测帧间隔中位45ms却有84次>300ms冻结
#    (max668ms,std88ms)——即用户所见"周期性冻结"；前端longtask=0、render==frames证明非前端瓶颈。
#  ③当前800宽+质量64+限速10fps → 每帧~55KB、下行~4.5Mbps，压回隧道稳定承载区以消除冻结。
#    工具归位检测目标移动缓慢，10fps+800宽足以看清工具与归位区域框。
TOOL_DISPLAY_WIDTH = 800
TOOL_JPEG_QUALITY = 64
# 发送帧率上限：隧道带宽受限时，稳定10fps 优于 14fps突发冻结
TOOL_STREAM_MAX_FPS = 10
_TOOL_MIN_INTERVAL = 1.0 / TOOL_STREAM_MAX_FPS

from ..models.schemas import (
    ToolRegionMarkRequest, ToolRegionMarkResponse,
    ToolDetectionConfig, ToolDetectionStatus, ToolDetectionResult, DetectionResult
)
from ..services.camera_manager import get_camera_manager
from ..services.detector import get_detector
from ..services.tool_detection_service import get_tool_detection_service
from ..services.alarm_service import get_alarm_service
from ..services.runtime_thresholds import get_class_thresholds
from ..config import BASE_DIR, TOOL_CLASSES, CLASS_NAMES_ZH

router = APIRouter(prefix="/api/tool-detection", tags=["工具归位检测"])

# 存储区域配置的目录
REGIONS_DIR = BASE_DIR / "data" / "tool_regions"

# 工具类别列表（从labels.yaml加载，回退到硬编码列表）
TOOL_CLASS_LIST = TOOL_CLASSES if TOOL_CLASSES else ['multimeter', 'longnosepliers', 'screwdriver', 'wirestripper']

# 工具中文名映射（从labels.yaml加载，回退到硬编码）
TOOL_CLASS_NAMES = {cls: CLASS_NAMES_ZH.get(cls, cls) for cls in TOOL_CLASS_LIST}
# 补充硬编码映射以防labels.yaml缺少某些类别
_HARDCODED_NAMES = {
    'multimeter': '万用表',
    'longnosepliers': '尖嘴钳',
    'screwdriver': '螺丝刀',
    'wirestripper': '剥线钳'
}
for k, v in _HARDCODED_NAMES.items():
    if k not in TOOL_CLASS_NAMES or TOOL_CLASS_NAMES[k] == k:
        TOOL_CLASS_NAMES[k] = v


def ensure_regions_dir():
    """确保区域配置目录存在"""
    REGIONS_DIR.mkdir(parents=True, exist_ok=True)


def get_regions_file(camera_id: str) -> str:
    """获取区域配置文件路径"""
    return str(REGIONS_DIR / f"{camera_id}_regions.json")


def _render_tool_frame(frame, tool_dets, tool_result, regions,
                       disp_w=TOOL_DISPLAY_WIDTH, jpeg_q=TOOL_JPEG_QUALITY):
    """线程池执行：等比缩放到显示宽度 → 在小图上绘制(区域框/检测框/连接线/状态)
    → JPEG编码 → base64。

    性能：旧实现在 2K 原图上绘制(耗时且占内存)后再整图缩放编码；本函数先缩放再绘制，
    绘制像素量降为原来的 ~(disp_w/w)^2，且全程在线程池不阻塞事件循环。
    所有坐标按 scale 从原图换算到显示图。regions: {label: [x1,y1,x2,y2]}(原图坐标)。
    """
    h, w = frame.shape[:2]
    scale = disp_w / float(w) if w > disp_w else 1.0
    if scale < 1.0:
        small = cv2.resize(frame, (int(round(w * scale)), int(round(h * scale))),
                           interpolation=cv2.INTER_LINEAR)
    else:
        small = frame

    dscale = disp_w / 960.0  # 绘制参数以 960 宽为基准归一
    font_size = max(12, int(16 * dscale))
    box_th = max(1, int(round(2 * dscale)))
    line_th = max(1, int(round(2 * dscale)))
    status_fs = 0.5 * dscale
    timeout_set = set(tool_result.timeout_tools)
    unret_set = set(tool_result.unreturned_tools)
    inreg_set = set(tool_result.in_region)

    def s(v):
        return int(round(v * scale))

    # 归位区域框（以bbox中心画正方形，边长=bbox较大边）
    for label, box in regions.items():
        rx1, ry1, rx2, ry2 = box
        cx = (rx1 + rx2) / 2.0
        cy = (ry1 + ry2) / 2.0
        half = max(rx2 - rx1, ry2 - ry1) / 2.0
        if label in timeout_set:
            color = (0, 0, 255)       # 红-超时
        elif label in unret_set:
            color = (0, 165, 255)     # 橙-未归还
        elif label in inreg_set:
            color = (0, 255, 0)       # 绿-已归位
        else:
            color = (128, 128, 128)   # 灰-未检测到
        p1 = (s(cx - half), s(cy - half))
        p2 = (s(cx + half), s(cy + half))
        cv2.rectangle(small, p1, p2, color, box_th)
        _draw_label(small, label, p1[0], p1[1], color, font_size=font_size)

    # 检测框
    for det in tool_dets:
        x1, y1, x2, y2 = det.bbox
        color = (0, 255, 0) if det.class_name in inreg_set else (0, 165, 255)
        p1 = (s(x1), s(y1))
        p2 = (s(x2), s(y2))
        cv2.rectangle(small, p1, p2, color, box_th)
        _draw_label(small, "%s %.0f%%" % (det.class_name, det.confidence * 100),
                    p1[0], p1[1], color, font_size=font_size)
        # 未归位：区域中心→检测中心连接线
        if det.class_name in regions and det.class_name not in inreg_set:
            rx1, ry1, rx2, ry2 = regions[det.class_name]
            rc = (s((rx1 + rx2) / 2.0), s((ry1 + ry2) / 2.0))
            dc = (s((x1 + x2) / 2.0), s((y1 + y2) / 2.0))
            cv2.line(small, rc, dc, (0, 0, 255), line_th)

    # 状态文字
    y = int(24 * dscale)
    cv2.putText(small, "Detected: %d tools" % len(tool_result.all_detected), (8, y),
                cv2.FONT_HERSHEY_SIMPLEX, status_fs, (255, 255, 255), line_th)
    if tool_result.unreturned_tools:
        y += int(24 * dscale)
        cv2.putText(small, "Unreturned: %s" % ", ".join(tool_result.unreturned_tools), (8, y),
                    cv2.FONT_HERSHEY_SIMPLEX, status_fs, (0, 165, 255), line_th)
    if tool_result.timeout_tools:
        y += int(24 * dscale)
        cv2.putText(small, "TIMEOUT: %s" % ", ".join(tool_result.timeout_tools), (8, y),
                    cv2.FONT_HERSHEY_SIMPLEX, status_fs, (0, 0, 255), line_th)

    _, buf = cv2.imencode('.jpg', small, [cv2.IMWRITE_JPEG_QUALITY, jpeg_q])
    return base64.b64encode(buf).decode('utf-8')


async def _config_receiver(websocket: WebSocket, tool_service, stop_flag: dict):
    """后台接收前端配置消息，避免主循环每帧用 receive_text(timeout=1ms) 忙轮询。
    客户端断开时置 stop_flag，通知主循环退出。"""
    try:
        while not stop_flag.get('stop'):
            msg = await websocket.receive_text()
            try:
                data = json.loads(msg)
            except Exception:
                continue
            if data.get('type') == 'config':
                try:
                    tool_service.update_config(ToolDetectionConfig(**data.get('config', {})))
                except Exception as e:
                    print(f"[ToolDetection] 配置更新失败: {e}")
    except Exception:
        stop_flag['stop'] = True


@router.get("/debug/frame/{camera_id}")
async def debug_frame(camera_id: str):
    """调试：检查摄像头帧状态"""
    manager = get_camera_manager()
    
    camera_info = manager.get_camera_info(camera_id)
    if not camera_info:
        return {"error": "摄像头不存在", "camera_id": camera_id}
    
    frame = manager.get_frame(camera_id)
    frame_count = manager.get_frame_count(camera_id)
    
    return {
        "camera_id": camera_id,
        "camera_name": camera_info.name,
        "camera_status": camera_info.status,
        "frame_exists": frame is not None,
        "frame_shape": frame.shape if frame is not None else None,
        "frame_count": frame_count,
        "video_captures": list(manager.video_captures.keys()),
        "frame_buffers": list(manager.frame_buffers.keys())
    }


@router.get("/tool-classes")
async def get_tool_classes():
    """获取所有已配置的工具类别列表"""
    tools = []
    for cls in TOOL_CLASS_LIST:
        tools.append({
            "class_name": cls,
            "class_name_zh": TOOL_CLASS_NAMES.get(cls, cls)
        })
    return {"tool_classes": tools, "count": len(tools)}


@router.get("/status/{camera_id}")
async def get_tool_detection_status(camera_id: str):
    """获取工具检测状态（包含所有已配置工具的完整状态）"""
    service = get_tool_detection_service()
    state = service.get_state(camera_id)
    
    # 构建所有工具的完整状态列表
    all_tools = []
    for cls in TOOL_CLASS_LIST:
        zh_name = TOOL_CLASS_NAMES.get(cls, cls)
        has_region = cls in state.regions
        is_in_region = cls not in state.unreturned_tools and has_region
        is_timeout = cls in state.timeout_tools
        is_unreturned = cls in state.unreturned_tools
        
        if is_timeout:
            status = 'timeout'
        elif is_unreturned:
            status = 'unreturned'
        elif is_in_region:
            status = 'returned'
        elif has_region:
            status = 'returned'
        else:
            status = 'no_region'
        
        all_tools.append({
            "class_name": cls,
            "class_name_zh": zh_name,
            "status": status,
            "has_region": has_region,
            "is_detected": cls in state.memory_all
        })
    
    return {
        "camera_id": camera_id,
        "is_detecting": state.is_detecting,
        "unreturned_tools": state.unreturned_tools,
        "timeout_tools": state.timeout_tools,
        "regions_count": len(state.regions),
        "regions": list(state.regions.keys()),
        "all_tools": all_tools,
        "all_tool_classes": TOOL_CLASS_LIST,
        "tool_class_names": TOOL_CLASS_NAMES
    }


@router.post("/mark", response_model=ToolRegionMarkResponse)
async def mark_tool_regions(request: ToolRegionMarkRequest):
    """
    标记工具区域
    
    从当前摄像头帧中检测工具，并记录其位置作为归位区域
    """
    camera_id = request.camera_id
    
    # 检查摄像头
    manager = get_camera_manager()
    camera_info = manager.get_camera_info(camera_id)
    if not camera_info:
        raise HTTPException(status_code=404, detail="摄像头不存在")
    
    # 获取当前帧
    frame = manager.get_frame(camera_id)
    if frame is None:
        raise HTTPException(status_code=400, detail="无法获取摄像头画面")
    
    # 执行检测（线程池 + 推理锁，避免阻塞事件循环和RKNN并发）
    detector = get_detector()
    loop = asyncio.get_event_loop()
    detection_result = await loop.run_in_executor(
        _tool_executor, _safe_detect, detector, frame, 0, get_class_thresholds()
    )
    
    # 只保留工具类别
    tool_detections = [d for d in detection_result.detections if d.class_name in TOOL_CLASS_LIST]
    
    if not tool_detections:
        return ToolRegionMarkResponse(
            status="no_tools",
            regions=[],
            count=0
        )
    
    # 标记区域
    service = get_tool_detection_service()
    regions, annotated_frame = service.mark_regions(camera_id, frame, tool_detections)
    
    # 保存区域配置
    ensure_regions_dir()
    regions_data = service.save_regions(camera_id)
    with open(get_regions_file(camera_id), 'w', encoding='utf-8') as f:
        json.dump(regions_data, f, ensure_ascii=False, indent=2)
    
    # 保存标记图像
    regions_img_path = str(REGIONS_DIR / f"{camera_id}_marked.jpg")
    cv2.imwrite(regions_img_path, annotated_frame)
    
    return ToolRegionMarkResponse(
        status="success",
        regions=list(regions.keys()),
        count=len(regions)
    )


@router.post("/load/{camera_id}")
async def load_tool_regions(camera_id: str):
    """加载保存的工具区域配置"""
    regions_file = get_regions_file(camera_id)
    
    if not os.path.exists(regions_file):
        raise HTTPException(status_code=404, detail="未找到区域配置文件")
    
    try:
        with open(regions_file, 'r', encoding='utf-8') as f:
            regions_data = json.load(f)
        
        service = get_tool_detection_service()
        service.load_regions(camera_id, regions_data)
        
        return {
            "status": "success",
            "regions": list(regions_data.keys()),
            "count": len(regions_data)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"加载配置失败: {str(e)}")


@router.post("/config")
async def update_tool_detection_config(config: ToolDetectionConfig):
    """更新工具检测配置"""
    service = get_tool_detection_service()
    service.update_config(config)
    return {"status": "success"}


@router.get("/config", response_model=ToolDetectionConfig)
async def get_tool_detection_config():
    """获取当前工具检测配置"""
    service = get_tool_detection_service()
    return service.config


@router.post("/clear/{camera_id}")
async def clear_tool_memory(camera_id: str, mem_type: str = "all"):
    """清除工具检测记忆（包括区域配置）"""
    service = get_tool_detection_service()
    service.clear_memory(camera_id, mem_type)
    
    # 清除磁盘上的区域文件
    if mem_type in ['all', 'regions']:
        regions_file = get_regions_file(camera_id)
        if os.path.exists(regions_file):
            os.remove(regions_file)
    
    return {"status": "success"}


@router.websocket("/stream/{camera_id}")
async def tool_detection_stream(websocket: WebSocket, camera_id: str,
                                enable_alarm: bool = True):
    """
    WebSocket工具归位检测流
    
    返回带有工具归位状态的视频流
    """
    print(f"[ToolDetection] 收到WebSocket连接请求: camera_id={camera_id}")
    await websocket.accept()
    
    print(f"[ToolDetection] WebSocket已接受，camera_id={camera_id}")
    
    try:
        manager = get_camera_manager()
        print(f"[ToolDetection] CameraManager获取成功")
    except Exception as e:
        print(f"[ToolDetection] CameraManager获取失败: {e}")
        await websocket.close()
        return
    
    try:
        detector = get_detector()
        print(f"[ToolDetection] Detector获取成功: {type(detector).__name__}")
    except Exception as e:
        print(f"[ToolDetection] Detector获取失败: {e}")
        import traceback
        traceback.print_exc()
        await websocket.close()
        return
    tool_service = get_tool_detection_service()
    alarm_service = get_alarm_service()
    
    # 检查摄像头
    camera_info = manager.get_camera_info(camera_id)
    print(f"[ToolDetection] 摄像头信息: {camera_info}")
    if not camera_info:
        print(f"[ToolDetection] 摄像头不存在: {camera_id}")
        await websocket.send_json({"error": "摄像头不存在"})
        await websocket.close()
        return
    
    # 尝试加载已保存的区域配置
    regions_file = get_regions_file(camera_id)
    if os.path.exists(regions_file):
        try:
            with open(regions_file, 'r', encoding='utf-8') as f:
                regions_data = json.load(f)
            tool_service.load_regions(camera_id, regions_data)
            print(f"[ToolDetection] 已加载区域配置: {list(regions_data.keys())}")
        except:
            pass
    
    state = tool_service.get_state(camera_id)
    state.is_detecting = True
    
    print(f"[ToolDetection] 开始工具归位检测: {camera_id}")
    print(f"[ToolDetection] 摄像头状态: {camera_info.status}, RTSP: {camera_info.rtsp_url}")
    
    # 发送连接成功消息
    await websocket.send_json({"type": "connected", "camera_id": camera_id, "status": "ready"})
    print(f"[ToolDetection] 已发送连接成功消息")
    
    # 测试获取帧
    test_frame = manager.get_frame(camera_id)
    print(f"[ToolDetection] 初始帧测试: {'有帧' if test_frame is not None else '无帧'}")
    
    frame_count = 0
    last_frame_count = 0

    # 推理跳帧：每 N 帧才执行一次推理，中间帧复用上次结果（跳帧仍重绘+编码，仅省去推理）
    DETECT_INTERVAL = 2
    _detect_counter = 0
    _cached_detections = []
    _cached_tool_result = None

    # 静态元信息(工具类别/名称/区域)只在变化时随帧发送，避免每帧重复序列化
    _last_meta_sig = None

    loop = asyncio.get_event_loop()
    stop_flag = {'stop': False}
    _last_send_ts = 0.0  # 上次发送时刻(monotonic)，用于限速到 TOOL_STREAM_MAX_FPS
    # 后台接收配置消息（替代主循环每帧 receive_text(timeout=1ms) 忙轮询）
    recv_task = asyncio.ensure_future(_config_receiver(websocket, tool_service, stop_flag))

    try:
        print(f"[ToolDetection] 进入主循环, camera_id={camera_id}")
        while not stop_flag['stop']:
            # 时间驱动限速：距上次发送不足最小间隔则补足休眠，使下行稳定在 TOOL_STREAM_MAX_FPS，
            # 避免隧道 bufferbloat 造成周期性冻结。用“补足休眠”而非“跳帧”，规避帧号量化（采集14fps、
            # 帧号每70ms+1）导致实际发送周期跳到140ms(7fps)的偏差；sleep 让出事件循环，不阻塞 config 接收。
            _now = time.monotonic()
            if _last_send_ts > 0 and (_now - _last_send_ts) < _TOOL_MIN_INTERVAL:
                await asyncio.sleep(_TOOL_MIN_INTERVAL - (_now - _last_send_ts))
                continue
            # 仅当帧号前进时才取帧并拷贝，杜绝空闲轮询对 2K 帧的无谓 ~11MB 拷贝
            frame, current_frame_count = manager.get_frame_if_new(camera_id, last_frame_count)
            if frame is None:
                await asyncio.sleep(0.004)  # 无新帧：短暂让出，避免忙等
                continue
            last_frame_count = current_frame_count
            # 周期起点在此记录（而非发送后）：使限速周期包含推理/渲染/发送耗时(~45ms)，得到稳定
            # TOOL_STREAM_MAX_FPS；若在发送后记录，处理耗时会与限速间隔叠加(100+45=145ms)导致实际仅~7fps。
            _last_send_ts = time.monotonic()
            _detect_counter += 1

            try:
                # 首帧强制推理(否则无缓存结果会白丢第一帧)，之后每 DETECT_INTERVAL 帧推理一次
                need_detect = (_cached_tool_result is None) or (_detect_counter % DETECT_INTERVAL == 0)

                if need_detect:
                    detection_result = await loop.run_in_executor(
                        _tool_executor, _safe_detect, detector, frame, 0, get_class_thresholds()
                    )
                    _cached_detections = [d for d in detection_result.detections
                                          if d.class_name in TOOL_CLASS_LIST]
                    # annotate=False：不在原图绘制，绘制统一交给线程池的 _render_tool_frame(先缩放后绘制)
                    _cached_tool_result = tool_service.process_frame(
                        camera_id, frame, _cached_detections, frame_count, annotate=False
                    )

                tool_detections = _cached_detections
                tool_result = _cached_tool_result
                if tool_result is None:
                    continue

                # 超时报警（trigger_alarm 内置冷却，不会每帧刷报警）
                if tool_result.timeout_tools:
                    for tool in tool_result.timeout_tools:
                        alarm_service.trigger_alarm(
                            detection=DetectionResult(
                                class_id=0, class_name=tool,
                                class_name_zh=TOOL_CLASS_NAMES.get(tool, tool),
                                confidence=1.0, bbox=[0, 0, 0, 0], is_danger=True
                            ),
                            camera_id=camera_id
                        )

                # 区域快照(原图坐标)，绘制在线程池内先缩放后绘制
                regions_snap = {lbl: r.box for lbl, r in state.regions.items()}

                # 缩放+绘制+编码 一次性在线程池完成，事件循环不被 CPU 密集操作阻塞
                frame_base64 = await loop.run_in_executor(
                    _tool_executor, _render_tool_frame,
                    frame, tool_detections, tool_result, regions_snap
                )

                # 组装消息：静态元信息仅在变化时附带
                result_data = tool_result.model_dump()
                result_data['timestamp'] = result_data['timestamp'].isoformat()
                payload = {
                    "type": "tool_detection",
                    "frame": frame_base64,
                    "frame_id": frame_count,
                    "tool_result": result_data,
                    "timestamp": datetime.now().isoformat()
                }
                meta_sig = (tuple(TOOL_CLASS_LIST), tuple(sorted(regions_snap.keys())))
                if meta_sig != _last_meta_sig:
                    _last_meta_sig = meta_sig
                    payload["all_tool_classes"] = TOOL_CLASS_LIST
                    payload["tool_class_names"] = TOOL_CLASS_NAMES
                    payload["marked_regions"] = list(regions_snap.keys())
                await websocket.send_json(payload)
                frame_count += 1
            except Exception as e:
                print(f"[ToolDetection] 发送帧错误: {e}")
                import traceback
                traceback.print_exc()

    except WebSocketDisconnect:
        print(f"[ToolDetection] 客户端断开: {camera_id}")
    except Exception as e:
        print(f"[ToolDetection] 错误: {e}")
        import traceback
        traceback.print_exc()
    finally:
        stop_flag['stop'] = True
        recv_task.cancel()
        state.is_detecting = False
        # WS断开/循环退出立即喂空电平: tool_back 尽快清0(不等看门狗停摆超时), 根治关页面后 D682 卡1
        try:
            from ..services.plc_service_auto import plc_service
            plc_service.update_signal('tool_back', False)
        except Exception:
            pass
        try:
            await websocket.close()
        except:
            pass


@router.get("/regions/{camera_id}")
async def get_tool_regions(camera_id: str):
    """获取摄像头的工具区域配置"""
    service = get_tool_detection_service()
    state = service.get_state(camera_id)
    
    regions = {}
    for label, region in state.regions.items():
        regions[label] = {
            "box": region.box,
            "confidence": region.confidence,
            "size": region.size
        }
    
    return {
        "camera_id": camera_id,
        "regions": regions,
        "count": len(regions)
    }


@router.delete("/regions/{camera_id}")
async def clear_tool_regions(camera_id: str):
    """清除摄像头的工具区域配置"""
    service = get_tool_detection_service()
    state = service.get_state(camera_id)
    state.regions = {}
    
    # 删除配置文件
    regions_file = get_regions_file(camera_id)
    if os.path.exists(regions_file):
        os.remove(regions_file)
    
    return {"status": "success"}
