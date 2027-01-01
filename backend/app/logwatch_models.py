"""日志监控数据模型：日志盯防规则 + 命中记录"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean
from .db import Base

class LogWatchRule(Base):
    """日志关键字盯防规则：定时增量读取主机日志，正则命中即告警"""
    __tablename__ = 'logwatch_rules'
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, default=1, index=True)
    name = Column(String(128), nullable=False)
    host_ids = Column(String(512), default='')
    log_paths = Column(String(1024), default='')
    pattern = Column(String(512), nullable=False)
    severity = Column(String(16), default='high')
    interval = Column(Integer, default=120)
    max_hits_per_alert = Column(Integer, default=20)
    channels = Column(String(255), default='')
    ai_analyze = Column(Boolean, default=True)
    enabled = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

class LogWatchCursor(Base):
    """每(规则,主机,日志文件)的读取游标：行数基线，实现增量读取"""
    __tablename__ = 'logwatch_cursors'
    id = Column(Integer, primary_key=True)
    rule_id = Column(Integer, index=True)
    host_id = Column(Integer, index=True)
    log_path = Column(String(512))
    line_count = Column(Integer, default=0)
    initialized = Column(Boolean, default=False)
    updated_at = Column(DateTime, default=datetime.utcnow)

class LogHit(Base):
    """命中记录"""
    __tablename__ = 'log_hits'
    id = Column(Integer, primary_key=True)
    rule_id = Column(Integer, index=True)
    host_id = Column(Integer, index=True)
    host_name = Column(String(64), default='')
    log_path = Column(String(512), default='')
    lines = Column(Text, default='')
    hit_count = Column(Integer, default=0)
    ai_analysis = Column(Text, default='')
    notified = Column(String(255), default='')
    ts = Column(DateTime, default=datetime.utcnow, index=True)

class LogWatchHealth(Base):
    __tablename__ = 'logwatch_health'
    cursor_id = Column(Integer, primary_key=True, autoincrement=False)
    file_id = Column(String(64), default='')
    backlog = Column(Integer, default=0)
    attempted = Column(DateTime, nullable=True)
    error = Column(String(255), default='')
