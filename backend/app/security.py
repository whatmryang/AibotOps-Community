"""安全模块：werkzeug 密码哈希（与 cnaibot 兼容）+ JWT 签发校验"""
import os
import time
from datetime import datetime, timedelta, timezone
import jwt
from werkzeug.security import generate_password_hash, check_password_hash
from .config import DATA_DIR
_JWT_KEY_FILE = DATA_DIR / 'jwt.key'
TOKEN_TTL = int(os.getenv('AIBOTOPS_TOKEN_TTL', str(7 * 24 * 3600)))
ALGO = 'HS256'

def _jwt_secret() -> str:
    if (env := os.getenv('AIBOTOPS_JWT_SECRET')):
        return env
    if _JWT_KEY_FILE.exists():
        return _JWT_KEY_FILE.read_text(encoding='utf-8').strip()
    import secrets
    key = secrets.token_hex(32)
    _JWT_KEY_FILE.write_text(key, encoding='utf-8')
    try:
        os.chmod(_JWT_KEY_FILE, 384)
    except OSError:
        pass
    return key

def hash_password(pw: str) -> str:
    return generate_password_hash(pw)

def verify_password(pw: str, pw_hash: str) -> bool:
    try:
        return check_password_hash(pw_hash, pw)
    except Exception:
        return False

def create_token(user) -> dict:
    now = datetime.now(timezone.utc)
    payload = {'sub': str(user.id), 'username': user.username, 'email': user.email, 'is_admin': bool(user.is_admin), 'perms': user.perms(), 'iat': int(now.timestamp()), 'exp': int((now + timedelta(seconds=TOKEN_TTL)).timestamp())}
    token = jwt.encode(payload, _jwt_secret(), algorithm=ALGO)
    return {'access_token': token, 'token_type': 'bearer', 'expires_in': TOKEN_TTL}

def decode_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, _jwt_secret(), algorithms=[ALGO])
    except jwt.PyJWTError:
        return None

def make_verify_token() -> str:
    """邮箱验证 token：<random>.<expiry_ts>，与 cnaibot 格式一致，24h 有效"""
    import secrets
    return f'{secrets.token_urlsafe(32)}.{int(time.time()) + 24 * 3600}'

def verify_token_valid(token: str) -> bool:
    try:
        _, exp = token.rsplit('.', 1)
        return int(exp) > time.time()
    except (ValueError, AttributeError):
        return False
