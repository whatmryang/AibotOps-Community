"""Phase4 模型：定时任务(CronTask/TaskRun)"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean
from .db import Base

class CronTask(Base):
    """定时任务：cron 表达式驱动，在目标主机批量执行脚本。
    安全模型与人工任务一致：提交时做风险分级——
    read 自动执行；change/danger 生成 pending 执行任务等人工审批（不会自动跑危险命令）。
    """
    __tablename__ = 'cron_tasks'
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, default=1, index=True)
    name = Column(String(128), nullable=False)
    script = Column(Text, nullable=False)
    host_ids = Column(String(255), nullable=False)
    cron_expr = Column(String(64), nullable=False)
    risk_level = Column(String(16), default='read')
    enabled = Column(Boolean, default=True)
    last_run_at = Column(DateTime, default=None)
    last_status = Column(String(16), default='')
    created_by = Column(String(64), default='')
    created_at = Column(DateTime, default=datetime.utcnow)

class TaskRun(Base):
    """定时任务每次运行记录"""
    __tablename__ = 'task_runs'
    id = Column(Integer, primary_key=True)
    task_id = Column(Integer, index=True)
    ts = Column(DateTime, default=datetime.utcnow, index=True)
    status = Column(String(16), default='')
    job_id = Column(Integer, default=0)
    summary = Column(String(512), default='')
