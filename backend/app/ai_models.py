"""AI 数据模型：会话与消息"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime
from .db import Base

class AISession(Base):
    __tablename__ = 'ai_sessions'
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, default=1, index=True)
    user_id = Column(String(64), default='admin')
    title = Column(String(128), default='新会话')
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class AIMessage(Base):
    __tablename__ = 'ai_messages'
    id = Column(Integer, primary_key=True)
    session_id = Column(Integer, index=True)
    role = Column(String(16), nullable=False)
    content = Column(Text, default='')
    tool_calls = Column(Text, default='')
    tool_name = Column(String(64), default='')
    job_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
