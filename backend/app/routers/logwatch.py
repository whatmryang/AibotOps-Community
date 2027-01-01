"""日志监控路由：盯防规则 CRUD + 命中记录 + 内置规则模板"""
import threading
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from ..db import get_db
from ..deps import get_current_user, require_perm
from ..models import AuditLog
from ..logwatch_models import LogWatchRule, LogHit
from .. import logwatch_engine
router = APIRouter(prefix='/api/logwatch', tags=['logwatch'], dependencies=[Depends(get_current_user)])
PRESETS = [{'name': 'OOM 内存溢出', 'log_paths': '/var/log/messages,/var/log/syslog,/var/log/kern.log', 'pattern': 'oom-kill|Out of memory|invoked oom', 'severity': 'critical', 'desc': '进程被内核 OOM Killer 杀掉，业务可能已中断'}, {'name': 'SSH 爆破', 'log_paths': '/var/log/secure,/var/log/auth.log', 'pattern': 'Failed password|authentication failure|Invalid user', 'severity': 'high', 'desc': 'SSH 登录失败/爆破尝试'}, {'name': '内核/硬件错误', 'log_paths': '/var/log/messages,/var/log/syslog,/var/log/kern.log', 'pattern': 'kernel panic|I/O error|EXT4-fs error|XFS.*error|segfault', 'severity': 'high', 'desc': '内核异常、磁盘IO错误、段错误'}, {'name': 'systemd 服务崩溃', 'log_paths': '/var/log/messages,/var/log/syslog', 'pattern': 'Failed with result|entered failed state|main process exited', 'severity': 'high', 'desc': 'systemd 托管服务异常退出'}, {'name': 'sudo 提权行为', 'log_paths': '/var/log/secure,/var/log/auth.log', 'pattern': 'sudo:.*COMMAND=', 'severity': 'medium', 'desc': '记录所有 sudo 执行行为，安全审计'}]

class RuleIn(BaseModel):
    name: str
    host_ids: str = ''
    log_paths: str
    pattern: str
    severity: str = 'high'
    interval: int = 120
    max_hits_per_alert: int = 20
    channels: str = ''
    ai_analyze: bool = True
    enabled: bool = True

def _validate(body: RuleIn):
    if not body.name.strip():
        raise HTTPException(400, '名称必填')
    if not body.log_paths.strip():
        raise HTTPException(400, '日志路径必填')
    for p in body.log_paths.split(','):
        p = p.strip()
        if p and (not p.startswith('/')):
            raise HTTPException(400, f'日志路径必须是绝对路径: {p}')
    if not body.pattern.strip():
        raise HTTPException(400, '关键字模式必填')
    if len(body.pattern) > 400:
        raise HTTPException(400, '关键字模式过长（>400字符）')
    if body.severity not in ('critical', 'high', 'medium', 'low'):
        raise HTTPException(400, 'severity 必须是 critical/high/medium/low')
    if not 30 <= body.interval <= 86400:
        raise HTTPException(400, 'interval 需在 30~86400 秒之间')
    import re
    try:
        re.compile(body.pattern)
    except re.error as e:
        raise HTTPException(400, f'正则语法错误: {str(e)[:100]}')

def _brief(r: LogWatchRule):
    return {'id': r.id, 'name': r.name, 'host_ids': r.host_ids, 'log_paths': r.log_paths, 'pattern': r.pattern, 'severity': r.severity, 'interval': r.interval, 'max_hits_per_alert': r.max_hits_per_alert, 'channels': r.channels, 'ai_analyze': r.ai_analyze, 'enabled': r.enabled, 'created_at': r.created_at.isoformat() if r.created_at else None}

class PresetApply(BaseModel):
    name: str = ''
    host_ids: str = ''
    channels: str = ''
    ai_analyze: bool = True

@router.get('/presets')
def list_presets():
    return PRESETS

@router.post('/presets/{idx}/apply', dependencies=[Depends(require_perm('monitor_manage'))])
def apply_preset(idx: int, body: PresetApply=PresetApply(), user=Depends(get_current_user), db: Session=Depends(get_db)):
    """套用内置模板（可带 name/host_ids/channels 覆盖）"""
    if not 0 <= idx < len(PRESETS):
        raise HTTPException(404, '模板不存在')
    p = PRESETS[idx]
    from ..enterprise import feature_limit
    lim = feature_limit('logwatch')
    if lim is not None:
        cnt = db.query(LogWatchRule).count()
        if cnt >= lim:
            raise HTTPException(403, f'社区版日志监控最多 {lim} 条规则（当前 {cnt} 条），激活企业 License 解锁不限条数')
    rule = LogWatchRule(name=body.name or p['name'], host_ids=body.host_ids, log_paths=p['log_paths'], pattern=p['pattern'], severity=p['severity'], channels=body.channels, ai_analyze=body.ai_analyze, org_id=getattr(user, 'org_id', None) or 1)
    db.add(rule)
    who = getattr(user, 'username', '') or ''
    db.add(AuditLog(action='logwatch.create', actor_type='human', user_id=who, target=f"preset:{p['name']}", detail=''))
    db.commit()
    db.refresh(rule)
    return _brief(rule)

@router.get('/rules')
def list_rules(user=Depends(get_current_user), db: Session=Depends(get_db)):
    from .orgs import is_platform_admin, user_org_id
    q = db.query(LogWatchRule)
    if not is_platform_admin(user):
        q = q.filter(LogWatchRule.org_id == user_org_id(user))
    from ..logwatch_models import LogWatchCursor, LogWatchHealth
    from datetime import datetime
    rules = q.order_by(LogWatchRule.id).all()
    records = db.query(LogWatchCursor, LogWatchHealth).outerjoin(LogWatchHealth, LogWatchHealth.cursor_id == LogWatchCursor.id).filter(LogWatchCursor.rule_id.in_([r.id for r in rules])).all()
    lookup = {(c.rule_id, c.host_id, c.log_path): (c, h) for c, h in records}
    now = datetime.utcnow()
    out = []
    for r in rules:
        targets = []
        for host in logwatch_engine.watch_hosts(db, r):
            for path in dict.fromkeys((s.strip() for s in r.log_paths.split(',') if s.strip())):
                c, h = lookup.get((r.id, host.id, path), (None, None))
                ok = c.updated_at if c and c.initialized else None
                err = h.error if h else ''
                left = h.backlog if h else 0
                state = 'off' if not r.enabled else 'error' if err else 'pending' if not ok else 'stale' if (now - ok).total_seconds() > 2 * max(60, r.interval) + 60 else 'behind' if left else 'ok'
                targets.append({'host': host.name, 'path': path, 'status': state, 'error': err, 'last_ok': ok.isoformat() + 'Z' if ok else None, 'backlog': left, 'attempt': h.attempted.isoformat() + 'Z' if h and h.attempted else None})
        out.append({**_brief(r), 'targets': targets})
    return out

def _rule_scoped(db: Session, user, rid: int) -> LogWatchRule:
    from .orgs import is_platform_admin, user_org_id
    r = db.get(LogWatchRule, rid)
    if not r:
        raise HTTPException(404, '规则不存在')
    if not is_platform_admin(user) and (r.org_id or 1) != user_org_id(user):
        raise HTTPException(404, '规则不存在')
    return r

@router.post('/rules', dependencies=[Depends(require_perm('monitor_manage'))])
def create_rule(body: RuleIn, user=Depends(get_current_user), db: Session=Depends(get_db)):
    _validate(body)
    from ..enterprise import feature_limit
    lim = feature_limit('logwatch')
    if lim is not None:
        cnt = db.query(LogWatchRule).count()
        if cnt >= lim:
            raise HTTPException(403, f'社区版日志监控最多 {lim} 条规则（当前 {cnt} 条），激活企业 License 解锁不限条数')
    r = LogWatchRule(**body.model_dump(), org_id=getattr(user, 'org_id', None) or 1)
    db.add(r)
    who = getattr(user, 'username', '') or ''
    db.add(AuditLog(action='logwatch.create', actor_type='human', user_id=who, target=r.name, detail=f'pattern={r.pattern[:100]}'))
    db.commit()
    db.refresh(r)
    return _brief(r)

@router.put('/rules/{rid}', dependencies=[Depends(require_perm('monitor_manage'))])
def update_rule(rid: int, body: RuleIn, user=Depends(get_current_user), db: Session=Depends(get_db)):
    r = _rule_scoped(db, user, rid)
    _validate(body)
    for k, v in body.model_dump().items():
        setattr(r, k, v)
    db.commit()
    return _brief(r)

@router.delete('/rules/{rid}', dependencies=[Depends(require_perm('monitor_manage'))])
def delete_rule(rid: int, user=Depends(get_current_user), db: Session=Depends(get_db)):
    r = _rule_scoped(db, user, rid)
    db.add(AuditLog(action='logwatch.delete', actor_type='human', target=r.name))
    db.delete(r)
    db.commit()
    return {'ok': True}

@router.post('/rules/{rid}/check-now', dependencies=[Depends(require_perm('monitor_manage'))])
def check_now(rid: int, user=Depends(get_current_user), db: Session=Depends(get_db)):
    """立即跑一轮该规则（调试用）"""
    r = _rule_scoped(db, user, rid)
    threading.Thread(target=logwatch_engine.check_rule_once, args=(rid,), daemon=True).start()
    return {'ok': True, 'message': '已触发，稍后查看命中记录'}

@router.get('/hits')
def list_hits(rule_id: int=0, limit: int=50, user=Depends(get_current_user), db: Session=Depends(get_db)):
    from .orgs import is_platform_admin, user_org_id
    q = db.query(LogHit)
    if not is_platform_admin(user):
        my_rule_ids = [r.id for r in db.query(LogWatchRule.id).filter(LogWatchRule.org_id == user_org_id(user)).all()]
        q = q.filter(LogHit.rule_id.in_(my_rule_ids or [0]))
    if rule_id:
        q = q.filter(LogHit.rule_id == rule_id)
    rows = q.order_by(LogHit.id.desc()).limit(min(limit, 200)).all()
    return [{'id': h.id, 'rule_id': h.rule_id, 'host_id': h.host_id, 'host_name': h.host_name, 'log_path': h.log_path, 'hit_count': h.hit_count, 'lines': h.lines[:3000], 'ai_analysis': h.ai_analysis, 'notified': h.notified, 'ts': h.ts.isoformat() if h.ts else None} for h in rows]

@router.delete('/hits/{hid}', dependencies=[Depends(require_perm('monitor_manage'))])
def delete_hit(hid: int, user=Depends(get_current_user), db: Session=Depends(get_db)):
    h = db.get(LogHit, hid)
    if h:
        _rule_scoped(db, user, h.rule_id)
        db.delete(h)
        db.commit()
    return {'ok': True}
