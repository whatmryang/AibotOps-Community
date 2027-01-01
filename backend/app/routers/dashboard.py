"""平台首页 Dashboard：一屏聚合全模块健康度（登录即可看，只读）

设计：一次查询聚合所有模块的关键数字 + 少量列表，前端首页卡片渲染。
所有子查询独立 try，单模块异常不拖垮整个概览（容错优先）。
"""
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session
from ..db import get_db
from ..deps import get_current_user
from ..models import Host, ExecJob, AuditLog
router = APIRouter(prefix='/api/dashboard', tags=['dashboard'], dependencies=[Depends(get_current_user)])

@router.get('/overview')
def overview(user=Depends(get_current_user), db: Session=Depends(get_db)):
    from .orgs import is_platform_admin, user_org_id, visible_host_ids
    now = datetime.utcnow()
    day_ago = now - timedelta(hours=24)
    out: dict = {'ts': now.isoformat()}
    _padmin = is_platform_admin(user)
    _org = user_org_id(user)
    _vids = visible_host_ids(db, user)
    out['health'] = {}

    def _safe(fn, default):
        try:
            with db.begin_nested():
                result = fn()
        except Exception as exc:
            import logging
            logging.getLogger(__name__).warning('overview %s: %s', fn.__name__, type(exc).__name__)
            out['health'][fn.__name__] = {'ok': False, 'at': None}
            return default
        out['health'][fn.__name__] = {'ok': True, 'at': datetime.utcnow().isoformat() + 'Z'}
        return result

    def assets():
        q = db.query(Host)
        if _vids is not None:
            q = q.filter(Host.id.in_(_vids or [0]))
        hosts = q.all()
        by_type = {}
        for h in hosts:
            t = h.asset_type or 'linux'
            by_type.setdefault(t, {'total': 0, 'online': 0})
            by_type[t]['total'] += 1
            if h.status == 'online':
                by_type[t]['online'] += 1
        return {'total': len(hosts), 'online': sum((1 for h in hosts if h.status == 'online')), 'offline': sum((1 for h in hosts if h.status == 'offline')), 'by_type': by_type}
    out['assets'] = _safe(assets, {'total': 0, 'online': 0, 'offline': 0, 'by_type': {}})

    def alerts():
        from ..monitor_models import Alert

        def _q():
            qq = db.query(Alert)
            if _vids is not None:
                qq = qq.filter(Alert.host_id.in_(_vids or [0]))
            return qq
        firing = _q().filter(Alert.status == 'firing').count()
        day = _q().filter(Alert.created_at >= day_ago).count()
        recent = _q().filter(Alert.status == 'firing').order_by(Alert.id.desc()).limit(5).all()
        host_names = {h.id: h.name for h in db.query(Host).all()}
        return {'firing': firing, 'day': day, 'recent': [{'id': a.id, 'host': host_names.get(a.host_id, '?'), 'message': a.message, 'metric': a.metric, 'escalated': a.escalated_count or 0, 'created_at': a.created_at.isoformat() if a.created_at else None} for a in recent]}
    out['alerts'] = _safe(alerts, {'firing': 0, 'day': 0, 'recent': []})

    def jobs():

        def _q(status):
            qq = db.query(func.count(ExecJob.id)).filter(ExecJob.status == status)
            if not _padmin:
                qq = qq.filter(ExecJob.org_id == _org)
            return qq.scalar() or 0
        return {'pending': _q('pending'), 'running': _q('running')}
    out['jobs'] = _safe(jobs, {'pending': 0, 'running': 0})

    def services():
        from ..service_models import ServiceCheck
        rows = db.query(ServiceCheck).all()
        return {'total': len(rows), 'up': sum((1 for s in rows if s.last_status == 'up')), 'down': sum((1 for s in rows if s.last_status == 'down')), 'ssl_expiring': sum((1 for s in rows if s.kind == 'ssl' and s.last_ssl_days is not None and (s.last_ssl_days <= (s.ssl_warn_days or 14)))), 'down_list': [{'name': s.name, 'target': s.target} for s in rows if s.last_status == 'down'][:5]}
    out['services'] = _safe(services, {'total': 0, 'up': 0, 'down': 0, 'ssl_expiring': 0, 'down_list': []})

    def vulns():
        from ..vuln_models import VulnFinding, VulnScan
        sq = db.query(VulnScan)
        if not _padmin:
            sq = sq.filter(VulnScan.org_id == _org)
        last = sq.order_by(VulnScan.id.desc()).first()
        if not last:
            return {'scan_id': None, 'open_high': 0, 'open_total': 0, 'last_scan': None}
        q = db.query(VulnFinding).filter(VulnFinding.scan_id == last.id, VulnFinding.status == 'open')
        open_all = q.all()
        return {'scan_id': last.id, 'open_high': sum((1 for f in open_all if f.severity in ('critical', 'high'))), 'open_total': len(open_all), 'last_scan': last.started_at.isoformat() if last.started_at else None}
    out['vulns'] = _safe(vulns, {'scan_id': None, 'open_high': 0, 'open_total': 0, 'last_scan': None})

    def remediation():
        from ..remediation_models import RemediationPlan
        active = db.query(func.count(RemediationPlan.id)).filter(RemediationPlan.status.in_(['pending', 'executing', 'verifying'])).scalar() or 0
        verified = db.query(func.count(RemediationPlan.id)).filter(RemediationPlan.verify_status == 'verified').scalar() or 0
        return {'active': active, 'verified': verified}
    out['remediation'] = _safe(remediation, {'active': 0, 'verified': 0})

    def config_changes():
        from ..backup_models import ConfigSnapshot
        q0 = db.query(ConfigSnapshot).filter(ConfigSnapshot.changed == True, ConfigSnapshot.created_at >= day_ago)
        if _vids is not None:
            q0 = q0.filter(ConfigSnapshot.host_id.in_(_vids or [0]))
        rows = q0.order_by(ConfigSnapshot.id.desc()).limit(5).all()
        return {'day_changed': q0.count(), 'recent': [{'host': r.host_name, 'summary': (r.diff_summary or '').split('\n')[0][:80], 'created_at': r.created_at.isoformat() if r.created_at else None} for r in rows]}
    out['config_changes'] = _safe(config_changes, {'day_changed': 0, 'recent': []})

    def log_hits():
        from ..logwatch_models import LogHit, LogWatchRule
        rq = db.query(LogWatchRule.id)
        hq = db.query(func.count(LogHit.id)).filter(LogHit.ts >= day_ago)
        if not _padmin:
            rq = rq.filter(LogWatchRule.org_id == _org)
            hq = hq.filter(LogHit.rule_id.in_(rq))
        return {'day': hq.scalar() or 0, 'rules': (db.query(func.count(LogWatchRule.id)).filter(LogWatchRule.enabled == True, LogWatchRule.org_id == _org) if not _padmin else db.query(func.count(LogWatchRule.id)).filter(LogWatchRule.enabled == True)).scalar() or 0}
    out['log_hits'] = _safe(log_hits, {'day': 0, 'rules': 0})

    def waf():
        from ..waf_models import WafEvent
        q1 = db.query(func.count(WafEvent.id)).filter(WafEvent.ts >= day_ago)
        q2 = db.query(func.count(WafEvent.id)).filter(WafEvent.ts >= day_ago)
        if not _padmin:
            q1 = q1.filter(WafEvent.org_id == _org)
            q2 = q2.filter(WafEvent.org_id == _org)
        blocked = q1.filter(WafEvent.action.in_(['blocked', 'cc_banned'])).scalar() or 0
        total = q2.scalar() or 0
        return {'blocked': blocked, 'total': total}
    out['waf'] = _safe(waf, {'blocked': 0, 'total': 0})

    def inspection():
        from ..inspection_models import Inspection
        iq = db.query(Inspection)
        if not _padmin:
            iq = iq.filter(Inspection.org_id == _org)
        last = iq.order_by(Inspection.id.desc()).first()
        if not last:
            return {'score': None, 'grade': '', 'at': None}
        return {'score': last.health_score, 'grade': last.grade or '', 'at': last.started_at.isoformat() if last.started_at else None}
    out['inspection'] = _safe(inspection, {'score': None, 'grade': '', 'at': None})

    def tokens():
        from ..llm_usage_models import LlmUsage
        today = (now + timedelta(hours=8)).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(hours=8)
        q = db.query(func.sum(LlmUsage.total_tokens), func.count(LlmUsage.id)).filter(LlmUsage.ts >= today)
        if not _padmin:
            q = q.filter(LlmUsage.org_id == _org)
        total, calls = q.one()
        total = total or 0
        return {'today_total': int(total), 'today_calls': calls}
    out['tokens'] = _safe(tokens, {'today_total': 0, 'today_calls': 0})

    def edition():
        from ..enterprise import get_brand
        b = get_brand()
        return {'edition': b.get('edition', 'community'), 'license_status': b.get('license_status', 'none')}
    out['edition'] = _safe(edition, {'edition': 'community', 'license_status': 'none'})

    def maintenance():
        from ..monitor_models import MaintenanceWindow
        from datetime import timedelta
        now = datetime.utcnow()
        wins = db.query(MaintenanceWindow).filter(MaintenanceWindow.enabled == True, MaintenanceWindow.start_at <= now, MaintenanceWindow.end_at >= now).all()
        return {'active_count': len(wins), 'active': [{'name': w.name, 'end_at': (w.end_at + timedelta(hours=8)).strftime('%m-%d %H:%M'), 'reason': w.reason or ''} for w in wins[:3]]}
    out['maintenance'] = _safe(maintenance, {'active_count': 0, 'active': []})
    return out
