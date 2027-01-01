"""配置备份数据模型：主机关键配置定期快照 + 变更 diff 审计

治理审计卖点：谁的配置在什么时候改了什么，平台自动留痕。
快照存本地 data/backups/{host_id}/{snapshot_ts}/（gitignore 已挡 data/）。
"""
from datetime import datetime
from sqlalchemy import Column, Integer, BigInteger, String, Text, DateTime, Boolean
from .db import Base

class BackupPolicy(Base):
    """备份策略：哪些主机、哪些路径、多久一次、保留几份"""
    __tablename__ = 'backup_policies'
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, default=1, index=True)
    name = Column(String(128), nullable=False)
    host_ids = Column(String(512), default='')
    paths = Column(Text, default='')
    interval_hours = Column(Integer, default=24)
    keep = Column(Integer, default=7)
    diff_notify = Column(Boolean, default=True)
    channels = Column(String(255), default='')
    ai_review = Column(Boolean, default=False)
    enabled = Column(Boolean, default=True)
    last_run_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

class ConfigSnapshot(Base):
    """一次快照记录（文件内容存磁盘，这里存元数据+变更摘要）"""
    __tablename__ = 'config_snapshots'
    id = Column(Integer, primary_key=True)
    policy_id = Column(Integer, index=True)
    host_id = Column(Integer, index=True)
    host_name = Column(String(64), default='')
    rel_dir = Column(String(255), default='')
    file_count = Column(Integer, default=0)
    total_bytes = Column(BigInteger, default=0)
    files_json = Column(Text, default='')
    changed = Column(Boolean, default=False)
    diff_summary = Column(Text, default='')
    ai_review = Column(Text, default='')
    status = Column(String(16), default='done')
    error = Column(String(500), default='')
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
