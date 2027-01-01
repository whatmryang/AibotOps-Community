"""认证路由：注册、登录、邮箱验证、当前用户、修改密码"""
import re
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session
from ..db import get_db
from ..auth_models import User
from ..deps import get_current_user
from ..security import hash_password, verify_password, create_token, make_verify_token, verify_token_valid, decode_token
from ..email_util import send_verify_email, smtp_ok
router = APIRouter(prefix='/api/auth', tags=['auth'])
EMAIL_RE = re.compile('^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$')

class RegisterIn(BaseModel):
    username: str
    email: str
    password: str
    confirm_password: str = ''

class LoginIn(BaseModel):
    email: str
    password: str

def client_ip(request: Request) -> str:
    xff = request.headers.get('X-Forwarded-For', '')
    ip = xff.split(',')[0].strip() if xff else request.client.host if request.client else ''
    return ip[:45]

@router.post('/register')
def register(body: RegisterIn, request: Request, db: Session=Depends(get_db)):
    from sqlalchemy import text as _lock_sql
    db.execute(_lock_sql('UPDATE orgs SET id=id WHERE id=1'))
    import os
    if db.query(User.id).first() is not None:
        raise HTTPException(403, '此实例已经初始化，请联系本地管理员')
    username = body.username.strip()
    email = body.email.strip().lower()
    password = body.password
    if not username or not email or (not password):
        raise HTTPException(400, '请填写所有字段')
    if not 3 <= len(username) <= 20:
        raise HTTPException(400, '用户名长度需在 3-20 个字符之间')
    if not EMAIL_RE.match(email):
        raise HTTPException(400, '邮箱格式不正确')
    if len(password) < 6:
        raise HTTPException(400, '密码长度至少 6 位')
    if body.confirm_password and password != body.confirm_password:
        raise HTTPException(400, '两次输入的密码不一致')
    if db.query(User).filter(User.username == username).first():
        raise HTTPException(409, '用户名已被注册')
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(409, '该邮箱已注册，请直接登录')
    is_first = db.query(User).count() == 0
    u = User(username=username, email=email, is_admin=is_first, source='local')
    u.password_hash = hash_password(password)
    import secrets
    u.api_key = 'sk-' + secrets.token_hex(24)
    u.email_verified = is_first
    u.verification_token = make_verify_token()
    u.register_ip = client_ip(request)
    db.add(u)
    db.commit()
    db.refresh(u)
    sent, err = send_verify_email(username, email, u.verification_token) if not is_first else (False, '')
    return {'ok': True, 'user_id': u.id, 'email': email, 'email_sent': sent, 'is_first': is_first, 'message': '注册成功，你是首个用户，已自动成为管理员，请直接登录' if is_first else '注册成功，验证邮件已发送' if sent else f'注册成功，但验证邮件发送失败（{err}）', 'smtp_configured': smtp_ok()}

@router.post('/login')
def login(body: LoginIn, request: Request, db: Session=Depends(get_db)):
    email = body.email.strip().lower()
    u = db.query(User).filter(User.email == email).first()
    if not u or not verify_password(body.password, u.password_hash):
        raise HTTPException(401, '邮箱或密码错误')
    if not u.is_active:
        raise HTTPException(403, '账号已被禁用')
    u.login_ip = client_ip(request)
    u.last_login_at = datetime.utcnow()
    db.commit()
    tok = create_token(u)
    return {**tok, 'user': _user_brief(u)}

@router.post('/verify')
def verify_email(body: dict, db: Session=Depends(get_db)):
    token = (body.get('token') or '').strip()
    if not token or not verify_token_valid(token):
        raise HTTPException(400, '验证链接无效或已过期')
    u = db.query(User).filter(User.verification_token == token).first()
    if not u:
        raise HTTPException(404, '验证令牌不存在')
    u.email_verified = True
    u.verification_token = None
    db.commit()
    return {'ok': True, 'message': '邮箱验证成功', 'user': _user_brief(u)}

@router.post('/resend-verify')
def resend_verify(body: dict, db: Session=Depends(get_db)):
    email = (body.get('email') or '').strip().lower()
    u = db.query(User).filter(User.email == email).first()
    if not u:
        raise HTTPException(404, '用户不存在')
    if u.email_verified:
        return {'ok': True, 'message': '邮箱已验证，无需重复操作'}
    u.verification_token = make_verify_token()
    db.commit()
    sent, err = send_verify_email(u.username, u.email, u.verification_token)
    if not sent:
        raise HTTPException(502, f'邮件发送失败：{err}')
    return {'ok': True, 'message': '验证邮件已重新发送'}

@router.get('/me')
def me(user: User=Depends(get_current_user)):
    """通过 Authorization header 的 Bearer token 取当前用户"""
    return _user_brief(user)

@router.post('/change-password')
def change_password(body: dict, db: Session=Depends(get_db)):
    from ..deps import _user_from_token
    token = body.get('token', '')
    u = _user_from_token(token, db)
    if not u:
        raise HTTPException(401, '未登录或令牌失效')
    if not verify_password(body.get('old_password', ''), u.password_hash):
        raise HTTPException(400, '原密码错误')
    new_pw = body.get('new_password', '')
    if len(new_pw) < 6:
        raise HTTPException(400, '新密码至少 6 位')
    u.password_hash = hash_password(new_pw)
    db.commit()
    return {'ok': True, 'message': '密码已修改'}

def _user_brief(u: User) -> dict:
    from ..rbac import effective_role, role_perms
    from .orgs import user_org_id, is_platform_admin
    return {'id': u.id, 'username': u.username, 'email': u.email, 'is_admin': u.is_admin, 'email_verified': u.email_verified, 'role': effective_role(u), 'perms': sorted(role_perms(u)), 'permissions': u.perms(), 'balance': u.balance, 'source': u.source, 'is_active': u.is_active, 'org_id': user_org_id(u), 'is_platform_admin': is_platform_admin(u), 'api_key_masked': u.api_key[:6] + '****' + u.api_key[-4:] if u.api_key else None}
