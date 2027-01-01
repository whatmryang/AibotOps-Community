"""Web 终端会话模型：录制留痕（等保要求运维操作可追溯）"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Boolean, BigInteger
from .db import Base

class TermSession(Base):
    """一次 Web 终端会话的元信息；逐字记录存 data/term_recordings/sess_{id}.jsonl"""
    __tablename__ = 'term_sessions'
    id = Column(Integer, primary_key=True)
    host_id = Column(Integer, index=True)
    host_name = Column(String(128), default='')
    host_ip = Column(String(64), default='')
    actor = Column(String(64), default='', index=True)
    started_at = Column(DateTime, default=datetime.utcnow, index=True)
    ended_at = Column(DateTime, nullable=True)
    duration_s = Column(Integer, default=0)
    bytes_out = Column(BigInteger, default=0)
    bytes_in = Column(BigInteger, default=0)
    events = Column(Integer, default=0)
    status = Column(String(16), default='open')
    record_path = Column(String(255), default='')
    closed_reason = Column(String(128), default='')
