"""漏洞巡检数据模型：扫描任务 + 漏洞发现"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime
from .db import Base

class VulnScan(Base):
    """一次巡检任务（可对多台主机）"""
    __tablename__ = 'vuln_scans'
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, default=1, index=True)
    host_ids = Column(String(255), default='')
    status = Column(String(16), default='running')
    findings_count = Column(Integer, default=0)
    high_count = Column(Integer, default=0)
    ai_report = Column(Text, default='')
    ai_report_status = Column(String(16), default='')
    triggered_by = Column(String(64), default='')
    started_at = Column(DateTime, default=datetime.utcnow)
    finished_at = Column(DateTime, nullable=True)

class VulnFinding(Base):
    """单条漏洞/风险发现"""
    __tablename__ = 'vuln_findings'
    id = Column(Integer, primary_key=True)
    scan_id = Column(Integer, index=True)
    host_id = Column(Integer, index=True)
    check_id = Column(String(64), default='')
    title = Column(String(255), default='')
    severity = Column(String(16), default='info')
    category = Column(String(32), default='')
    detail = Column(Text, default='')
    fix_hint = Column(String(512), default='')
    status = Column(String(16), default='open')
    fix_script = Column(Text, default='')
    fix_job_id = Column(Integer, default=0)
    fix_by = Column(String(16), default='')
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
