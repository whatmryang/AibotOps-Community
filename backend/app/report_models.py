"""运维报表数据模型：日报/周报"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime
from .db import Base

class Report(Base):
    __tablename__ = 'reports'
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, default=1, index=True)
    kind = Column(String(16), default='day')
    title = Column(String(128), default='')
    period_start = Column(DateTime)
    period_end = Column(DateTime)
    stats_json = Column(Text, default='')
    content = Column(Text, default='')
    ai_status = Column(String(16), default='')
    notified = Column(String(255), default='')
    created_by = Column(String(16), default='system')
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
