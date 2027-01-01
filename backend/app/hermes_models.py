"""Hermes 深度任务模型：AI 控制台 → 服务器上的 hermes-agent 委托执行"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime
from .db import Base

class HermesTask(Base):
    """一次 hermes -z 委托任务（异步：后台线程轮询远端输出文件）"""
    __tablename__ = 'hermes_tasks'
    id = Column(Integer, primary_key=True)
    prompt = Column(Text, default='')
    host_id = Column(Integer, default=0)
    status = Column(String(16), default='running')
    output = Column(Text, default='')
    error = Column(String(500), default='')
    created_by = Column(String(64), default='ai')
    ai_session_id = Column(Integer, default=0)
    org_id = Column(Integer, default=1)
    created_at = Column(DateTime, default=datetime.utcnow)
    finished_at = Column(DateTime, nullable=True)
