"""FastAPI 鉴权依赖：从 Bearer token 解析当前用户"""
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session
from .db import get_db
from .auth_models import User
from .security import decode_token

def _extract_token(request: Request, token: str='') -> str:
    """优先 Authorization header，其次 query 参数（兼容 WebSocket/简单调用）"""
    auth = request.headers.get('Authorization', '')
    if auth.startswith('Bearer '):
        return auth[7:]
    return token or request.query_params.get('token', '')

def _user_from_token(token: str, db: Session):
    if not token:
        return None
    payload = decode_token(token)
    if not payload:
        return None
    return db.get(User, int(payload.get('sub', 0)))

def get_current_user(request: Request, token: str='', db: Session=Depends(get_db)) -> User:
    """强制登录依赖：注入到受保护路由"""
    tk = _extract_token(request, token)
    u = _user_from_token(tk, db)
    if not u:
        raise HTTPException(401, '未登录或令牌失效')
    if not u.is_active:
        raise HTTPException(403, '账号已被禁用')
    return u

def get_optional_user(request: Request, token: str='', db: Session=Depends(get_db)):
    """可选登录：未登录返回 None（用于兼容早期无鉴权调用）"""
    tk = _extract_token(request, token)
    return _user_from_token(tk, db)

def require_admin(user: User=Depends(get_current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(403, '需要管理员权限')
    return user

def require_perm(perm: str):
    """RBAC 权限点校验工厂：require_perm('exec_approve')。admin 恒通过。"""
    from .rbac import has_perm

    def _dep(user: User=Depends(get_current_user)) -> User:
        if not has_perm(user, perm):
            from .rbac import effective_role, ROLE_LABELS
            raise HTTPException(403, f'当前角色（{ROLE_LABELS.get(effective_role(user), effective_role(user))}）缺少权限：{perm}')
        return user
    return _dep
_FEATURE_MIN_EDITION = {'multitenant': '企业版', 'asset_discovery': '企业版'}

def require_feature(name: str):
    """版本功能门禁工厂：require_feature('anomaly')。

    社区版访问付费功能 → 403 + 升级引导（与前端 PRO 角标/navTo 拦截一致）。
    交付版本由服务端核验功能。
    """

    def _dep(user: User=Depends(get_current_user)) -> User:
        from .enterprise import feature_enabled
        if not feature_enabled(name):
            min_ed = _FEATURE_MIN_EDITION.get(name, '专业版')
            raise HTTPException(403, f'「{name}」是{min_ed}功能。激活 License 即可解锁（系统设置 → License 授权，本机机器码可直接复制给供应商）。')
        return user
    return _dep
