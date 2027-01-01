"""WAF 控制面路由：站点管理、规则管理（含内置规则集初始化）、攻击事件、AI 分析"""
import re
from datetime import datetime, timedelta
from .orgs import is_platform_admin, user_org_id
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import func
from ..db import get_db
from ..deps import get_current_user, require_perm
from ..waf_models import WafSite, WafRule, WafEvent
from ..waf_rules_builtin import builtin_rules
from .. import waf_engine
router = APIRouter(prefix='/api/waf', tags=['waf'], dependencies=[Depends(get_current_user)])

class SiteIn(BaseModel):
    domain: str
    upstream: str
    mode: str = 'monitor'
    cc_enabled: bool = True
    cc_limit: int = 120
    cc_ban_seconds: int = 600
    ddos_enabled: bool = True
    ddos_rps: int = 15
    ddos_ban_seconds: int = 300
    enabled: bool = True

def _site_brief(s: WafSite):
    return {'id': s.id, 'domain': s.domain, 'upstream': s.upstream, 'mode': s.mode, 'cc_enabled': s.cc_enabled, 'cc_limit': s.cc_limit, 'cc_ban_seconds': s.cc_ban_seconds, 'ddos_enabled': s.ddos_enabled, 'ddos_rps': s.ddos_rps, 'ddos_ban_seconds': s.ddos_ban_seconds, 'enabled': s.enabled}

def _site_scoped(db: Session, user, sid: int):
    from .orgs import is_platform_admin, user_org_id
    s = db.get(WafSite, sid)
    if not s:
        raise HTTPException(404, '站点不存在')
    if not is_platform_admin(user) and (s.org_id or 1) != user_org_id(user):
        raise HTTPException(404, '站点不存在')
    return s

@router.get('/sites')
def list_sites(user=Depends(get_current_user), db: Session=Depends(get_db)):
    from .orgs import is_platform_admin, user_org_id
    q = db.query(WafSite)
    if not is_platform_admin(user):
        q = q.filter(WafSite.org_id == user_org_id(user))
    sites = q.order_by(WafSite.id).all()
    out = []
    now = datetime.utcnow()
    counts = dict(db.query(WafEvent.site_id, func.count(WafEvent.id)).join(WafSite, WafSite.id == WafEvent.site_id).filter(WafEvent.site_id.in_([s.id for s in sites]), WafEvent.org_id == WafSite.org_id, WafEvent.ts.between(now - timedelta(hours=24), now)).group_by(WafEvent.site_id).all())
    for s in sites:
        d = _site_brief(s)
        d['events_24h'] = counts.get(s.id, 0)
        out.append(d)
    return out

@router.post('/sites', dependencies=[Depends(require_perm('waf_manage'))])
def create_site(body: SiteIn, user=Depends(get_current_user), db: Session=Depends(get_db)):
    if body.mode not in ('off', 'monitor', 'block'):
        raise HTTPException(400, 'mode 必须是 off/monitor/block')
    if not re.match('^https?://', body.upstream):
        raise HTTPException(400, 'upstream 需以 http:// 或 https:// 开头')
    from ..enterprise import feature_enabled
    if not feature_enabled('multi_waf') and db.query(WafSite).first():
        raise HTTPException(403, '社区版支持一个 WAF 站点')
    dup = db.query(WafSite).filter(WafSite.domain == body.domain.lower()).first()
    if dup:
        raise HTTPException(409, '该域名已存在')
    s = WafSite(**{**body.model_dump(), 'domain': body.domain.lower()}, org_id=getattr(user, 'org_id', None) or 1)
    db.add(s)
    db.commit()
    db.refresh(s)
    waf_engine.invalidate_cache()
    return _site_brief(s)

@router.put('/sites/{sid}', dependencies=[Depends(require_perm('waf_manage'))])
def update_site(sid: int, body: SiteIn, user=Depends(get_current_user), db: Session=Depends(get_db)):
    s = _site_scoped(db, user, sid)
    for k, v in body.model_dump().items():
        setattr(s, k, v.lower() if k == 'domain' else v)
    db.commit()
    waf_engine.invalidate_cache()
    return _site_brief(s)

@router.delete('/sites/{sid}', dependencies=[Depends(require_perm('waf_manage'))])
def delete_site(sid: int, user=Depends(get_current_user), db: Session=Depends(get_db)):
    s = _site_scoped(db, user, sid)
    db.delete(s)
    db.commit()
    waf_engine.invalidate_cache()
    return {'ok': True}
CATEGORIES = ('basic', 'advanced', 'ip_black', 'ip_white', 'cc', 'ddos')

class RuleIn(BaseModel):
    site_id: int = 0
    name: str
    rule_type: str
    pattern: str
    target: str = 'auto'
    action: str = 'block'
    score: int = 10
    severity: str = 'high'
    category: str = ''
    enabled: bool = True

def _auto_category(rule_type: str, category: str) -> str:
    """category 留空时按 rule_type 自动归类"""
    if category and category in CATEGORIES:
        return category
    if rule_type == 'ip_black':
        return 'ip_black'
    if rule_type == 'ip_white':
        return 'ip_white'
    return 'advanced'

@router.post('/rules/init-builtin', dependencies=[Depends(require_perm('waf_manage'))])
def init_builtin(db: Session=Depends(get_db), user=Depends(get_current_user)):
    if not is_platform_admin(user):
        raise HTTPException(403, '仅平台管理员可同步全局规则')
    '初始化/升级内置规则集（按 name upsert：新增缺失的，更新已存在的定义）'
    existing = {r.name: r for r in db.query(WafRule).filter(WafRule.builtin == True).all()}
    added = updated = 0
    for name, rtype, target, pattern, score, severity, category in builtin_rules():
        r = existing.get(name)
        if r is None:
            db.add(WafRule(name=name, rule_type=rtype, target=target, pattern=pattern, score=score, severity=severity, category=category, builtin=True, site_id=0))
            added += 1
        elif (r.pattern, r.score, r.target, r.rule_type, r.category) != (pattern, score, target, rtype, category):
            r.pattern, r.score, r.target, r.rule_type = (pattern, score, target, rtype)
            r.category = category
            updated += 1
    db.commit()
    waf_engine.invalidate_cache()
    return {'added': added, 'updated': updated, 'total': db.query(WafRule).count()}

def _rule_brief(r: WafRule):
    return {'id': r.id, 'site_id': r.site_id, 'name': r.name, 'rule_type': r.rule_type, 'pattern': r.pattern[:100], 'target': r.target, 'action': r.action, 'score': r.score, 'severity': r.severity, 'category': r.category or _auto_category(r.rule_type, ''), 'enabled': r.enabled, 'builtin': r.builtin, 'created_by': r.created_by}

def _visible_site_ids(db: Session, user) -> list[int]:
    from .orgs import is_platform_admin, user_org_id
    q = db.query(WafSite.id)
    if not is_platform_admin(user):
        q = q.filter(WafSite.org_id == user_org_id(user))
    return [r[0] for r in q.all()]

@router.get('/rules')
def list_rules(site_id: Optional[int]=None, rule_type: str='', category: str='', user=Depends(get_current_user), db: Session=Depends(get_db)):
    q = db.query(WafRule)
    if not is_platform_admin(user):
        from sqlalchemy import or_, and_
        q = q.filter(or_(and_(WafRule.site_id == 0, WafRule.builtin.is_(True)), WafRule.site_id.in_(_visible_site_ids(db, user))))
    if site_id is not None:
        if site_id:
            _site_scoped(db, user, site_id)
        q = q.filter(WafRule.site_id == site_id)
    if rule_type:
        q = q.filter(WafRule.rule_type == rule_type)
    if category:
        if category not in CATEGORIES:
            raise HTTPException(400, f"category 必须是 {'/'.join(CATEGORIES)}")
        q = q.filter(WafRule.category == category)
    return [_rule_brief(r) for r in q.order_by(WafRule.id).all()]

def _audit_rule(db, user, r, verb):
    from ..models import AuditLog
    site = db.get(WafSite, r.site_id) if r.site_id else None
    db.add(AuditLog(org_id=site.org_id if site else r.org_id or 1, action='waf.rule.' + verb, actor_type='human', user_id=user.username, target=f'rule#{r.id}', detail=f'site_id={r.site_id or 0}, enabled={bool(r.enabled)}'))

@router.post('/rules', dependencies=[Depends(require_perm('waf_manage'))])
def create_rule(body: RuleIn, user=Depends(get_current_user), db: Session=Depends(get_db)):
    site = _site_scoped(db, user, body.site_id) if body.site_id else None
    if not site and (not is_platform_admin(user)):
        raise HTTPException(403, '请选择本组织的站点')
    if not body.name.strip() or not body.pattern.strip():
        raise HTTPException(400, '请填写规则名称与匹配内容')
    if body.rule_type == 'regex':
        try:
            re.compile(body.pattern)
        except re.error as e:
            raise HTTPException(400, f'正则不合法: {e}')
    if body.category and body.category not in CATEGORIES:
        raise HTTPException(400, f"category 必须是 {'/'.join(CATEGORIES)} 或留空自动归类")
    data = body.model_dump()
    data['category'] = _auto_category(body.rule_type, body.category)
    if body.rule_type in ('ip_black', 'ip_white'):
        pat = body.pattern.strip()
        pat_ip = pat.rpartition(':')[0] if ':' in pat and (not pat.startswith('[')) else pat
        pat_port = pat.rpartition(':')[2] if ':' in pat and (not pat.startswith('[')) else ''
        import ipaddress as _ipa
        try:
            if '/' in pat_ip:
                _ipa.ip_network(pat_ip, strict=False)
            else:
                _ipa.ip_address(pat_ip)
        except ValueError:
            raise HTTPException(400, f'IP/CIDR 不合法: {pat_ip}')
        if pat_port and (not pat_port.isdigit()):
            raise HTTPException(400, f'端口不合法: {pat_port}')
    r = WafRule(**data, org_id=site.org_id if site else 1)
    db.add(r)
    db.flush()
    _audit_rule(db, user, r, 'create')
    db.commit()
    db.refresh(r)
    waf_engine.invalidate_cache()
    return _rule_brief(r)

@router.put('/rules/{rid}/toggle', dependencies=[Depends(require_perm('waf_manage'))])
def toggle_rule(rid: int, user=Depends(get_current_user), db: Session=Depends(get_db), expected: bool | None=None):
    r = _rule_scoped(db, user, rid)
    old = r.enabled if expected is None else expected
    if not db.query(WafRule).filter_by(id=rid, enabled=old, site_id=r.site_id).update({'enabled': not old}, synchronize_session=False):
        raise HTTPException(409, '规则状态已变化，请刷新')
    db.refresh(r)
    _audit_rule(db, user, r, 'toggle')
    db.commit()
    waf_engine.invalidate_cache()
    return _rule_brief(r)

def _rule_scoped(db: Session, user, rid: int):
    from .orgs import is_platform_admin
    r = db.get(WafRule, rid)
    if not r:
        raise HTTPException(404, '规则不存在')
    if is_platform_admin(user):
        return r
    if r.site_id:
        _site_scoped(db, user, r.site_id)
    else:
        raise HTTPException(403, '全局规则仅平台管理员可以变更')
    return r

@router.delete('/rules/{rid}', dependencies=[Depends(require_perm('waf_manage'))])
def delete_rule(rid: int, user=Depends(get_current_user), db: Session=Depends(get_db)):
    r = _rule_scoped(db, user, rid)
    if r.builtin:
        raise HTTPException(400, '内置规则不可删除，可停用')
    _audit_rule(db, user, r, 'delete')
    db.delete(r)
    db.commit()
    waf_engine.invalidate_cache()
    return {'ok': True}

def _visible_events(q, db, user):
    if not is_platform_admin(user):
        q = q.filter(WafEvent.org_id == user_org_id(user), WafEvent.site_id.in_(_visible_site_ids(db, user)))
    return q

def _heartbeat():
    return {'known': 0, 'online': 0}

@router.get('/events')
def list_events(site_id: Optional[int]=None, client_ip: str='', action: str='', limit: int=100, user=Depends(get_current_user), db: Session=Depends(get_db), page: int=0, category: str='', hours: int=0, anchor: int=0, rule: str=''):
    q = _visible_events(db.query(WafEvent), db, user)
    if site_id is not None:
        if site_id:
            _site_scoped(db, user, site_id)
        q = q.filter(WafEvent.site_id == site_id)
    if category in ('cc', 'ddos'):
        from sqlalchemy import or_
        q = q.filter(or_(WafEvent.rule_category == category, WafEvent.rule_name == ('CC-limit' if category == 'cc' else 'DDOS-flood')))
    elif category:
        q = q.filter(WafEvent.rule_category == category)
    if rule.strip():
        q = q.filter(WafEvent.rule_name.contains(rule.strip()[:128], autoescape=True))
    if hours > 0:
        q = q.filter(WafEvent.ts >= datetime.utcnow() - timedelta(hours=min(2160, hours)))
    if client_ip:
        q = q.filter(WafEvent.client_ip == client_ip)
    if action:
        actions = {'blocked': ('blocked', 'block'), 'logged': ('logged', 'log')}.get(action, (action,))
        q = q.filter(WafEvent.action.in_(actions))
    size = min(500, max(1, limit))
    if page > 0:
        top = anchor if anchor > 0 else q.with_entities(func.max(WafEvent.id)).scalar() or 0
        q = q.filter(WafEvent.id <= top)
        total = q.count()
        page = min(page, max(1, (total + size - 1) // size))
    rows = q.order_by(WafEvent.id.desc()).offset(max(0, page - 1) * size).limit(size).all()
    items = [{'id': e.id, 'ts': e.ts.isoformat() if e.ts else None, 'site_id': e.site_id, 'client_ip': e.client_ip, 'method': e.method, 'uri': e.uri, 'ua': e.ua, 'rule_name': e.rule_name, 'rule_type': e.rule_type, 'rule_category': e.rule_category or '', 'matched': e.matched, 'action': e.action, 'score': e.score} for e in rows]
    return dict(items=items, total=total, page=page, anchor=top) if page > 0 else items

@router.get('/stats')
def stats(user=Depends(get_current_user), db: Session=Depends(get_db)):
    """攻击统计：TOP IP、TOP 规则、按小时分布（24h）"""
    from datetime import datetime, timedelta
    from .orgs import is_platform_admin, user_org_id
    now = datetime.utcnow()
    since = now - timedelta(hours=24)

    def _base(query):
        return _visible_events(query.filter(WafEvent.ts <= now), db, user)
    top_ips = _base(db.query(WafEvent.client_ip, func.count(WafEvent.id)).filter(WafEvent.ts >= since)).group_by(WafEvent.client_ip).order_by(func.count(WafEvent.id).desc()).limit(10).all()
    top_rules = _base(db.query(WafEvent.rule_name, func.count(WafEvent.id)).filter(WafEvent.ts >= since)).group_by(WafEvent.rule_name).order_by(func.count(WafEvent.id).desc()).limit(10).all()
    total = _base(db.query(func.count(WafEvent.id)).filter(WafEvent.ts >= since)).scalar()
    blocked = _base(db.query(func.count(WafEvent.id)).filter(WafEvent.ts >= since, WafEvent.action.in_(['blocked', 'cc_banned', 'block']))).scalar()
    return {'heartbeat': _heartbeat() if is_platform_admin(user) else None, 'total_24h': total, 'blocked_24h': blocked, 'top_ips': [{'ip': i, 'count': c} for i, c in top_ips], 'top_rules': [{'rule': r, 'count': c} for r, c in top_rules]}
