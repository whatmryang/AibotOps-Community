"""服务拨测数据模型：拨测项 + 拨测结果时序"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, Float, Boolean
from .db import Base

class ServiceCheck(Base):
    __tablename__ = 'service_checks'
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, default=1, index=True)
    name = Column(String(128), nullable=False)
    kind = Column(String(8), nullable=False)
    target = Column(String(512), nullable=False)
    interval = Column(Integer, default=60)
    timeout = Column(Integer, default=5)
    expect_keyword = Column(String(128), default='')
    ssl_warn_days = Column(Integer, default=14)
    fail_threshold = Column(Integer, default=2)
    channels = Column(String(255), default='')
    enabled = Column(Boolean, default=True)
    last_status = Column(String(8), default='')
    last_latency_ms = Column(Float, default=0)
    last_ssl_days = Column(Integer, nullable=True)
    last_detail = Column(String(255), default='')
    last_check_at = Column(DateTime, nullable=True)
    consecutive_fails = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)

class ServiceResult(Base):
    __tablename__ = 'service_results'
    id = Column(Integer, primary_key=True)
    service_id = Column(Integer, index=True)
    ts = Column(DateTime, default=datetime.utcnow, index=True)
    status = Column(String(8), default='')
    latency_ms = Column(Float, default=0)
    ssl_days = Column(Integer, nullable=True)
    detail = Column(String(255), default='')
