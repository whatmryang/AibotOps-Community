"""用户与认证数据模型（schema 对齐 cnaibot，密码用同款 werkzeug 哈希，便于导入复用）"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, Float
from .db import Base

class User(Base):
    __tablename__ = 'users'
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, default=1, index=True)
    username = Column(String(80), unique=True, nullable=False)
    email = Column(String(120), unique=True, nullable=False)
    password_hash = Column(String(256), nullable=False)
    is_admin = Column(Boolean, default=False)
    role = Column(String(16), default='')
    api_key = Column(String(64), unique=True)
    balance = Column(Float, default=1.0)
    is_active = Column(Boolean, default=True)
    email_verified = Column(Boolean, default=False)
    verification_token = Column(String(120), unique=True)
    permissions = Column(String(500), default='ai_ops,ai_chat')
    source = Column(String(16), default='local')
    register_ip = Column(String(45), default='')
    login_ip = Column(String(45), default='')
    last_login_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    def perms(self):
        return [p.strip() for p in (self.permissions or '').split(',') if p.strip()]
