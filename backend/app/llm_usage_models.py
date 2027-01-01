"""LLM 用量追踪：每次 chat() 调用落一条 token 消耗记录，供成本评估"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime
from .db import Base

class LlmUsage(Base):
    __tablename__ = 'llm_usage'
    id = Column(Integer, primary_key=True)
    ts = Column(DateTime, default=datetime.utcnow, index=True)
    tier = Column(String(16), default='')
    caller = Column(String(32), default='')
    model = Column(String(64), default='')
    ep_name = Column(String(64), default='')
    prompt_tokens = Column(Integer, default=0)
    completion_tokens = Column(Integer, default=0)
    total_tokens = Column(Integer, default=0)
    ok = Column(Integer, default=1)
    org_id = Column(Integer, default=0, index=True)
