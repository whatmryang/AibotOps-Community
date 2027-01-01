"""数据模型：主机、凭据、执行任务、执行结果、审计日志
多租户预留：org_id 字段从 Phase 1 就存在（单租户期恒为 1）
"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Boolean
from .db import Base

class Host(Base):
    """纳管资产：Linux/Windows 服务器、数据库、网络设备（统一表，按 asset_type 分流）"""
    __tablename__ = 'hosts'
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, default=1, index=True)
    name = Column(String(64), nullable=False)
    ip = Column(String(64), nullable=False)
    port = Column(Integer, default=22)
    asset_type = Column(String(16), default='linux')
    os_name = Column(String(128), default='')
    group_name = Column(String(64), default='默认分组')
    tags = Column(String(255), default='')
    auth_type = Column(String(16), default='password')
    auth_user = Column(String(64), nullable=False)
    auth_secret_enc = Column(Text, nullable=False)
    status = Column(String(16), default='unknown')
    last_check = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    db_type = Column(String(16), default='')
    db_name = Column(String(128), default='')
    use_ssl = Column(Boolean, default=False)
    vendor = Column(String(64), default='')
    location = Column(String(128), default='')
    remark = Column(String(255), default='')
    rdp_port = Column(Integer, default=3389)
    win_mode = Column(String(8), default='rdp')
    net_mode = Column(String(8), default='snmp')
    hw_info = Column(String(255), default='')

class ExecJob(Base):
    __tablename__ = 'exec_jobs'
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, default=1, index=True)
    user_id = Column(String(64), default='admin')
    ai_session_id = Column(Integer, nullable=True)
    source = Column(String(16), default='manual')
    script = Column(Text, nullable=False)
    host_ids = Column(String(512), nullable=False)
    risk_level = Column(String(16), default='read')
    status = Column(String(16), default='pending')
    approval_note = Column(String(255), default='')
    approver = Column(String(64), default='')
    approval_source = Column(String(16), default='web')
    external_ref = Column(String(128), default='')
    webhook_sent_at = Column(DateTime, nullable=True)
    approved_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    finished_at = Column(DateTime, nullable=True)

class ExecResult(Base):
    __tablename__ = 'exec_results'
    id = Column(Integer, primary_key=True)
    job_id = Column(Integer, ForeignKey('exec_jobs.id'), index=True)
    host_id = Column(Integer, index=True)
    rc = Column(Integer, nullable=True)
    stdout = Column(Text, default='')
    stderr = Column(Text, default='')
    started_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)

class AuditLog(Base):
    __tablename__ = 'audit_logs'
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, default=1, index=True)
    user_id = Column(String(64), default='admin')
    actor_type = Column(String(16), default='human')
    action = Column(String(64), nullable=False)
    target = Column(String(255), default='')
    detail = Column(Text, default='')
    ip = Column(String(64), default='')
    ts = Column(DateTime, default=datetime.utcnow, index=True)
