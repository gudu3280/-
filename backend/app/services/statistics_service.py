"""统计服务"""
from datetime import datetime, date
from typing import Dict, List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import func
import json
import time

from ..database import DetectionRecord, DailyStatistics


class StatisticsService:
    """统计服务 - 管理检测记录的持久化存储"""
    
    # 危险类别列表
    DANGER_CLASSES = ['火焰', '跌倒', '吸烟', 'fire', 'fall', 'smoking']
    
    # 事件计数间隔(秒): 同类目标持续在画面中只计1次, 消失超过该间隔再出现才计新事件
    # 避免帧级计数导致计数膨胀(如安全帽在画面中10分钟=几千次)
    EVENT_GAP_SECONDS = 15
    _last_seen: Dict[str, float] = {}
    
    def _filter_events(self, detections: List[dict]) -> List[dict]:
        """边沿触发: 只保留构成新事件的检测(距上次见到该类超过间隔)"""
        now = time.time()
        events = []
        for det in detections:
            zh = det.get('class_name_zh', det.get('class_name', '未知'))
            if now - self._last_seen.get(zh, 0.0) > self.EVENT_GAP_SECONDS:
                events.append(det)
            self._last_seen[zh] = now
        return events
    
    def save_detection(self, db: Session, detection: dict, camera_id: str):
        """保存单条检测记录"""
        if not self._filter_events([detection]):
            return None
        is_danger = detection.get('class_name', '') in self.DANGER_CLASSES or detection.get('is_danger', False)
        
        record = DetectionRecord(
            timestamp=datetime.now(),
            class_name=detection.get('class_name', 'unknown'),
            class_name_zh=detection.get('class_name_zh', detection.get('class_name', '未知')),
            confidence=detection.get('confidence', 0.0),
            is_danger=is_danger,
            camera_id=camera_id
        )
        db.add(record)
        db.commit()
        
        # 更新每日统计
        self._update_daily_stats(db, detection.get('class_name_zh', '未知'), is_danger)
        
        return record
    
    def save_detections_batch(self, db: Session, detections: List[dict], camera_id: str):
        """批量保存检测记录(仅事件帧, 避免帧级膨胀)"""
        events = self._filter_events(detections)
        if not events:
            return
        today = date.today().isoformat()
        
        for det in events:
            is_danger = det.get('class_name', '') in self.DANGER_CLASSES or det.get('is_danger', False)
            
            record = DetectionRecord(
                timestamp=datetime.now(),
                class_name=det.get('class_name', 'unknown'),
                class_name_zh=det.get('class_name_zh', det.get('class_name', '未知')),
                confidence=det.get('confidence', 0.0),
                is_danger=is_danger,
                camera_id=camera_id
            )
            db.add(record)
        
        db.commit()
        
        # 更新每日统计
        self._update_daily_stats_batch(db, events)
    
    def _update_daily_stats(self, db: Session, class_name_zh: str, is_danger: bool):
        """更新每日统计"""
        today = date.today().isoformat()
        
        stats = db.query(DailyStatistics).filter(DailyStatistics.date == today).first()
        if not stats:
            stats = DailyStatistics(
                date=today,
                total_count=0,
                danger_count=0,
                safe_count=0,
                category_stats="{}"
            )
            db.add(stats)
        
        stats.total_count += 1
        if is_danger:
            stats.danger_count += 1
        else:
            stats.safe_count += 1
        
        # 更新类别统计
        category_stats = json.loads(stats.category_stats or "{}")
        category_stats[class_name_zh] = category_stats.get(class_name_zh, 0) + 1
        stats.category_stats = json.dumps(category_stats, ensure_ascii=False)
        
        db.commit()
    
    def _update_daily_stats_batch(self, db: Session, detections: List[dict]):
        """批量更新每日统计"""
        today = date.today().isoformat()
        
        stats = db.query(DailyStatistics).filter(DailyStatistics.date == today).first()
        if not stats:
            stats = DailyStatistics(
                date=today,
                total_count=0,
                danger_count=0,
                safe_count=0,
                category_stats="{}"
            )
            db.add(stats)
        
        category_stats = json.loads(stats.category_stats or "{}")
        
        for det in detections:
            is_danger = det.get('class_name', '') in self.DANGER_CLASSES or det.get('is_danger', False)
            class_name_zh = det.get('class_name_zh', det.get('class_name', '未知'))
            
            stats.total_count += 1
            if is_danger:
                stats.danger_count += 1
            else:
                stats.safe_count += 1
            
            category_stats[class_name_zh] = category_stats.get(class_name_zh, 0) + 1
        
        stats.category_stats = json.dumps(category_stats, ensure_ascii=False)
        db.commit()
    
    def get_statistics(self, db: Session, days: int = 7) -> dict:
        """获取统计数据"""
        today = date.today()
        
        # 获取今日统计
        today_stats = db.query(DailyStatistics).filter(
            DailyStatistics.date == today.isoformat()
        ).first()
        
        # 获取历史统计
        total_stats = db.query(
            func.sum(DailyStatistics.total_count).label('total'),
            func.sum(DailyStatistics.danger_count).label('danger'),
            func.sum(DailyStatistics.safe_count).label('safe')
        ).first()
        
        # 获取各类别总数
        category_totals = {}
        all_stats = db.query(DailyStatistics).all()
        for s in all_stats:
            if s.category_stats:
                cats = json.loads(s.category_stats)
                for k, v in cats.items():
                    category_totals[k] = category_totals.get(k, 0) + v
        
        return {
            "today": {
                "total": today_stats.total_count if today_stats else 0,
                "danger": today_stats.danger_count if today_stats else 0,
                "safe": today_stats.safe_count if today_stats else 0,
                "categories": json.loads(today_stats.category_stats) if today_stats and today_stats.category_stats else {}
            },
            "total": {
                "total": total_stats.total or 0,
                "danger": total_stats.danger or 0,
                "safe": total_stats.safe or 0,
                "categories": category_totals
            }
        }
    
    def get_recent_records(self, db: Session, limit: int = 100) -> List[dict]:
        """获取最近检测记录"""
        records = db.query(DetectionRecord).order_by(
            DetectionRecord.timestamp.desc()
        ).limit(limit).all()
        
        return [
            {
                "id": r.id,
                "timestamp": r.timestamp.isoformat(),
                "class_name": r.class_name,
                "class_name_zh": r.class_name_zh,
                "confidence": r.confidence,
                "is_danger": r.is_danger,
                "camera_id": r.camera_id
            }
            for r in records
        ]
    
    def clear_all_statistics(self, db: Session) -> dict:
        """清除所有统计数据（永久删除）"""
        try:
            # 删除所有检测记录
            record_count = db.query(DetectionRecord).delete()
            
            # 删除所有每日统计
            stats_count = db.query(DailyStatistics).delete()
            
            db.commit()
            
            print(f"[Statistics] 已清除 {record_count} 条检测记录，{stats_count} 条每日统计")
            
            return {
                "success": True,
                "deleted_records": record_count,
                "deleted_stats": stats_count
            }
        except Exception as e:
            db.rollback()
            print(f"[Statistics] 清除统计数据失败: {e}")
            return {
                "success": False,
                "error": str(e)
            }


# 全局统计服务实例
statistics_service = StatisticsService()
