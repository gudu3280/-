"""报警管理路由"""
from fastapi import APIRouter, HTTPException, Query
from typing import Optional, List

from ..models.schemas import AlarmRecord, AlarmHistoryResponse, AlarmLevel
from ..services.alarm_service import get_alarm_service

router = APIRouter(prefix="/api/alarm", tags=["报警管理"])


@router.get("/history", response_model=AlarmHistoryResponse)
async def get_alarm_history(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    class_name: Optional[str] = None,
    level: Optional[AlarmLevel] = None
):
    """获取报警历史"""
    alarm_service = get_alarm_service()
    records = alarm_service.get_history(limit, offset, class_name, level)
    total = alarm_service.get_alarm_count()
    
    return AlarmHistoryResponse(
        total=total,
        records=records
    )


@router.get("/latest", response_model=List[AlarmRecord])
async def get_latest_alarms(count: int = Query(10, ge=1, le=100)):
    """获取最新报警"""
    alarm_service = get_alarm_service()
    return alarm_service.get_history(count)


@router.get("/count")
async def get_alarm_count():
    """获取报警总数"""
    alarm_service = get_alarm_service()
    return {"count": alarm_service.get_alarm_count()}


@router.delete("/history")
async def clear_alarm_history():
    """清空报警历史"""
    alarm_service = get_alarm_service()
    alarm_service.clear_history()
    return {"message": "报警历史已清空"}


@router.post("/sound/{enabled}")
async def set_sound_alarm(enabled: bool):
    """设置声音报警开关"""
    alarm_service = get_alarm_service()
    alarm_service.set_sound_enabled(enabled)
    return {"sound_enabled": enabled}


@router.post("/log/{enabled}")
async def set_log_alarm(enabled: bool):
    """设置日志记录开关"""
    alarm_service = get_alarm_service()
    alarm_service.set_log_enabled(enabled)
    return {"log_enabled": enabled}
