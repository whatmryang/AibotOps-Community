"""知识库 RAG 模型：经验卡 + 使用记录"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean
from .db import Base

class KnowledgeItem(Base):
    """运维经验卡：故障处理、操作手册、环境备忘等"""
    __tablename__ = 'kb_items'
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, default=1, index=True)
    title = Column(String(255), nullable=False)
    category = Column(String(32), default='general', index=True)
    tags = Column(String(255), default='')
    content = Column(Text, nullable=False)
    created_by = Column(String(16), default='human')
    reviewed = Column(Boolean, default=True)
    usage_count = Column(Integer, default=0)
    last_used_at = Column(DateTime, default=None)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class KbUsageLog(Base):
    """AI 引用知识卡的记录（用于评估哪些经验有用）"""
    __tablename__ = 'kb_usage_logs'
    id = Column(Integer, primary_key=True)
    item_id = Column(Integer, index=True)
    session_id = Column(Integer, default=0)
    ts = Column(DateTime, default=datetime.utcnow, index=True)
