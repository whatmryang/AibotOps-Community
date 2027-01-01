"""一键巡检数据模型：巡检任务 + 单资产巡检结果"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime
from .db import Base

class Inspection(Base):
    """一次一键巡检（跨资产类型）"""
    __tablename__ = 'inspections'
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, default=1, index=True)
    scope = Column(String(16), default='all')
    status = Column(String(16), default='running')
    asset_count = Column(Integer, default=0)
    finding_count = Column(Integer, default=0)
    critical_count = Column(Integer, default=0)
    high_count = Column(Integer, default=0)
    medium_count = Column(Integer, default=0)
    low_count = Column(Integer, default=0)
    health_score = Column(Integer, default=100)
    grade = Column(String(8), default='')
    report = Column(Text, default='')
    report_status = Column(String(16), default='')
    triggered_by = Column(String(64), default='')
    started_at = Column(DateTime, default=datetime.utcnow)
    finished_at = Column(DateTime, nullable=True)

class InspectionItem(Base):
    """单台资产的巡检结果"""
    __tablename__ = 'inspection_items'
    id = Column(Integer, primary_key=True)
    inspection_id = Column(Integer, index=True)
    host_id = Column(Integer, index=True)
    host_name = Column(String(64), default='')
    asset_type = Column(String(16), default='')
    health_score = Column(Integer, default=100)
    status = Column(String(16), default='ok')
    finding_count = Column(Integer, default=0)
    detail = Column(String(255), default='')
    findings_json = Column(Text, default='[]')
    created_at = Column(DateTime, default=datetime.utcnow)
