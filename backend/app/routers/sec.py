"""安全中心路由（P1 入侵面 + P3 处置联动）：事件流 + 处置工作台 + 基线浏览 + 封禁台账 + 每主机探针配置。

设计 v1.1：整体 pro 门禁 require_feature('security_center')；全表 org_id 隔离（平台管理员跨租户）。
P3 sec_response：手动封禁 / 一键解封（monitor_manage 权限）；自动封禁由引擎在事件落库后执行。
处置状态机：open→claimed→handled/fp；handled/fp 强制结论非空；流水落 sec_handle + 审计。
"""
import json
import threading
import traceback
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from ..db import get_db, SessionLocal
from ..deps import get_current_user, require_feature, require_perm
from ..auth_models import User
from ..models import Host, AuditLog
from ..sec_models import SecEvent, SecBaseline, SecBanLedger, SecHandle, SecProbeCfg, ensure_cfg, cfg_whitelist, DEFAULT_RULE_ENABLED, DEFAULT_WHITELIST, _jload
from ..sec_rules import DEFAULT_THRESHOLDS
from .orgs import user_org_id, is_platform_admin, get_host_scoped
router = APIRouter(prefix='/api/sec', tags=['security'], dependencies=[Depends(get_current_user), Depends(require_feature('security_center'))])
RULE_LABELS = {'H4': '本地账号/管理员组变更', 'H5': '计划任务变更', 'H6': 'Windows登录暴破(4625)', 'H7': '封禁台账识别(IPsec)', 'H8': '非白名单RDP登录成功', 'H10': '监听端口基线差分', 'H11': '日志灭迹/审计策略改动', 'H12': '杀软/Defender异常', 'H13': 'Windows持久化(hosts/Run)', 'H14': '可疑进程创建(4688)', 'L1': '磁盘空间告急', 'L2': '核心服务状态劣化', 'L3': '共享目录新增可执行文件', 'L4': 'Samba账号/UID0/cron变更', 'L5': 'Samba共享配置变更', 'L6': 'SSH登录暴破', 'L7': '封禁台账识别(iptables)', 'L8': '非白名单SSH登录成功', 'L9': 'Linux持久化(公钥/单元/账号)'}

def _scoped(q, model, user: User):
    """org 隔离：平台管理员看全部，租户用户只看本租户。"""
    if not is_platform_admin(user):
        q = q.filter(model.org_id == user_org_id(user))
    return q

def _ev_view(e: SecEvent, db: Session, with_host=True, host_map: dict | None=None) -> dict:
    d = {'id': e.id, 'org_id': e.org_id, 'host_id': e.host_id, 'rule': e.rule, 'rule_label': RULE_LABELS.get(e.rule, e.rule), 'level': e.level, 'obj': e.obj, 'detail': e.detail, 'geo': e.geo or '', 'status': e.status, 'fire_count': e.fire_count or 1, 'suppressed': bool(e.suppressed), 'notified': e.notified or '', 'ai_diagnosis_status': e.ai_diagnosis_status or '', 'created_at': e.created_at.isoformat() if e.created_at else None, 'last_fire_at': e.last_fire_at.isoformat() if e.last_fire_at else None}
    if with_host:
        h = host_map.get(e.host_id) if host_map is not None else db.get(Host, e.host_id)
        if h and (h.org_id or 1) != (e.org_id or 1):
            h = None
        d['host_name'] = h.name if h else f'host#{e.host_id}'
        d['host_ip'] = h.ip if h else ''
    return d

def _host_map(db: Session, events) -> dict:
    """批量取 Host，消除列表页 N+1 查询。"""
    ids = {e.host_id for e in events}
    if not ids:
        return {}
    return {h.id: h for h in db.query(Host).filter(Host.id.in_(ids))}

def _get_event_scoped(db: Session, user: User, event_id: int) -> SecEvent:
    ev = db.get(SecEvent, event_id)
    if not ev:
        raise HTTPException(404, '事件不存在')
    if not is_platform_admin(user) and (ev.org_id or 1) != user_org_id(user):
        raise HTTPException(404, '事件不存在')
    return ev

def _audit(db, user, action, target, detail, org_id):
    db.add(AuditLog(org_id=org_id, user_id=user.username, actor_type='human', action=action, target=target, detail=detail[:300]))

@router.get('/overview')
def overview(me: User=Depends(get_current_user), db: Session=Depends(get_db)):
    q = _scoped(db.query(SecEvent), SecEvent, me)
    total = q.count()
    open_n = q.filter(SecEvent.status == 'open').count()
    red_open = q.filter(SecEvent.status == 'open', SecEvent.level == 'red').count()
    claimed = q.filter(SecEvent.status == 'claimed').count()
    handled = q.filter(SecEvent.status.in_(['handled', 'fp'])).count()
    suppressed = q.filter(SecEvent.suppressed == True).count()
    cfgq = _scoped(db.query(SecProbeCfg), SecProbeCfg, me)
    hosts_on = cfgq.filter(SecProbeCfg.enabled == True).count()
    hosts_err = cfgq.filter(SecProbeCfg.last_status == 'error').count()
    from datetime import timedelta
    from ..sec_models import cfg_rule_on
    now = datetime.utcnow()
    counts = dict(enabled=0, configured=0, ready=0, muted=0, stale=0, rule_off=0, off=0)
    pairs = cfgq.join(Host, Host.id == SecProbeCfg.host_id).add_entity(Host).filter(Host.asset_type.in_(['linux', 'windows']), SecProbeCfg.enabled.is_(True))
    for cfg, host in pairs:
        counts['enabled'] += 1
        if not cfg.auto_ban:
            counts['off'] += 1
            continue
        if not cfg_rule_on(cfg, 'H6' if host.asset_type == 'windows' else 'L6'):
            counts['rule_off'] += 1
            continue
        counts['configured'] += 1
        if cfg.mute_until and cfg.mute_until > now:
            counts['muted'] += 1
        elif host.status == 'offline' or cfg.last_status != 'ok' or (not cfg.last_probe_at) or (now - cfg.last_probe_at > timedelta(seconds=2 * max(60, cfg.interval or 300) + 60)):
            counts['stale'] += 1
        else:
            counts['ready'] += 1
    recent_ban = _scoped(db.query(SecBanLedger), SecBanLedger, me).filter(SecBanLedger.source == 'auto').order_by(SecBanLedger.id.desc()).first()
    counts['last'] = {'state': recent_ban.state, 'at': recent_ban.ts.isoformat() + 'Z'} if recent_ban and recent_ban.ts else None
    recent_rows = q.order_by(SecEvent.id.desc()).limit(10).all()
    hm = _host_map(db, recent_rows)
    recent = [_ev_view(e, db, host_map=hm) for e in recent_rows]
    return {'total': total, 'open': open_n, 'red_open': red_open, 'claimed': claimed, 'handled': handled, 'suppressed': suppressed, 'auto_ban_summary': counts, 'hosts_enabled': hosts_on, 'hosts_error': hosts_err, 'recent': recent}

@router.get('/stats')
def stats(hours: int=24, me: User=Depends(get_current_user), db: Session=Depends(get_db)):
    """防护统计大盘：攻击命中 / 处置动作 / 存量在封 三口径分开（sec_stats 单一事实源）。"""
    from .. import sec_stats
    evq = _scoped(db.query(SecEvent), SecEvent, me)
    ledgerq = _scoped(db.query(SecBanLedger), SecBanLedger, me)
    return sec_stats.protection_stats(db, evq, ledgerq, hours=hours)

@router.get('/trace')
def trace(target: str='', hours: int=24 * 30, limit: int=100, me: User=Depends(get_current_user), db: Session=Depends(get_db)):
    """溯源档案：IP/账号 → 事件+台账+登录史+攻击链五阶段+离线归属地（全只读）。"""
    from .. import sec_stats
    evq = _scoped(db.query(SecEvent), SecEvent, me)
    ledgerq = _scoped(db.query(SecBanLedger), SecBanLedger, me)
    try:
        return sec_stats.trace_target(db, evq, ledgerq, target, hours=hours, limit=limit)
    except ValueError as e:
        raise HTTPException(400, str(e))

@router.get('/events')
def list_events(status: str='', level: str='', rule: str='', host_id: int=0, limit: int=50, offset: int=0, search: str='', anchor: int=0, hours: int=0, me: User=Depends(get_current_user), db: Session=Depends(get_db)):
    q = _scoped(db.query(SecEvent), SecEvent, me)
    if status:
        q = q.filter(SecEvent.status == status)
    if level:
        q = q.filter(SecEvent.level == level)
    if rule:
        q = q.filter(SecEvent.rule == rule)
    if host_id:
        q = q.filter(SecEvent.host_id == host_id)
    from datetime import timedelta
    from sqlalchemy import or_, func
    key = search.strip()[:128]
    if key:
        if key.startswith('#') and key[1:].isascii() and key[1:].isdigit() and (len(key) < 11):
            q = q.filter(SecEvent.id == int(key[1:]))
        else:
            hids = db.query(Host.id).filter(Host.org_id == SecEvent.org_id, or_(Host.ip.contains(key, autoescape=True), Host.name.contains(key, autoescape=True)))
            q = q.filter(or_(SecEvent.obj.contains(key, autoescape=True), SecEvent.host_id.in_(hids), SecEvent.rule.contains(key.upper(), autoescape=True)))
    if hours > 0:
        q = q.filter(func.coalesce(SecEvent.last_fire_at, SecEvent.created_at) >= datetime.utcnow() - timedelta(hours=min(2160, hours)))
    top = anchor if anchor > 0 else q.with_entities(func.max(SecEvent.id)).scalar() or 0
    q = q.filter(SecEvent.id <= top)
    total = q.count()
    size = min(200, max(1, limit))
    start = min(max(0, offset), max(0, (total - 1) // size * size)) if offset >= total else max(0, offset)
    rows = q.order_by(SecEvent.id.desc()).offset(start).limit(size).all()
    hm = _host_map(db, rows)
    ids = [e.id for e in rows]
    last = db.query(func.max(SecHandle.id)).join(SecEvent, SecEvent.id == SecHandle.event_id).filter(SecHandle.event_id.in_(ids), SecEvent.org_id == SecHandle.org_id).group_by(SecHandle.event_id)
    owners = {h.event_id: h.by for h in db.query(SecHandle).filter(SecHandle.id.in_(last), SecHandle.state == 'claimed')}
    return dict(total=total, anchor=top, offset=start, items=[dict(_ev_view(e, db, host_map=hm), owner=owners.get(e.id, '') if e.status == 'claimed' else '') for e in rows])

def _links(db, ev):
    from datetime import timedelta
    import ipaddress
    from ..waf_models import WafSite, WafEvent
    from ..vuln_models import VulnScan, VulnFinding
    from sqlalchemy import func
    ts = ev.last_fire_at or ev.created_at
    out = dict(related=[], ledger=[], waf=[], findings=[], ip='', at=ts.isoformat() if ts else '')
    bans = db.query(SecBanLedger).filter_by(org_id=ev.org_id, host_id=ev.host_id, event_id=ev.id).order_by(SecBanLedger.id.desc()).limit(8)
    out['ledger'] = [dict(id=b.id, ip=b.ip, state=b.state, ts=b.ts.isoformat() if b.ts else '') for b in bans]
    if not ts:
        return out
    lo, hi = (ts - timedelta(minutes=30), ts + timedelta(minutes=30))
    other_ts = func.coalesce(SecEvent.last_fire_at, SecEvent.created_at)
    rel = db.query(SecEvent).filter_by(org_id=ev.org_id, host_id=ev.host_id).filter(SecEvent.id != ev.id, other_ts.between(lo, hi)).order_by(other_ts.desc(), SecEvent.id.desc()).limit(5)
    out['related'] = [dict(id=x.id, rule=x.rule, status=x.status, at=(x.last_fire_at or x.created_at).isoformat()) for x in rel]
    try:
        ip = str(ipaddress.ip_address((ev.obj or '').strip()))
    except ValueError:
        ip = ''
    if ip:
        out['ip'] = ip
        rows = db.query(WafEvent, WafSite.domain).join(WafSite, WafSite.id == WafEvent.site_id).filter(WafEvent.org_id == ev.org_id, WafSite.org_id == ev.org_id, WafEvent.client_ip == ip, WafEvent.ts.between(lo, hi)).order_by(WafEvent.ts.desc()).limit(6)
        out['waf'] = [dict(id=w.id, site=site, rule=w.rule_name, action=w.action, ts=w.ts.isoformat()) for w, site in rows]
    host = db.get(Host, ev.host_id)
    if host and host.org_id == ev.org_id:
        scans = db.query(VulnScan).filter_by(org_id=ev.org_id, status='done').filter((',' + VulnScan.host_ids + ',').contains(',' + str(host.id) + ',')).order_by(VulnScan.id.desc()).first()
        if scans:
            if db.query(VulnFinding.id).filter_by(scan_id=scans.id, host_id=ev.host_id, check_id='scan.error').first():
                out['scan_error'] = True
                return out
            out['scan_id'] = scans.id
            risks = db.query(VulnFinding).filter_by(scan_id=scans.id, host_id=ev.host_id).filter(VulnFinding.status.in_(['open', 'fix_submitted']), VulnFinding.severity.in_(['critical', 'high'])).order_by(VulnFinding.severity, VulnFinding.id).limit(5)
            out['findings'] = [dict(id=f.id, title=f.title) for f in risks]
    return out

@router.get('/events/{event_id}')
def event_detail(event_id: int, me: User=Depends(get_current_user), db: Session=Depends(get_db)):
    ev = _get_event_scoped(db, me, event_id)
    d = _ev_view(ev, db)
    d['evidence'] = ev.evidence or ''
    d['ai_diagnosis'] = ev.ai_diagnosis or ''
    d['links'] = _links(db, ev)
    d['handles'] = [{'id': h.id, 'state': h.state, 'by': h.by, 'note': h.note, 'ts': h.ts.isoformat() if h.ts else None} for h in db.query(SecHandle).filter(SecHandle.event_id == ev.id, SecHandle.org_id == ev.org_id).order_by(SecHandle.id).all()]
    return d

class HandleIn(BaseModel):
    expected_status: str = ''
    expected_fire: int | None = None
    expected_handle: int | None = None
    note: str = ''

def _transition(db, me, ev: SecEvent, new_status: str, note: str, require_note: bool):
    if require_note and (not note.strip()):
        raise HTTPException(400, '处置结论必填（handled/fp 需写明核实结果，供审计追溯）')
    if ev.status == new_status:
        raise HTTPException(400, f'事件已是 {new_status} 状态')
    if len(note) > 2000:
        raise HTTPException(400, '处置说明最多 2000 字')
    if not db.query(SecEvent).filter_by(id=ev.id, org_id=ev.org_id, status=ev.status, fire_count=ev.fire_count).update({'status': new_status}, synchronize_session=False):
        db.rollback()
        raise HTTPException(409, '事件已更新，请重新核对')
    db.refresh(ev)
    db.add(SecHandle(org_id=ev.org_id, event_id=ev.id, state=new_status, by=me.username, note=note[:2000]))
    _audit(db, me, f'sec.{new_status}', f'event#{ev.id}', f'[{ev.rule}] {ev.obj} → {new_status}: {note[:120]}', ev.org_id)
    db.commit()
    return _ev_view(ev, db)

def _current(db, me, event_id, body):
    ev = _scoped(db.query(SecEvent), SecEvent, me).filter_by(id=event_id).with_for_update().populate_existing().first()
    if not ev:
        raise HTTPException(404, '事件不存在')
    if body.expected_status and ev.status != body.expected_status or (body.expected_fire is not None and body.expected_fire != (ev.fire_count or 1)):
        raise HTTPException(409, '状态或触发次数已更新，请重新核对')
    last = db.query(SecHandle).filter_by(event_id=ev.id, org_id=ev.org_id).order_by(SecHandle.id.desc()).first()
    if body.expected_handle is not None and (last.id if last else 0) != body.expected_handle:
        raise HTTPException(409, '处置记录已更新，请重新核对')
    return ev

@router.post('/events/{event_id}/claim', dependencies=[Depends(require_perm('monitor_manage'))])
def claim_event(event_id: int, body: HandleIn, me: User=Depends(get_current_user), db: Session=Depends(get_db)):
    ev = _current(db, me, event_id, body)
    if ev.status != 'open':
        raise HTTPException(400, '仅 open 事件可认领')
    return _transition(db, me, ev, 'claimed', body.note, False)

@router.post('/events/{event_id}/handle', dependencies=[Depends(require_perm('monitor_manage'))])
def handle_event(event_id: int, body: HandleIn, me: User=Depends(get_current_user), db: Session=Depends(get_db)):
    ev = _current(db, me, event_id, body)
    if ev.status not in ('open', 'claimed'):
        raise HTTPException(400, '仅 open/claimed 事件可办结')
    return _transition(db, me, ev, 'handled', body.note, True)

@router.post('/events/{event_id}/fp', dependencies=[Depends(require_perm('monitor_manage'))])
def mark_fp(event_id: int, body: HandleIn, me: User=Depends(get_current_user), db: Session=Depends(get_db)):
    ev = _current(db, me, event_id, body)
    if ev.status not in ('open', 'claimed'):
        raise HTTPException(400, '仅 open/claimed 事件可标误报')
    return _transition(db, me, ev, 'fp', body.note, True)

@router.post('/events/{event_id}/reopen', dependencies=[Depends(require_perm('monitor_manage'))])
def reopen_event(event_id: int, body: HandleIn, me: User=Depends(get_current_user), db: Session=Depends(get_db)):
    ev = _current(db, me, event_id, body)
    if ev.status not in ('handled', 'fp'):
        raise HTTPException(400, '仅已办结/误报事件可重开')
    return _transition(db, me, ev, 'open', body.note or '重新打开', False)

@router.get('/baselines')
def list_baselines(host_id: int, me: User=Depends(get_current_user), db: Session=Depends(get_db)):
    get_host_scoped(db, me, host_id)
    rows = db.query(SecBaseline).filter(SecBaseline.host_id == host_id).order_by(SecBaseline.kind).all()
    out = []
    for b in rows:
        v = _jload(b.value, None)
        out.append({'kind': b.kind, 'value': v if v is not None else b.value, 'updated_at': b.updated_at.isoformat() if b.updated_at else None})
    return out

@router.get('/ledger')
def list_ledger(host_id: int=0, limit: int=100, me: User=Depends(get_current_user), db: Session=Depends(get_db)):
    q = _scoped(db.query(SecBanLedger), SecBanLedger, me)
    if host_id:
        q = q.filter(SecBanLedger.host_id == host_id)
    rows = q.order_by(SecBanLedger.id.desc()).limit(min(500, max(1, limit))).all()
    return [{'id': b.id, 'host_id': b.host_id, 'ip': b.ip, 'action': b.action, 'state': b.state, 'source': b.source, 'event_id': b.event_id, 'note': b.note, 'ts': b.ts.isoformat() if b.ts else None, 'lifted_at': b.lifted_at.isoformat() if b.lifted_at else None, 'lifted_by': b.lifted_by or ''} for b in rows]

def _cfg_view(c: SecProbeCfg, db: Session) -> dict:
    h = db.get(Host, c.host_id)
    return {'host_id': c.host_id, 'host_name': h.name if h else f'host#{c.host_id}', 'host_ip': h.ip if h else '', 'asset_type': h.asset_type if h else '', 'enabled': bool(c.enabled), 'interval': c.interval or 300, 'rule_enabled': _jload(c.rule_enabled, dict(DEFAULT_RULE_ENABLED)), 'whitelists': cfg_whitelist(c), 'channels': c.channels or '', 'ai_diagnose': bool(c.ai_diagnose), 'auto_ban': bool(c.auto_ban), 'mute_until': c.mute_until.isoformat() if c.mute_until else None, 'last_probe_at': c.last_probe_at.isoformat() if c.last_probe_at else None, 'last_status': c.last_status or '', 'last_error': c.last_error or ''}

@router.get('/hosts')
def list_probe_hosts(me: User=Depends(get_current_user), db: Session=Depends(get_db)):
    hq = db.query(Host).filter(Host.asset_type.in_(['linux', 'windows']))
    if not is_platform_admin(me):
        hq = hq.filter(Host.org_id == user_org_id(me))
    out = []
    for h in hq.order_by(Host.id).all():
        cfg = ensure_cfg(db, h)
        out.append(_cfg_view(cfg, db))
    return out

@router.get('/rules')
def rule_meta():
    return {'labels': RULE_LABELS, 'defaults': DEFAULT_RULE_ENABLED, 'thresholds': DEFAULT_THRESHOLDS, 'default_whitelist': DEFAULT_WHITELIST}
