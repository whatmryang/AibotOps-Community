"""处置闭环数据模型：AI 生成处置方案 → 人工审批 → 执行 → AI 复检销项

来源：anomaly（异常排查报告）或 vuln（漏洞发现）。
方案生成后挂 ExecJob 走既有审批流；执行完成后自动触发 AI 复检，
复检通过则自动把对应 VulnFinding 标记 fixed / 异常排查记录标记已处置。
"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime
from .db import Base

class RemediationPlan(Base):
    __tablename__ = 'remediation_plans'
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, default=1, index=True)
    source_type = Column(String(16), default='')
    source_id = Column(Integer, default=0, index=True)
    host_id = Column(Integer, index=True)
    host_name = Column(String(64), default='')
    title = Column(String(255), default='')
    plan_text = Column(Text, default='')
    script = Column(Text, default='')
    risk_level = Column(String(16), default='')
    status = Column(String(20), default='pending')
    job_id = Column(Integer, default=0)
    verify_report = Column(Text, default='')
    verify_status = Column(String(16), default='')
    model_used = Column(String(64), default='')
    created_by = Column(String(64), default='')
    created_at = Column(DateTime, default=datetime.utcnow)
    executed_at = Column(DateTime, nullable=True)
    verified_at = Column(DateTime, nullable=True)
