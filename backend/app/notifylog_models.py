"""通知投递日志模型：每次 webhook/邮件发送留痕，支持失败重试与手动补发"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Text
from .db import Base

class NotifyLog(Base):
    __tablename__ = 'notify_logs'
    id = Column(Integer, primary_key=True)
    channel_id = Column(Integer, index=True)
    channel_name = Column(String(64), default='')
    kind = Column(String(16), default='webhook')
    source = Column(String(32), default='', index=True)
    ref = Column(String(64), default='')
    title = Column(String(255), default='')
    body = Column(Text, default='')
    status = Column(String(16), default='ok', index=True)
    error = Column(String(255), default='')
    retry_count = Column(Integer, default=0)
    next_retry_at = Column(DateTime, nullable=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    sent_at = Column(DateTime, nullable=True)
from sqlalchemy import ForeignKey

class NotifyBinding(Base):
    __tablename__ = 'notify_bindings'
    log_id = Column(Integer, ForeignKey('notify_logs.id', ondelete='CASCADE'), primary_key=True)
    digest = Column(String(64), nullable=False)
