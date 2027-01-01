"""异常排查数据模型：主机异常现象 → SSH只读采集 → 大模型灵活分析出报告"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime
from .db import Base

class AnomalyScan(Base):
    __tablename__ = 'anomaly_scans'
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, default=1, index=True)
    host_id = Column(Integer, index=True)
    host_name = Column(String(64), default='')
    symptom = Column(String(500), default='')
    status = Column(String(16), default='running')
    raw_data = Column(Text, default='')
    ai_report = Column(Text, default='')
    model_used = Column(String(64), default='')
    triggered_by = Column(String(64), default='')
    user_id = Column(String(64), default='')
    started_at = Column(DateTime, default=datetime.utcnow)
    finished_at = Column(DateTime, nullable=True)
