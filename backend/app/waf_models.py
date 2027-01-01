"""WAF 数据模型：站点、规则、攻击事件"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean, Float
from .db import Base

class WafSite(Base):
    __tablename__ = 'waf_sites'
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, default=1, index=True)
    domain = Column(String(128), nullable=False)
    upstream = Column(String(255), nullable=False)
    mode = Column(String(16), default='monitor')
    cc_enabled = Column(Boolean, default=True)
    cc_limit = Column(Integer, default=120)
    cc_ban_seconds = Column(Integer, default=600)
    ddos_enabled = Column(Boolean, default=True)
    ddos_rps = Column(Integer, default=15)
    ddos_ban_seconds = Column(Integer, default=300)
    enabled = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

class WafRule(Base):
    __tablename__ = 'waf_rules'
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, default=1, index=True)
    site_id = Column(Integer, default=0, index=True)
    name = Column(String(128), nullable=False)
    rule_type = Column(String(16), nullable=False)
    category = Column(String(16), default='advanced')
    pattern = Column(Text, default='')
    target = Column(String(32), default='auto')
    action = Column(String(16), default='block')
    score = Column(Integer, default=10)
    severity = Column(String(16), default='high')
    enabled = Column(Boolean, default=True)
    builtin = Column(Boolean, default=False)
    created_by = Column(String(16), default='human')
    created_at = Column(DateTime, default=datetime.utcnow)

class WafEvent(Base):
    __tablename__ = 'waf_events'
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, default=1, index=True)
    site_id = Column(Integer, index=True)
    ts = Column(DateTime, default=datetime.utcnow, index=True)
    client_ip = Column(String(45), index=True)
    method = Column(String(8), default='')
    uri = Column(String(512), default='')
    ua = Column(String(255), default='')
    rule_id = Column(Integer, default=0)
    rule_name = Column(String(128), default='')
    rule_type = Column(String(16), default='')
    rule_category = Column(String(16), default='')
    matched = Column(String(512), default='')
    action = Column(String(16), default='')
    score = Column(Integer, default=0)
