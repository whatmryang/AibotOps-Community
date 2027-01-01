"""用户管理路由（RBAC）：列表/创建/改角色/启停/重置密码/删除

权限：user_manage（admin 或授权角色）。安全规则：
- 不能改自己的角色/停用自己/删自己（防自锁）
- 非 admin 角色不能创建/提升 admin（防提权）
- 所有操作写审计
"""
import secrets
import re
from sqlalchemy import or_, case
from sqlalchemy.exc import IntegrityError
from .orgs import user_org_id, is_platform_admin
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from ..db import get_db
from ..deps import require_perm, get_current_user
from ..models import AuditLog
from ..auth_models import User
from ..rbac import ROLES, ROLE_LABELS, PERMS, ROLE_PERMS, effective_role
from ..security import hash_password, make_verify_token
from ..email_util import send_verify_email
router = APIRouter(prefix='/api/users', tags=['users'], dependencies=[Depends(require_perm('user_manage'))])

def _brief(u: User) -> dict:
    return {'id': u.id, 'username': u.username, 'email': u.email, 'role': effective_role(u), 'is_admin': bool(u.is_admin), 'is_active': bool(u.is_active), 'source': u.source, 'org_id': getattr(u, 'org_id', 1) or 1, 'email_verified': bool(u.email_verified), 'last_login_at': u.last_login_at.isoformat() if u.last_login_at else None, 'created_at': u.created_at.isoformat() if u.created_at else None}

def _visible_user_q(db: Session, me: User):
    """平台管理员看所有用户；租户管理员只看本租户"""
    from .orgs import is_platform_admin, user_org_id
    q = db.query(User)
    if not is_platform_admin(me):
        q = q.filter(User.org_id == user_org_id(me))
    return q

def _editable(db, me, uid, expected='', reset=False):
    rows = _visible_user_q(db, me).filter(User.id.in_([uid, me.id])).order_by(User.id).with_for_update().populate_existing().all()
    actors = {r.id: r for r in rows}
    actor = actors.get(me.id)
    if not actor or not actor.is_active or effective_role(actor) != 'admin':
        raise HTTPException(403, '账号权限已变化，请重新登录')
    u = actors.get(uid)
    if not u or (not is_platform_admin(actor) and user_org_id(actor) != user_org_id(u)):
        raise HTTPException(404, '用户不存在')
    if u.id == actor.id and (not reset):
        raise HTTPException(400, '不能停用、删除自己或修改自己的角色')
    if u.id != actor.id and effective_role(u) == 'admin' and (not is_platform_admin(actor)):
        raise HTTPException(403, '仅平台管理员可以管理其他管理员')
    if expected and expected != _version(u):
        raise HTTPException(409, '该用户已被修改，请刷新后核对')
    return u

def _version(u):
    return f"{u.id}.{user_org_id(u)}.{effective_role(u)}.{int(bool(u.is_active))}.{(u.created_at.isoformat() if u.created_at else '')}"

def _audit(db, me, u, action, detail=''):
    db.add(AuditLog(org_id=user_org_id(u), action='user.' + action, actor_type='human', user_id=me.username[:64], target=u.username, detail=f'uid={u.id} org={user_org_id(u)} ' + detail))

@router.get('')
def list_users(q: str='', me: User=Depends(get_current_user), db: Session=Depends(get_db), page: int=0, limit: int=30, role: str='', state: str='', org: int=0):
    query = _visible_user_q(db, me)
    if org:
        query = query.filter(User.org_id == org)
    if q.strip():
        key = q.strip()[:120]
        query = query.filter(or_(User.username.contains(key, autoescape=True), User.email.contains(key, autoescape=True)))
    if role:
        if role not in ROLES:
            raise HTTPException(400, '未知角色')
        eff = case((User.is_admin.is_(True), 'admin'), (User.role.in_(ROLES), User.role), else_='viewer')
        query = query.filter(eff == role)
    if state == 'enabled':
        query = query.filter(User.is_active.is_(True))
    elif state == 'disabled':
        query = query.filter(User.is_active.isnot(True))
    elif state == 'never':
        query = query.filter(User.last_login_at.is_(None))
    elif state == 'unverified':
        query = query.filter(User.email_verified.isnot(True))
    elif state:
        raise HTTPException(400, '未知状态')
    if page < 1:
        return [_brief(u) for u in query.order_by(User.id).all()]
    size = min(100, max(1, limit))
    total = query.count()
    page = min(page, max(1, (total + size - 1) // size))
    rows = query.order_by(User.id.desc()).offset((page - 1) * size).limit(size)
    return dict(total=total, page=page, items=[dict(_brief(u), version=_version(u)) for u in rows])

@router.get('/roles')
def list_roles():
    return {'roles': [{'role': r, 'label': ROLE_LABELS[r], 'perms': sorted(ROLE_PERMS[r])} for r in ROLES], 'all_perms': list(PERMS)}

class UserCreateIn(BaseModel):
    username: str
    email: str
    password: str = ''
    role: str = 'viewer'
    send_verify: bool = True

@router.post('')
def create_user(body: UserCreateIn, me: User=Depends(get_current_user), db: Session=Depends(get_db)):
    _editable(db, me, me.id, reset=True)
    username = body.username.strip()
    email = body.email.strip().lower()
    from .orgs import user_org_id, is_platform_admin
    if not 3 <= len(username) <= 20:
        raise HTTPException(400, '用户名长度需 3-20 字符')
    if body.role not in ROLES:
        raise HTTPException(400, f'角色必须是 {ROLES} 之一')
    if body.role == 'admin' and (not is_platform_admin(me)):
        raise HTTPException(403, '只有平台管理员能创建管理员账号')
    if db.query(User).filter((User.username == username) | (User.email == email)).first():
        raise HTTPException(409, '用户名或邮箱已存在')
    if len(email) > 120 or not re.fullmatch('[^@\\s]+@[^@\\s]+\\.[^@\\s]+', email):
        raise HTTPException(400, '请输入有效邮箱')
    if body.password and (len(body.password) > 128 or len(body.password.strip()) < 10):
        raise HTTPException(400, '密码需 10 至 128 位')
    pw = body.password or secrets.token_urlsafe(18)
    u = User(username=username, email=email, role=body.role, is_admin=body.role == 'admin', source='local', org_id=user_org_id(me))
    u.password_hash = hash_password(pw)
    u.api_key = 'sk-' + secrets.token_hex(24)
    if body.send_verify:
        u.verification_token = make_verify_token()
    db.add(u)
    try:
        db.flush()
        _audit(db, me, u, 'create', f'role={body.role}')
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, '用户名或邮箱已存在')
    db.refresh(u)
    emailed = False
    if body.send_verify and u.verification_token:
        try:
            emailed, _ = send_verify_email(username, email, u.verification_token)
        except Exception:
            emailed = False
    out = _brief(u)
    if not body.password:
        out['initial_password'] = pw
    out['verify_emailed'] = emailed
    return out

class UserPatchIn(BaseModel):
    role: str | None = None
    is_active: bool | None = None
    expected: str = ''

@router.put('/{uid}')
def update_user(uid: int, body: UserPatchIn, me: User=Depends(get_current_user), db: Session=Depends(get_db)):
    u = _editable(db, me, uid, body.expected)
    old = (effective_role(u), bool(u.is_active))
    if body.role is not None:
        if body.role not in ROLES:
            raise HTTPException(400, f'角色必须是 {ROLES} 之一')
        if (body.role == 'admin' or effective_role(u) == 'admin') and (not is_platform_admin(me)):
            raise HTTPException(403, '只有平台管理员能授予/收回管理员角色')
        u.role = body.role
        u.is_admin = body.role == 'admin'
    if body.is_active is not None:
        u.is_active = body.is_active
    now = (effective_role(u), bool(u.is_active))
    if old == now:
        raise HTTPException(400, '用户状态没有变化')
    _audit(db, me, u, 'update', f'role={old[0]} -> {now[0]}, active={old[1]} -> {now[1]}')
    db.commit()
    return _brief(u)

class ResetPwIn(BaseModel):
    new_password: str
    expected: str = ''

@router.post('/{uid}/reset-password')
def reset_password(uid: int, body: ResetPwIn, me: User=Depends(get_current_user), db: Session=Depends(get_db)):
    u = _editable(db, me, uid, body.expected, reset=True)
    if len(body.new_password) > 128 or len(body.new_password.strip()) < 10:
        raise HTTPException(400, '密码需 10 至 128 位')
    u.password_hash = hash_password(body.new_password)
    _audit(db, me, u, 'reset_password')
    db.commit()
    return {'ok': True}

@router.delete('/{uid}')
def delete_user(uid: int, me: User=Depends(get_current_user), db: Session=Depends(get_db), expected: str=''):
    u = _editable(db, me, uid, expected)
    if u.source == 'cnaibot':
        raise HTTPException(400, '导入用户请使用停用')
    if u.is_active:
        raise HTTPException(409, '删除前请先停用账号')
    _audit(db, me, u, 'delete', f'role={effective_role(u)}')
    db.delete(u)
    db.commit()
    return {'ok': True}
