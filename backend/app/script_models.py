"""运维脚本库模型：可复用脚本沉淀（人工/AI 编写），执行仍走 risk.py 同一闸门"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean
from .db import Base

class ScriptItem(Base):
    """运维脚本

    category: inspect(巡检查看) | deploy(部署发布) | backup(备份) | restore(恢复)
              | cleanup(清理) | security(安全加固) | other
    risk_level: read | change | danger | blocked —— 创建/编辑时由 risk.classify 自动算，
                只作展示与筛选参考；真正执行时仍以 exec 流水线实时分级为准（不可绕过）。
    reviewed: AI 生成的脚本强制 False（界面"AI待审"黄标），人工审核后才可被执行入口使用
              —— 与 WAF AI 建规则 / 知识库 AI 卡片同一安全模式。
    """
    __tablename__ = 'script_items'
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, default=1, index=True)
    name = Column(String(128), nullable=False)
    category = Column(String(16), default='other', index=True)
    description = Column(String(512), default='')
    content = Column(Text, nullable=False)
    risk_level = Column(String(16), default='change')
    risk_reason = Column(String(255), default='')
    asset_types = Column(String(64), default='linux')
    tags = Column(String(255), default='')
    created_by = Column(String(64), default='')
    reviewed = Column(Boolean, default=True)
    use_count = Column(Integer, default=0)
    enabled = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class ScriptRunLog(Base):
    """脚本执行记录（关联 ExecJob，便于"这个脚本上次在哪台跑的、结果如何"）"""
    __tablename__ = 'script_run_logs'
    id = Column(Integer, primary_key=True)
    script_id = Column(Integer, index=True)
    job_id = Column(Integer, index=True)
    host_count = Column(Integer, default=0)
    actor = Column(String(64), default='')
    created_at = Column(DateTime, default=datetime.utcnow)
