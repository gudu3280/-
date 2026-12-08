"""摄像头管理路由"""
from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect, Response, Request
from fastapi.responses import StreamingResponse
from typing import Dict
import cv2
import base64
import asyncio
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor

from ..models.schemas import CameraConnectRequest, CameraInfo, CameraStatus
from ..services.camera_manager import get_camera_manager
from ..config import WEB_TUNNEL_DOMAIN

router = APIRouter(prefix="/api/camera", tags=["摄像头管理"])

# 编码线程池
_encode_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="cam_enc")


def _encode_frame(frame, quality=80):
    """在线程池中执行JPEG编码"""
    _, buffer = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, quality])
    return base64.b64encode(buffer).decode('utf-8')


@router.post("/connect", response_model=CameraInfo)
async def connect_camera(request: CameraConnectRequest):
    """连接摄像头"""
    try:
        manager = get_camera_manager()
        camera_info = manager.connect(request.rtsp_url, request.name)
        return camera_info
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"连接摄像头失败: {str(e)}")


@router.get("/list")
async def list_cameras():
    """获取所有摄像头列表"""
    manager = get_camera_manager()
    cameras = manager.get_all_cameras()
    return {"cameras": list(cameras.values())}


@router.get("/{camera_id}", response_model=CameraInfo)
async def get_camera(camera_id: str):
    """获取摄像头信息"""
    manager = get_camera_manager()
    camera_info = manager.get_camera_info(camera_id)
    if not camera_info:
        raise HTTPException(status_code=404, detail="摄像头不存在")
    return camera_info


@router.delete("/{camera_id}/delete")
async def delete_camera(camera_id: str):
    """删除摄像头"""
    manager = get_camera_manager()
    success = manager.delete(camera_id)
    if not success:
        raise HTTPException(status_code=404, detail="摄像头不存在")
    return {"message": "摄像头已删除"}


@router.delete("/{camera_id}")
async def disconnect_camera(camera_id: str):
    """断开摄像头连接"""
    manager = get_camera_manager()
    success = manager.disconnect(camera_id)
    if not success:
        raise HTTPException(status_code=404, detail="摄像头不存在")
    return {"message": "已断开连接"}


@router.get("/{camera_id}/snapshot")
async def camera_snapshot(camera_id: str):
    """获取当前帧JPEG截图(供华研大屏图片面板引用)"""
    manager = get_camera_manager()
    camera_id = _resolve_cid(manager, camera_id)
    frame = manager.get_frame(camera_id)
    if frame is None:
        raise HTTPException(status_code=404, detail="无可用画面")
    _, buffer = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
    return Response(content=buffer.tobytes(), media_type="image/jpeg")


@router.get("/{camera_id}/mjpeg")
async def camera_mjpeg(camera_id: str):
    """MJPEG视频流 - 浏览器<img>/iframe直接播放, 供华研大屏实时画面面板"""
    manager = get_camera_manager()
    camera_id = _resolve_cid(manager, camera_id)
    if manager.get_camera_info(camera_id) is None:
        raise HTTPException(status_code=404, detail="摄像头不存在")

    def gen():
        while True:
            frame = manager.get_frame(camera_id)
            if frame is None:
                time.sleep(0.2)
                continue
            _, buffer = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
            data = buffer.tobytes()
            yield (b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                   + str(len(data)).encode() + b"\r\n\r\n" + data + b"\r\n")
            time.sleep(0.12)  # ~8FPS, 控制隧道带宽

    return StreamingResponse(
        gen(), media_type="multipart/x-mixed-replace; boundary=frame")


def _public_base(request: Request) -> str:
    """embed 内流媒体的绝对域名: 跟随请求 Host(隧道域名/自定义域名均可);
    LAN IP 或 localhost 访问时回退隧道域名, 保证公网大屏浏览器能加载到画面"""
    host = (request.headers.get('host') or '').strip()
    if (not host or re.match(r'^\d+\.\d+\.\d+\.\d+(:\d+)?$', host)
            or host.startswith(('localhost', '[::'))):
        host = WEB_TUNNEL_DOMAIN
    return f'https://{host}'


def _resolve_cid(manager, camera_id: str) -> str:
    """稳定别名: first/default/latest → 当前第一个在线相机(无在线则回退第一个)。
    相机会话ID为uuid4、每次重连都变; 华研大屏AJAX面板等外部嵌入用别名,
    重连/清理会话后不再因ID失效而404。"""
    if camera_id not in ("first", "default", "latest"):
        return camera_id
    ids = list(manager.get_all_cameras().keys())
    for cid in ids:
        info = manager.get_camera_info(cid)
        if info is not None and getattr(info, "status", "") == "connected":
            return cid
    return ids[0] if ids else camera_id


@router.get("/{camera_id}/embed")
async def camera_embed(camera_id: str, request: Request):
    """返回自带实时画面的HTML(供华研大屏 AJAX/iframe 类面板直接渲染, 绕开markdown剥离)"""
    manager = get_camera_manager()
    camera_id = _resolve_cid(manager, camera_id)
    if manager.get_camera_info(camera_id) is None:
        raise HTTPException(status_code=404, detail="摄像头不存在")
    base = _public_base(request)
    mjpeg_url = f"{base}/api/camera/{camera_id}/mjpeg"
    snap_url = f"{base}/api/camera/{camera_id}/snapshot"
    html = f"""<!doctype html><html><head><meta charset="utf-8">
<style>html,body{{margin:0;height:100%;background:#000;overflow:hidden}}
#v{{width:100%;height:100%;object-fit:contain;display:block}}</style></head>
<body><img id="v" src="{mjpeg_url}" alt="live">
<script>
var img=document.getElementById('v'),errs=0;
function snap(){{img.src='{snap_url}?t='+Date.now();}}
img.onerror=function(){{if(++errs>2){{img.onerror=null;snap();setInterval(snap,2000);}}}};
</script></body></html>"""
    return Response(content=html, media_type="text/html; charset=utf-8")


@router.websocket("/stream/{camera_id}")
async def camera_stream(websocket: WebSocket, camera_id: str):
    """WebSocket视频流"""
    await websocket.accept()
    
    manager = get_camera_manager()
    camera_info = manager.get_camera_info(camera_id)
    
    if not camera_info:
        await websocket.send_json({"error": "摄像头不存在"})
        await websocket.close()
        return
    
    print(f"[WebSocket] 客户端连接: {camera_id}")
    
    try:
        while True:
            # 获取最新帧
            frame = manager.get_frame(camera_id)
            
            if frame is not None:
                # 编码为JPEG（在线程池中执行）
                loop = asyncio.get_event_loop()
                frame_base64 = await loop.run_in_executor(
                    _encode_executor, _encode_frame, frame, 70
                )
                await asyncio.sleep(0)  # 编码后让出事件循环
                
                # 发送帧数据
                await websocket.send_json({
                    "type": "frame",
                    "data": frame_base64,
                    "frame_id": manager.get_frame_count(camera_id)
                })
            
            # 控制帧率，避免与检测流抢GIL
            await asyncio.sleep(0.066)  # ~15 FPS
            
    except WebSocketDisconnect:
        print(f"[WebSocket] 客户端断开: {camera_id}")
    except Exception as e:
        print(f"[WebSocket] 错误: {e}")
    finally:
        try:
            await websocket.close()
        except:
            pass
