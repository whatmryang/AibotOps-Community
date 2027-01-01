"""资产自动发现模型：网段扫描任务 + 发现的资产"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Boolean
from .db import Base

class DiscoveryScan(Base):
    """一次网段扫描任务"""
    __tablename__ = 'discovery_scans'
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, default=1, index=True)
    cidr = Column(String(64), nullable=False)
    ports = Column(String(255), default='')
    status = Column(String(16), default='running')
    total_ips = Column(Integer, default=0)
    scanned_ips = Column(Integer, default=0)
    found = Column(Integer, default=0)
    error = Column(String(255), default='')
    created_at = Column(DateTime, default=datetime.utcnow)
    finished_at = Column(DateTime, nullable=True)
    created_by = Column(String(64), default='')

class DiscoveredAsset(Base):
    """扫描发现的资产（未纳管）"""
    __tablename__ = 'discovered_assets'
    id = Column(Integer, primary_key=True)
    scan_id = Column(Integer, index=True)
    ip = Column(String(64), nullable=False, index=True)
    open_ports = Column(String(255), default='')
    guess_type = Column(String(16), default='')
    status = Column(String(16), default='new')
    host_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
