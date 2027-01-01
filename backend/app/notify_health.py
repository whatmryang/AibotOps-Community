"""通知路由、投递健康和补发保护。这里的查询不会触发通知。"""
from datetime import datetime, timedelta
from hashlib import sha256
import json, re
from sqlalchemy import func, case
from .notifylog_models import NotifyLog as N, NotifyBinding
from .monitor_models import NotifyChannel as C, AlertRule, Alert
from .models import Host

def ids(value):
    out = []
    for item in (value or '').split(','):
        s = item.strip()
        if not s:
            continue
        n = int(s) if s.isascii() and s.isdigit() and (len(s) <= 10) else 0
        if not 0 < n <= 2147483647:
            n = 0
        if n not in out:
            out.append(n)
    return out

def binding(c):
    dest = [c.kind, c.msg_type, c.target]
    if c.kind == 'sms':
        try:
            extras = json.loads(c.extra or '{}')
        except ValueError:
            extras = {}
        dest.extend((extras.get(k) for k in ['sign_name', 'template_code', 'sdk_app_id', 'param_key', 'param_mode']))
    return sha256(json.dumps(dest, ensure_ascii=False).encode()).hexdigest()

def partial(error):
    return str(error or '').startswith('腾讯云短信部分受理')

def blocked(db, row, c, stored):
    if partial(row.error):
        return '腾讯云短信部分受理或回执异常，禁止整批补发'
    if not c or not c.enabled or c.kind != row.kind:
        return '原渠道已删除、停用或变更类型'
    if not stored:
        return '旧记录缺少接收目标快照，无法安全补发'
    if stored != binding(c):
        return '接收目标或模板已变更，禁止向新目标补发'
    if row.source == 'cluster':
        return '当前版本不支持集群任务'
    if row.source not in ('alert', 'baseline', 'escalation'):
        return ''
    if not re.fullmatch('alert#[0-9]{1,10}', row.ref or ''):
        return '原告警关联信息无效'
    a = db.get(Alert, int(row.ref[6:]))
    if not a or a.status != 'firing' or a.resolved_at or a.suppressed:
        return '原告警已结束、确认、抑制或移除'
    from .monitor_engine import maintenance_active, mute_active
    if not db.get(Host, a.host_id):
        return '原告警主机已移除'
    if maintenance_active(db, a.host_id) or mute_active(db, a.rule_id, a.host_id, a.metric):
        return '当前处于维护或静默时段'
    if row.source == 'baseline':
        from .baseline_models import BaselineConfig
        r = db.query(BaselineConfig).filter_by(host_id=a.host_id).first()
    else:
        r = db.get(AlertRule, a.rule_id)
    if not r or not r.enabled:
        return '原规则已停用或移除'
    channels = r.channels
    if row.source == 'escalation':
        from .enterprise import feature_enabled
        if not feature_enabled('escalation') or (r.escalate_max or 0) < 1 or (r.escalate_minutes or 0) < 1:
            return '升级通知已停用'
        channels = (r.escalate_channels or '').strip() or channels
    return '' if c.id in ids(channels) else '原规则不再使用此渠道'

def reasons(db, rows):
    failed = [r for r in rows if r.status == 'failed']
    if not failed:
        return {}
    bindings = dict(db.query(NotifyBinding.log_id, NotifyBinding.digest).filter(NotifyBinding.log_id.in_([r.id for r in failed])).all())
    channels = {c.id: c for c in db.query(C).filter(C.id.in_([r.channel_id for r in failed]))}
    return {r.id: blocked(db, r, channels.get(r.channel_id), bindings.get(r.id)) for r in failed}

def report(db, query, hours, manage):
    from .enterprise import feature_enabled
    from .notify_log import safe_error
    now = datetime.utcnow()
    esc = manage and feature_enabled('escalation')
    channels = {c.id: c for c in db.query(C)} if manage else {}

    def item(cid, name, kind, msg_type='', enabled=False):
        return dict(id=cid, name=name, kind=kind, msg_type=msg_type, enabled=enabled, total=0, accepted=0, failed=0, retrying=0, overdue=0, last_at=None, last_error='', rule_count=0)
    data = {i: item(i, c.name, c.kind, c.msg_type, c.enabled) for i, c in channels.items()}
    q = query.filter(N.created_at >= now - timedelta(hours=hours), N.created_at <= now)

    def count(test):
        return func.sum(case((test, 1), else_=0))
    groups = q.with_entities(N.channel_id, func.count(), count(N.status.in_(['ok', 'sent_retry'])), count(N.status == 'failed'), count(N.status == 'retrying'), count((N.status == 'retrying') & (N.next_retry_at < now - timedelta(minutes=1))), func.max(N.created_at), func.max(N.id), func.max(case((N.status.in_(['failed', 'retrying']), N.id)))).group_by(N.channel_id).all()
    keys = {i for g in groups for i in g[-2:] if i}
    details = {r.id: r for r in q.with_entities(N.id, N.channel_name, N.kind, N.error).filter(N.id.in_(keys))} if keys else {}
    for cid, total, ok, fails, retries, over, at, last, err in groups:
        if last not in details:
            continue
        d = details[last]
        row = data.setdefault(cid, item(cid, d.channel_name or '历史渠道', d.kind or ''))
        row.update(total=total, accepted=ok, failed=fails, retrying=retries, overdue=over, last_at=at.isoformat(), last_error=safe_error(details[err].error) if err in details else '')
    rules = []

    def targets(value):
        out = []
        for cid in ids(value):
            c = channels.get(cid)
            state = 'invalid' if not cid else 'missing' if not c else 'disabled' if not c.enabled else 'ready'
            if c and c.enabled and (not (c.target or '').strip()):
                state = 'invalid'
            if c and c.kind == 'sms' and (not feature_enabled('sms_alert')):
                state = 'invalid'
            out.append(dict(id=cid, name=c.name if c else '无效渠道' if not cid else f'已移除 #{cid}', state=state))
        return out
    for r in db.query(AlertRule).order_by(AlertRule.id) if manage else []:
        issues = []
        primary = targets(r.channels)
        delay = r.escalate_minutes or 0
        repeats = r.escalate_max or 0
        inherits = not (r.escalate_channels or '').strip()
        secondary = primary if inherits else targets(r.escalate_channels)
        active = bool(esc and delay > 0 and (repeats > 0))
        if not primary:
            issues.append('仅记录告警，未指定通知渠道')
        if delay and repeats and (not esc):
            issues.append('当前版本未开放升级通知')
        if delay and repeats and (not secondary):
            issues.append('升级通知没有接收渠道')
        if delay and (not repeats):
            issues.append('未配置有效的升级次数')
        for label, route in (('首次', primary), ('升级', secondary if active else [])):
            if any((t['state'] != 'ready' for t in route)):
                issues.append(label + '通知含停用、无效或已移除的渠道')
        if r.enabled:
            for cid in {t['id'] for t in primary + (secondary if active else [])}:
                if cid in data:
                    data[cid]['rule_count'] += 1
        rules.append(dict(id=r.id, name=r.name, enabled=r.enabled, primary=primary, escalation=secondary, inherits=inherits, escalate_minutes=delay, escalate_max=repeats, issues=issues))
    return dict(hours=hours, manage=manage, channels=sorted(data.values(), key=lambda v: (-v['failed'], -v['total'], v['name'])), rules=rules, escalation_enabled=bool(esc))
