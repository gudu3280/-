"""数据库配置"""
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, Boolean
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from datetime import datetime
import os

# 数据库路径
DB_PATH = os.path.join(os.path.dirname(__file__), '..', 'data', 'detection.db')
os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)

# 创建数据库引擎
SQLALCHEMY_DATABASE_URL = f"sqlite:///{DB_PATH}"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class DetectionRecord(Base):
    """检测记录表"""
    __tablename__ = "detection_records"
    
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    timestamp = Column(DateTime, index=True)
    class_name = Column(String(50), index=True)
    class_name_zh = Column(String(50))
    confidence = Column(Float)
    is_danger = Column(Boolean, default=False)
    camera_id = Column(String(50), index=True)
    image_path = Column(String(255), nullable=True)


class DailyStatistics(Base):
    """每日统计表"""
    __tablename__ = "daily_statistics"
    
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    date = Column(String(10), index=True, unique=True)  # YYYY-MM-DD
    total_count = Column(Integer, default=0)
    danger_count = Column(Integer, default=0)
    safe_count = Column(Integer, default=0)
    # 各类别计数 (JSON格式存储)
    category_stats = Column(String(1000), default="{}")


class CameraConfig(Base):
    """摄像头配置表"""
    __tablename__ = "camera_configs"
    
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    camera_id = Column(String(50), unique=True, index=True)
    name = Column(String(100))
    rtsp_url = Column(String(500))
    auto_connect = Column(Boolean, default=True)  # 是否自动连接
    created_at = Column(DateTime)
    last_connected = Column(DateTime, nullable=True)


# 创建表
Base.metadata.create_all(bind=engine)


def get_db():
    """获取数据库会话"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
