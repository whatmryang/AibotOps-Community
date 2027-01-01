"""业务打点数据模型：外部系统上报自定义指标 + 阈值告警规则"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, Float, Boolean
from .db import Base

class BizMetric(Base):
    """业务指标数据点：外部系统 POST 上报"""
    __tablename__ = 'biz_metrics'
    id = Column(Integer, primary_key=True)
    name = Column(String(64), nullable=False, index=True)
    value = Column(Float, nullable=False)
    tags = Column(String(255), default='')
    source = Column(String(64), default='')
    ts = Column(DateTime, default=datetime.utcnow, index=True)

class BizAlertRule(Base):
    """业务指标阈值规则：最近 window_minutes 的聚合值越限即告警"""
    __tablename__ = 'biz_alert_rules'
    id = Column(Integer, primary_key=True)
    name = Column(String(128), nullable=False)
    metric = Column(String(64), nullable=False, index=True)
    agg = Column(String(8), default='avg')
    op = Column(String(4), default='<')
    threshold = Column(Float, nullable=False)
    window_minutes = Column(Integer, default=10)
    channels = Column(String(255), default='')
    silence_minutes = Column(Integer, default=30)
    enabled = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
