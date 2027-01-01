"""告警事件（Incident）模型：把时间窗口内的多条告警聚合成一个事件，AI 关联分析根因"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Text
from .db import Base

class Incident(Base):
    """一次告警风暴聚合出的事件。alert_ids 逗号分隔；分析结果三段：
    summary(一句话) / root_cause(根因推断) / suggestion(处置建议)"""
    __tablename__ = 'incidents'
    id = Column(Integer, primary_key=True)
    started_at = Column(DateTime, default=datetime.utcnow, index=True)
    finished_at = Column(DateTime, nullable=True)
    alert_ids = Column(Text, default='')
    alert_count = Column(Integer, default=0)
    host_ids = Column(String(255), default='')
    host_names = Column(String(500), default='')
    trigger = Column(String(16), default='auto')
    status = Column(String(16), default='analyzing')
    summary = Column(String(500), default='')
    root_cause = Column(Text, default='')
    suggestion = Column(Text, default='')
    raw_analysis = Column(Text, default='')
    notified = Column(String(250), default='')
    created_at = Column(DateTime, default=datetime.utcnow)
