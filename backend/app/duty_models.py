"""值班排班模型：轮值表 + 换班记录"""
from datetime import datetime, date
from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean
from .db import Base

class DutyRoster(Base):
    """轮值表：成员按顺序轮转（按天/按周）

    members: JSON 数组 [{"name": "张三", "phone": "138...", "email": "..."}]
    rotation: day | week
    start_date: 轮转起点（该日为 members[0]）
    指定主机范围不做——值班是全平台级；多张轮值表并存时用 enabled 区分。
    """
    __tablename__ = 'duty_rosters'
    id = Column(Integer, primary_key=True)
    name = Column(String(128), nullable=False)
    members = Column(Text, default='[]')
    rotation = Column(String(8), default='day')
    start_date = Column(DateTime, nullable=False)
    enabled = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    created_by = Column(String(64), default='')

class DutyOverride(Base):
    """单日换班：覆盖某天的值班人（临时调班）"""
    __tablename__ = 'duty_overrides'
    id = Column(Integer, primary_key=True)
    roster_id = Column(Integer, index=True)
    duty_date = Column(DateTime, nullable=False, index=True)
    member_name = Column(String(64), nullable=False)
    member_phone = Column(String(32), default='')
    reason = Column(String(255), default='')
    created_at = Column(DateTime, default=datetime.utcnow)
