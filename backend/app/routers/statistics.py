"""统计API路由"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from typing import Dict

from ..database import get_db
from ..services.statistics_service import statistics_service

router = APIRouter(prefix="/api/statistics", tags=["statistics"])


@router.get("/summary")
async def get_statistics_summary(db: Session = Depends(get_db)):
    """获取统计摘要"""
    return statistics_service.get_statistics(db)


@router.get("/today")
async def get_today_statistics(db: Session = Depends(get_db)):
    """获取今日统计"""
    stats = statistics_service.get_statistics(db)
    return stats.get("today", {
        "total": 0,
        "danger": 0,
        "safe": 0,
        "categories": {}
    })


@router.get("/total")
async def get_total_statistics(db: Session = Depends(get_db)):
    """获取累计统计"""
    stats = statistics_service.get_statistics(db)
    return stats.get("total", {
        "total": 0,
        "danger": 0,
        "safe": 0,
        "categories": {}
    })


@router.get("/recent")
async def get_recent_records(limit: int = 50, db: Session = Depends(get_db)):
    """获取最近检测记录"""
    return statistics_service.get_recent_records(db, limit)


@router.delete("/clear")
async def clear_statistics(db: Session = Depends(get_db)):
    """清除所有统计数据（永久删除）"""
    result = statistics_service.clear_all_statistics(db)
    if result["success"]:
        return {
            "message": "统计数据已清除",
            "deleted_records": result["deleted_records"],
            "deleted_stats": result["deleted_stats"]
        }
    else:
        return {
            "message": "清除失败",
            "error": result.get("error", "未知错误")
        }
