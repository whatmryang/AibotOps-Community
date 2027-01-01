"""安全中心数据模型（secmon 移植 P1）

设计：Documents/devops/AibotOps安全监控移植设计方案.md v1.1
- 安全事件走 sec_events 独立表（差分/事件型规则，不塞阈值型 AlertRule）
- 通知/AI初诊/静默/维护窗口/值班复用 monitor 管线
- 全部表 org_id 隔离；首轮只建基线不告警（sec_baselines kv）
"""
import json
from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean, UniqueConstraint
from .db import Base

class SecEvent(Base):
    """安全事件（H4-H14 / L1-L9 …）。同源去重：dedup_key 相同的 open 事件合并计数。"""
    __tablename__ = 'sec_events'
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, default=1, index=True)
    host_id = Column(Integer, index=True)
    rule = Column(String(16), index=True)
    level = Column(String(8), default='yellow')
    obj = Column(String(255), default='')
    detail = Column(Text, default='')
    evidence = Column(Text, default='')
    geo = Column(String(64), default='')
    dedup_key = Column(String(255), default='', index=True)
    status = Column(String(16), default='open', index=True)
    fire_count = Column(Integer, default=1)
    last_fire_at = Column(DateTime, nullable=True)
    suppressed = Column(Boolean, default=False)
    notified = Column(String(255), default='')
    ai_diagnosis = Column(Text, default='')
    ai_diagnosis_status = Column(String(16), default='')
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

class SecBaseline(Base):
    """kv 基线：users:/admins:/tasks:/ports:/uid0:/cron: 等。首轮只建基线不告警。"""
    __tablename__ = 'sec_baselines'
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, default=1, index=True)
    host_id = Column(Integer, index=True)
    kind = Column(String(32), nullable=False)
    value = Column(Text, default='')
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    __table_args__ = (UniqueConstraint('host_id', 'kind', name='uq_sec_baseline_host_kind'),)

class SecBanLedger(Base):
    """封禁台账（P3 处置引擎写入；P1 建表+探针回读对账展示）。白名单命中也落台账说明。"""
    __tablename__ = 'sec_ban_ledger'
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, default=1, index=True)
    host_id = Column(Integer, index=True)
    ip = Column(String(64), index=True)
    action = Column(String(16), default='')
    state = Column(String(16), default='active')
    source = Column(String(16), default='auto')
    event_id = Column(Integer, nullable=True)
    note = Column(String(255), default='')
    ts = Column(DateTime, default=datetime.utcnow, index=True)
    lifted_at = Column(DateTime, nullable=True)
    lifted_by = Column(String(64), default='')

class SecHandle(Base):
    """处置状态机流水：open→claimed→handled/fp。handled/fp 强制结论非空（API层校验）。"""
    __tablename__ = 'sec_handle'
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, default=1, index=True)
    event_id = Column(Integer, index=True)
    state = Column(String(16), nullable=False)
    by = Column(String(64), default='')
    note = Column(Text, default='')
    ts = Column(DateTime, default=datetime.utcnow, index=True)
DEFAULT_WHITELIST = ['127.0.0.0/8', '10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', '169.254.0.0/16', '100.64.0.0/10', '100.100.0.0/16', '::1']
DEFAULT_RULE_ENABLED = {'H4': True, 'H5': True, 'H6': True, 'H7': True, 'H8': True, 'H10': True, 'H11': True, 'H12': True, 'H13': True, 'H14': True, 'L1': True, 'L2': True, 'L3': True, 'L4': True, 'L5': True, 'L6': True, 'L7': True, 'L8': True, 'L9': True}

class SecProbeCfg(Base):
    """每主机探针配置。rule_enabled/rule_sms/whitelists 存 JSON 文本。"""
    __tablename__ = 'sec_probe_cfg'
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, default=1, index=True)
    host_id = Column(Integer, unique=True, index=True)
    enabled = Column(Boolean, default=True)
    interval = Column(Integer, default=300)
    rule_enabled = Column(Text, default='')
    rule_sms = Column(Text, default='')
    whitelists = Column(Text, default='')
    mute_until = Column(DateTime, nullable=True)
    channels = Column(String(255), default='')
    ai_diagnose = Column(Boolean, default=True)
    auto_ban = Column(Boolean, default=True)
    last_probe_at = Column(DateTime, nullable=True)
    last_status = Column(String(16), default='')
    last_error = Column(String(255), default='')
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

def _jload(s: str, default):
    try:
        v = json.loads(s) if s else None
        return v if v is not None else default
    except Exception:
        return default

def cfg_rule_on(cfg: SecProbeCfg, rule: str) -> bool:
    m = _jload(cfg.rule_enabled, {})
    return bool(m.get(rule, DEFAULT_RULE_ENABLED.get(rule, True)))

def cfg_whitelist(cfg: SecProbeCfg) -> list:
    return _jload(cfg.whitelists, None) or list(DEFAULT_WHITELIST)

def ensure_cfg(db, host) -> SecProbeCfg:
    """取或建每主机配置；新增规则键合并进已有配置（防旧配置覆盖新默认静默失效）。"""
    cfg = db.query(SecProbeCfg).filter(SecProbeCfg.host_id == host.id).first()
    if not cfg:
        cfg = SecProbeCfg(org_id=getattr(host, 'org_id', 1) or 1, host_id=host.id, rule_enabled=json.dumps(DEFAULT_RULE_ENABLED), whitelists=json.dumps(DEFAULT_WHITELIST))
        db.add(cfg)
        db.commit()
        db.refresh(cfg)
        return cfg
    m = _jload(cfg.rule_enabled, {})
    missing = {k: v for k, v in DEFAULT_RULE_ENABLED.items() if k not in m}
    if missing:
        m.update(missing)
        cfg.rule_enabled = json.dumps(m)
        db.commit()
    return cfg
