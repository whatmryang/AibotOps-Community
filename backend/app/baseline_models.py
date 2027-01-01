"""智能基线数据模型：每主机学习指标分时规律，动态阈值告警"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, Float, Boolean
from .db import Base

class BaselineConfig(Base):
    """每主机的基线开关与灵敏度"""
    __tablename__ = 'baseline_configs'
    id = Column(Integer, primary_key=True)
    host_id = Column(Integer, unique=True, index=True)
    enabled = Column(Boolean, default=False)
    sensitivity = Column(Float, default=4.0)
    channels = Column(String(255), default='')
    updated_at = Column(DateTime, default=datetime.utcnow)

class HostBaseline(Base):
    """学习结果：每主机每指标的分时统计（24小时桶 mean/std/n + 全局兜底）"""
    __tablename__ = 'host_baselines'
    id = Column(Integer, primary_key=True)
    host_id = Column(Integer, index=True)
    metric = Column(String(32), index=True)
    stats_json = Column(Text, default='')
    samples = Column(Integer, default=0)
    trained_at = Column(DateTime, default=datetime.utcnow)
