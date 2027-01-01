"""租户（组织）模型：多租户隔离的根。

约定：
- id=1 是内置"默认租户"，不可删；单租户部署时所有用户/资产都在 org 1，行为与从前完全一致
- User.org_id / Host.org_id 等字段 Phase 1 已预埋（默认 1），本模块开始真正启用
- 平台管理员（is_admin）跨租户可见可管；租户内用户只见本租户资产
"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Boolean
from .db import Base
DEFAULT_ORG_ID = 1

class Organization(Base):
    __tablename__ = 'orgs'
    id = Column(Integer, primary_key=True)
    name = Column(String(128), nullable=False)
    code = Column(String(64), unique=True, nullable=False)
    remark = Column(String(255), default='')
    max_hosts = Column(Integer, default=50)
    token_quota_month = Column(Integer, default=0)
    enabled = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

def ensure_default_org(db):
    """内置默认租户（幂等，startup 调用）"""
    org = db.get(Organization, DEFAULT_ORG_ID)
    if not org:
        org = Organization(id=DEFAULT_ORG_ID, name='默认租户', code='default', remark='内置租户，单租户部署时所有数据归属此处', max_hosts=0)
        db.add(org)
        db.commit()
    return org
