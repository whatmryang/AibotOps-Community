"""租户管理路由（仅平台管理员）+ 租户范围工具函数"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from ..db import get_db
from ..deps import get_current_user
from ..models import Host, AuditLog
from ..auth_models import User
from ..org_models import Organization, DEFAULT_ORG_ID

def require_platform_admin(user: User=Depends(get_current_user)) -> User:
    """租户管理仅平台管理员（默认租户 admin）可操作，租户内 admin 也不行"""
    if not user.is_admin or (getattr(user, 'org_id', 1) or 1) != DEFAULT_ORG_ID:
        from fastapi import HTTPException as _H
        raise _H(403, '租户管理仅平台管理员可操作')
    return user
router = APIRouter(prefix='/api/orgs', tags=['orgs'], dependencies=[Depends(require_platform_admin)])
quota_router = APIRouter(prefix='/api/orgs', tags=['orgs'])

def user_org_id(user: User) -> int:
    return getattr(user, 'org_id', None) or DEFAULT_ORG_ID

def is_platform_admin(user: User) -> bool:
    """平台管理员：is_admin 且属于默认租户（跨租户管理权）"""
    return bool(getattr(user, 'is_admin', False)) and user_org_id(user) == DEFAULT_ORG_ID

def visible_host_ids(db: Session, user: User) -> list[int] | None:
    """该用户可见的主机 id 列表；平台管理员返回 None（=不过滤）"""
    if is_platform_admin(user):
        return None
    rows = db.query(Host.id).filter(Host.org_id == user_org_id(user)).all()
    return [r[0] for r in rows]

def get_host_scoped(db: Session, user: User, host_id: int) -> Host:
    """取主机并校验租户归属；跨租户按 404 处理（不泄露存在性）"""
    h = db.get(Host, host_id)
    if not h:
        raise HTTPException(404, '主机不存在')
    if not is_platform_admin(user) and (h.org_id or DEFAULT_ORG_ID) != user_org_id(user):
        raise HTTPException(404, '主机不存在')
    return h

@quota_router.get('/my/quota')
def my_quota(me: User=Depends(get_current_user), db: Session=Depends(get_db)):
    """当前用户所属租户的 token 配额状态（普通用户可见，前端顶栏/控制台提示用）"""
    from ..token_quota import quota_status
    org_id = getattr(me, 'org_id', None) or DEFAULT_ORG_ID
    return quota_status(db, org_id)
