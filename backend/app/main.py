"""FastAPI主入口"""
# RTSP优化 - 平衡画质与延迟
# rtsp_transport=tcp: 稳定传输  ffgen=nobuffer: 减少缓冲  max_delay=100: 限制最大延迟
import os
os.environ['OPENCV_FFMPEG_CAPTURE_OPTIONS'] = 'rtsp_transport;tcp|fflags;nobuffer|max_delay;100000|rtsp_flags;prefer_tcp|stimeout;5000000'

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import uvicorn

from .config import SERVER_HOST, SERVER_PORT
from .routers import camera, detection, alarm, statistics, tool_detection, system
from .services.camera_manager import get_camera_manager
from .services.detector import get_detector
from .services.alarm_service import get_alarm_service
from .services.influx_service import start_influx_writer, push_alarm_event
from .services.auto_detection import start_auto_detection


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # 启动时初始化
    print("[Main] 正在初始化服务...")
    
    # 预加载模型
    print("[Main] 预加载检测模型...")
    get_detector()
    
    # 加载保存的摄像头配置并自动连接
    print("[Main] 加载保存的摄像头配置...")
    camera_manager = get_camera_manager()
    camera_manager.load_saved_cameras()
    
    # 启动华研平台(InfluxDB)上报: 定时指标 + 报警实时事件
    print("[Main] 启动华研平台上报...")
    get_alarm_service().register_callback(push_alarm_event)
    start_influx_writer()
    
    # 启动开机无头检测: 无需前端连接即持续推理/统计/报警
    print("[Main] 启动开机无头检测...")
    start_auto_detection()
    
    print(f"[Main] 服务已启动: http://{SERVER_HOST}:{SERVER_PORT}")
    print(f"[Main] API文档: http://{SERVER_HOST}:{SERVER_PORT}/docs")
    
    yield
    
    # 关闭时清理
    print("[Main] 正在关闭服务...")
    manager = get_camera_manager()
    manager.disconnect_all()
    print("[Main] 服务已关闭")


# 创建FastAPI应用
app = FastAPI(
    title="实验室安全检测系统",
    description="基于YOLOv13的实验室安全检测系统API",
    version="1.0.0",
    lifespan=lifespan
)

# 配置CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 开发环境允许所有来源
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由
app.include_router(camera.router)
app.include_router(detection.router)
app.include_router(alarm.router)
app.include_router(statistics.router)
app.include_router(tool_detection.router)
app.include_router(system.router)


@app.get("/")
async def root():
    """根路径"""
    return {
        "message": "实验室安全检测系统API",
        "version": "1.0.0",
        "docs": "/docs"
    }


@app.get("/api/statistics")
async def get_statistics():
    """获取统计数据"""
    camera_manager = get_camera_manager()
    alarm_service = get_alarm_service()
    
    cameras = camera_manager.get_all_cameras()
    online_count = sum(1 for c in cameras.values() if c.status == "connected")
    
    return {
        "total_persons": 1,  # 默认用户
        "online_devices": online_count,
        "total_devices": len(cameras),
        "offline_devices": len(cameras) - online_count,
        "alarm_count": alarm_service.get_alarm_count()
    }


@app.get("/api/health")
async def health_check():
    """健康检查"""
    return {"status": "healthy"}


if __name__ == "__main__":
    uvicorn.run(app, host=SERVER_HOST, port=SERVER_PORT)
