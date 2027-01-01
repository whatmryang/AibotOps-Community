"""监控报警路由：指标查询、告警规则 CRUD、告警事件、通知渠道"""
from datetime import datetime, timedelta
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import func
from ..db import get_db
from ..deps import get_current_user, require_perm
from ..models import Host, AuditLog
from ..monitor_models import Metric, AlertRule, Alert, NotifyChannel, MaintenanceWindow, AlertMute
from .. import monitor_engine
router = APIRouter(prefix='/api/monitor', tags=['monitor'], dependencies=[Depends(get_current_user)])

@router.get('/metrics/{host_id}')
def get_metrics(host_id: int, minutes: int=60, user=Depends(get_current_user), db: Session=Depends(get_db)):
    """返回最近 N 分钟指标（供前端画折线图）"""
    from .orgs import get_host_scoped
    get_host_scoped(db, user, host_id)
    since = datetime.utcnow() - timedelta(minutes=min(minutes, 1440))
    rows = db.query(Metric).filter(Metric.host_id == host_id, Metric.ts >= since).order_by(Metric.ts).all()
    return [{'ts': r.ts.isoformat(), 'cpu': r.cpu_percent, 'mem': r.mem_percent, 'disk': r.disk_percent, 'disk_free_gb': r.disk_free_gb, 'load1': r.load1, 'net_rx_kb': r.net_rx_kb, 'net_tx_kb': r.net_tx_kb, 'gpu_percent': r.gpu_percent, 'gpu_mem_percent': r.gpu_mem_percent, 'gpu_mem_used_mb': r.gpu_mem_used_mb, 'gpu_mem_total_mb': r.gpu_mem_total_mb, 'gpu_temp': r.gpu_temp} for r in rows]

@router.get('/overview')
def overview(user=Depends(get_current_user), db: Session=Depends(get_db)):
    """主机健康总览：每台最新一条指标 + 活跃告警数"""
    from .orgs import visible_host_ids
    q = db.query(Host)
    ids = visible_host_ids(db, user)
    if ids is not None:
        q = q.filter(Host.id.in_(ids or [0]))
    hosts = q.all()
    out = []
    for h in hosts:
        latest = db.query(Metric).filter(Metric.host_id == h.id).order_by(Metric.ts.desc()).first()
        firing = db.query(func.count(Alert.id)).filter(Alert.host_id == h.id, Alert.status == 'firing').scalar()
        out.append({'host_id': h.id, 'name': h.name, 'ip': h.ip, 'status': h.status, 'cpu': latest.cpu_percent if latest else None, 'mem': latest.mem_percent if latest else None, 'disk': latest.disk_percent if latest else None, 'load1': latest.load1 if latest else None, 'net_rx_kb': latest.net_rx_kb if latest else None, 'net_tx_kb': latest.net_tx_kb if latest else None, 'gpu_count': latest.gpu_count if latest else 0, 'gpu_percent': latest.gpu_percent if latest else None, 'gpu_mem_percent': latest.gpu_mem_percent if latest else None, 'gpu_mem_used_mb': latest.gpu_mem_used_mb if latest else None, 'gpu_mem_total_mb': latest.gpu_mem_total_mb if latest else None, 'gpu_temp': latest.gpu_temp if latest else None, 'firing_alerts': firing, 'ts': latest.ts.isoformat() if latest else None})
    return out

class RuleIn(BaseModel):
    name: str
    metric: str = 'cpu_percent'
    op: str = '>'
    threshold: float
    duration: int = 2
    host_ids: str = ''
    channels: str = ''
    silence_minutes: int = 30
    ai_diagnose: bool = True
    escalate_minutes: int = 0
    escalate_channels: str = ''
    escalate_max: int = 2
    enabled: bool = True
VALID_METRICS = {'cpu_percent', 'mem_percent', 'disk_percent', 'load1', 'net_rx_kb', 'net_tx_kb', 'gpu_percent', 'gpu_mem_percent', 'gpu_temp'}

def _rule_brief(r: AlertRule):
    return {'id': r.id, 'name': r.name, 'metric': r.metric, 'op': r.op, 'threshold': r.threshold, 'duration': r.duration, 'host_ids': r.host_ids, 'channels': r.channels, 'silence_minutes': r.silence_minutes, 'ai_diagnose': r.ai_diagnose, 'escalate_minutes': r.escalate_minutes or 0, 'escalate_channels': r.escalate_channels or '', 'escalate_max': r.escalate_max or 2, 'enabled': r.enabled}

@router.get('/rules')
def list_rules(db: Session=Depends(get_db)):
    return [_rule_brief(r) for r in db.query(AlertRule).order_by(AlertRule.id).all()]

@router.post('/rules', dependencies=[Depends(require_perm('monitor_manage'))])
def create_rule(body: RuleIn, db: Session=Depends(get_db)):
    if body.metric not in VALID_METRICS:
        raise HTTPException(400, f'metric 必须是 {VALID_METRICS} 之一')
    if body.op not in ('>', '<'):
        raise HTTPException(400, 'op 只能是 > 或 <')
    r = AlertRule(**body.model_dump())
    db.add(r)
    db.commit()
    db.refresh(r)
    return _rule_brief(r)

@router.put('/rules/{rule_id}', dependencies=[Depends(require_perm('monitor_manage'))])
def update_rule(rule_id: int, body: RuleIn, db: Session=Depends(get_db)):
    r = db.get(AlertRule, rule_id)
    if not r:
        raise HTTPException(404, '规则不存在')
    for k, v in body.model_dump().items():
        setattr(r, k, v)
    db.commit()
    return _rule_brief(r)

@router.delete('/rules/{rule_id}', dependencies=[Depends(require_perm('monitor_manage'))])
def delete_rule(rule_id: int, db: Session=Depends(get_db)):
    r = db.get(AlertRule, rule_id)
    if not r:
        raise HTTPException(404, '规则不存在')
    db.delete(r)
    db.commit()
    return {'ok': True}

def _alert_brief(a: Alert):
    return {'id': a.id, 'rule_id': a.rule_id, 'host_id': a.host_id, 'metric': a.metric, 'value': a.value, 'threshold': a.threshold, 'message': a.message, 'status': a.status, 'ack_by': a.ack_by, 'ai_diagnosis': a.ai_diagnosis, 'ai_diagnosis_status': a.ai_diagnosis_status, 'notified': a.notified, 'escalated_count': a.escalated_count or 0, 'suppressed': bool(a.suppressed), 'fire_count': a.fire_count or 1, 'last_fire_at': a.last_fire_at.isoformat() if a.last_fire_at else None, 'created_at': a.created_at.isoformat() if a.created_at else None, 'resolved_at': a.resolved_at.isoformat() if a.resolved_at else None}

def _visible_alerts(db, user):
    from .orgs import visible_host_ids
    ids = visible_host_ids(db, user)
    q = db.query(Alert)
    return q if ids is None else q.filter(Alert.host_id.in_(ids))

@router.get('/alerts')
def list_alerts(status: str='', limit: int=50, user=Depends(get_current_user), db: Session=Depends(get_db), page: int=0, search: str='', flag: str='', since: str='', until: str='', host_id: int=0):
    from datetime import timezone
    from sqlalchemy import or_
    if page < 0 or page > 10000000 or limit < 1 or (len(search) > 160) or (len(search.split()) > 12):
        raise HTTPException(422, '分页参数或关键词超限')
    q = _visible_alerts(db, user)
    if status:
        q = q.filter(Alert.status == status)
    if host_id:
        q = q.filter(Alert.host_id == host_id)
    if flag:
        flags = {'escalated': Alert.escalated_count > 0, 'muted': Alert.suppressed.is_(True), 'repeat': Alert.fire_count > 1}
        if flag not in flags:
            raise HTTPException(422, '无效标记')
        q = q.filter(flags[flag])
    try:

        def utc(v):
            return datetime.fromisoformat(v.replace('Z', '+00:00')).astimezone(timezone.utc).replace(tzinfo=None)
        if since:
            q = q.filter(Alert.created_at >= utc(since))
        if until:
            q = q.filter(Alert.created_at < utc(until))
        if since and until and (utc(since) >= utc(until)):
            raise ValueError()
    except (OverflowError, ValueError):
        raise HTTPException(422, '无效时间范围')
    for word in search.lower().split():
        cond = [func.lower(col).contains(word, autoescape=True) for col in (Alert.metric, Alert.message)]
        cond.append(Alert.host_id.in_(db.query(Host.id).filter(func.lower(Host.name).contains(word, autoescape=True))))
        value = word.lstrip('#')
        if value.isascii() and value.isdigit() and (len(value) <= 10):
            cond.append(Alert.id == int(value))
        q = q.filter(or_(*cond))
    size = min(limit, 300)
    if page:
        total = q.count()
        page = min(page, max(1, (total + size - 1) // size))
    rows = q.order_by(Alert.id.desc()).offset(max(0, page - 1) * size).limit(size).all()
    names = dict(db.query(Host.id, Host.name).filter(Host.id.in_([a.host_id for a in rows])).all())
    stamps = {r.target: r.ts for r in db.query(AuditLog.target, AuditLog.ts).filter(AuditLog.action == 'monitor.ack', AuditLog.target.in_([f'alert#{a.id}' for a in rows if a.ack_by]))}
    out = []
    for a in rows:
        d = _alert_brief(a)
        d['host_name'] = names.get(a.host_id, f'#{a.host_id}')
        stamp = stamps.get(f'alert#{a.id}')
        d['ack_at'] = stamp.isoformat() + 'Z' if stamp else None
        out.append(d)
    if page:
        return {'items': out, 'total': total, 'page': page, 'size': size}
    return out

@router.get('/alert-stats', dependencies=[Depends(require_perm('monitor_view'))])
def alert_stats(days: int=14, user=Depends(get_current_user), db: Session=Depends(get_db)):
    """告警统计分析：按天趋势、噪音主机/规则 TOP、MTTR、状态分布

    口径：北京时间按天分桶（created_at 存 UTC，+8h 取 date）。
    MTTR = resolved 告警的 (resolved_at - created_at) 平均值（分钟）。
    """
    from .orgs import visible_host_ids
    days = max(1, min(days, 90))
    now_bjt = datetime.utcnow() + timedelta(hours=8)
    start_bjt = (now_bjt - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    start_utc = start_bjt - timedelta(hours=8)
    aq = db.query(Alert).filter(Alert.created_at >= start_utc)
    ids = visible_host_ids(db, user)
    if ids is not None:
        aq = aq.filter(Alert.host_id.in_(ids or [0]))
    alerts = aq.all()
    host_names = {h.id: h.name for h in db.query(Host).all()}
    rule_names = {r.id: r.name for r in db.query(AlertRule).all()}
    buckets = {}
    for i in range(days):
        d = (start_bjt + timedelta(days=i)).date().isoformat()
        buckets[d] = {'date': d, 'total': 0, 'resolved': 0, 'firing': 0, 'suppressed': 0, 'escalated': 0}
    by_host: dict = {}
    by_rule: dict = {}
    by_metric: dict = {}
    mttr_list = []
    status_count = {'firing': 0, 'ack': 0, 'resolved': 0}
    for a in alerts:
        d = (a.created_at + timedelta(hours=8)).date().isoformat()
        b = buckets.get(d)
        if b:
            b['total'] += 1
            if a.status == 'resolved':
                b['resolved'] += 1
            elif a.status == 'firing':
                b['firing'] += 1
            if a.suppressed:
                b['suppressed'] += 1
            if (a.escalated_count or 0) > 0:
                b['escalated'] += 1
        if a.status in status_count:
            status_count[a.status] += 1
        hn = host_names.get(a.host_id, f'#{a.host_id}')
        by_host[hn] = by_host.get(hn, 0) + 1
        rn = rule_names.get(a.rule_id) or (f'基线:{a.metric}' if a.metric and str(a.metric).startswith('baseline_') else a.metric or '未知规则')
        by_rule[rn] = by_rule.get(rn, 0) + 1
        if a.metric:
            by_metric[a.metric] = by_metric.get(a.metric, 0) + 1
        if a.status == 'resolved' and a.resolved_at and a.created_at:
            mttr_list.append((a.resolved_at - a.created_at).total_seconds() / 60.0)
    top = lambda d, n=8: [{'name': k, 'count': v} for k, v in sorted(d.items(), key=lambda x: -x[1])[:n]]
    avg_mttr = round(sum(mttr_list) / len(mttr_list), 1) if mttr_list else None
    max_mttr = round(max(mttr_list), 1) if mttr_list else None
    total = len(alerts)
    return {'days': days, 'trend': list(buckets.values()), 'total': total, 'status': status_count, 'suppressed': sum((1 for a in alerts if a.suppressed)), 'escalated': sum((1 for a in alerts if (a.escalated_count or 0) > 0)), 'top_hosts': top(by_host), 'top_rules': top(by_rule), 'top_metrics': top(by_metric), 'mttr': {'avg_minutes': avg_mttr, 'max_minutes': max_mttr, 'resolved_count': len(mttr_list), 'resolve_rate': round(len(mttr_list) * 100.0 / total, 1) if total else None}}

@router.get('/alerts/{alert_id}/evidence')
def evidence(alert_id: int, user=Depends(get_current_user), db: Session=Depends(get_db)):
    a = _visible_alerts(db, user).filter(Alert.id == alert_id).first()
    if not a or not a.created_at or (not db.get(Host, a.host_id)):
        raise HTTPException(404, '告警或关联主机不存在')
    data = monitor_engine.alert_evidence(db, a)
    logs = db.query(NotifyLog).filter(NotifyLog.source.in_(['alert', 'baseline', 'escalation']), NotifyLog.ref == f'alert#{a.id}')
    data['deliveries'] = [_event_view(x) for x in logs.order_by(NotifyLog.id.desc()).limit(10)]
    return data

@router.get('/alerts/{alert_id}')
def alert_detail(alert_id: int, db: Session=Depends(get_db), user=Depends(get_current_user)):
    a = _visible_alerts(db, user).filter(Alert.id == alert_id).first()
    if not a:
        raise HTTPException(404, '告警不存在')
    return _alert_brief(a)

@router.post('/alerts/{alert_id}/ack')
def ack_alert(alert_id: int, db: Session=Depends(get_db), user=Depends(get_current_user)):
    q = _visible_alerts(db, user).filter(Alert.id == alert_id)
    found = q.with_entities(Alert.host_id).first()
    if not found:
        raise HTTPException(404, '告警不存在')
    actor = user.username
    changed = q.filter(Alert.status == 'firing').update({Alert.status: 'ack', Alert.ack_by: actor}, synchronize_session=False)
    if changed:
        host = db.get(Host, found.host_id)
        db.add(AuditLog(org_id=(host.org_id if host else user.org_id) or 1, user_id=actor, actor_type='human', action='monitor.ack', target=f'alert#{alert_id}', detail='firing -> ack', ts=datetime.utcnow()))
    db.commit()
    a = q.populate_existing().first()
    if not a:
        raise HTTPException(404, '告警不存在')
    return {**_alert_brief(a), 'changed': bool(changed)}

class ChannelIn(BaseModel):
    kind: str
    name: str
    target: str
    msg_type: str = 'wecom'
    secret: str = ''
    extra: dict = {}
    enabled: bool = True
SMS_PROVIDERS = ('aliyun', 'tencent')

def _validate_channel(body):
    import re
    body.name = body.name.strip()
    body.target = body.target.strip()
    if not 0 < len(body.name) <= 64 or len(body.target) > 512:
        raise HTTPException(400, '渠道名称或目标长度有误')
    if body.kind == 'email' and (not re.fullmatch('[^@,;\\s]+@[^@,;\\s]+\\.[^@,;\\s]+', body.target)):
        raise HTTPException(400, '请填写一个有效的收件邮箱')
    contact = body.extra.get('recipient')
    if contact is not None:
        if not isinstance(contact, dict) or not all((isinstance(contact.get(k, ''), str) for k in ('name', 'phone', 'email'))):
            raise HTTPException(400, '通知人信息格式有误')
        recipient = {k: contact.get(k, '').strip() for k in ('name', 'phone', 'email')}
        if len(recipient['name']) > 48 or len(recipient['email']) > 160 or (recipient['phone'] and (not re.fullmatch('[+0-9][0-9 ()-]{5,29}', recipient['phone']))) or (recipient['email'] and (not re.fullmatch('[^@,;\\s]+@[^@,;\\s]+\\.[^@,;\\s]+', recipient['email']))):
            raise HTTPException(400, '请核对联系人姓名、电话和邮箱')
        body.extra['recipient'] = recipient
    from ..enterprise import feature_enabled
    if not feature_enabled('advanced_channels') and (body.kind != 'webhook' or body.msg_type not in ('wecom', 'feishu', 'dingtalk')):
        raise HTTPException(403, '社区版支持飞书、企业微信、钉钉群机器人')
    if not body.target.strip() or body.target == '已配置':
        raise HTTPException(400, '缺少接收目标')
    if body.kind not in ('webhook', 'email', 'sms'):
        raise HTTPException(400, 'kind 必须是 webhook、email 或 sms')
    if body.kind == 'sms':
        from ..enterprise import feature_enabled
        if not feature_enabled('sms_alert'):
            raise HTTPException(403, '短信告警是专业版功能。激活 License 即可解锁（系统设置 → License 授权）。社区版可用邮件/企微/钉钉/飞书群机器人。')
    if body.kind == 'webhook':
        if body.msg_type not in ('wecom', 'dingtalk', 'feishu', 'raw'):
            raise HTTPException(400, 'msg_type 必须是 wecom/dingtalk/feishu/raw')
        if not body.target.startswith(('http://', 'https://')):
            raise HTTPException(400, 'webhook target 需以 http(s):// 开头')
    elif body.kind == 'sms':
        if body.msg_type not in SMS_PROVIDERS:
            raise HTTPException(400, '短信服务商必须是 aliyun 或 tencent')
        import re as _re
        phones = [p.strip() for p in body.target.split(',') if p.strip()]
        if not phones:
            raise HTTPException(400, '请填写至少一个手机号')
        for p in phones:
            if not _re.fullmatch('\\+?\\d{7,15}', p):
                raise HTTPException(400, f'手机号格式错误: {p}')
        ex = body.extra or {}
        if not ex.get('ak') or not ex.get('sk'):
            raise HTTPException(400, '短信渠道需配置 AccessKeyId 与 AccessKeySecret')
        if not ex.get('sign_name') or not ex.get('template_code'):
            raise HTTPException(400, '短信渠道需配置签名与模板')
        if body.msg_type == 'tencent' and (not ex.get('sdk_app_id')):
            raise HTTPException(400, '腾讯云短信需配置 SdkAppId')

def _manages_channels(user):
    from .orgs import user_org_id
    from ..rbac import has_perm
    return user_org_id(user) == 1 and has_perm(user, 'monitor_manage')

def _channel_manager(user=Depends(require_perm('monitor_manage'))):
    if not _manages_channels(user):
        raise HTTPException(403, '仅平台运维可管理共享通知渠道')
    return user

def _channel_brief(c) -> dict:
    d = {'id': c.id, 'kind': c.kind, 'name': c.name, 'target': '已配置' if c.target else '', 'msg_type': c.msg_type, 'has_secret': bool(c.secret), 'enabled': c.enabled}
    if c.kind == 'sms':
        import json as _json
        try:
            ex = _json.loads(c.extra or '{}')
        except Exception:
            ex = {}
        ak = str(ex.get('ak', ''))
        d['extra'] = {'ak_masked': ak[:4] + '****' + ak[-4:] if len(ak) > 8 else '****', 'has_sk': bool(ex.get('sk')), 'sign_name': ex.get('sign_name', ''), 'template_code': ex.get('template_code', ''), 'sdk_app_id': ex.get('sdk_app_id', ''), 'param_key': ex.get('param_key', 'content'), 'param_mode': ex.get('param_mode', 'title')}
    import json as _codec
    try:
        contact = _codec.loads(c.extra or '{}').get('recipient') or {}
        d['recipient'] = {k: str(contact.get(k, '')) for k in ('name', 'phone', 'email')}
    except (TypeError, ValueError, AttributeError):
        d['recipient'] = {}
    return d

@router.get('/channels')
def list_channels(db: Session=Depends(get_db), user=Depends(get_current_user)):
    return [_channel_brief(c) if _manages_channels(user) else dict(id=c.id, kind=c.kind, name=c.name, msg_type=c.msg_type, enabled=c.enabled) for c in db.query(NotifyChannel).order_by(NotifyChannel.id).all()]

@router.post('/channels', dependencies=[Depends(_channel_manager)])
def create_channel(body: ChannelIn, db: Session=Depends(get_db)):
    _validate_channel(body)
    import json as _json
    d = body.model_dump()
    d['extra'] = _json.dumps(d.get('extra') or {}, ensure_ascii=False)
    c = NotifyChannel(**d)
    db.add(c)
    db.commit()
    db.refresh(c)
    return {'id': c.id, 'name': c.name}

@router.put('/channels/{cid}', dependencies=[Depends(_channel_manager)])
def update_channel(cid: int, body: ChannelIn, db: Session=Depends(get_db)):
    """更新渠道；sms 的 ak/sk 留空 = 保留原值"""
    c = db.get(NotifyChannel, cid)
    if not c:
        raise HTTPException(404, '渠道不存在')
    import json as _json
    if 'recipient' not in body.extra:
        try:
            saved = _json.loads(c.extra or '{}').get('recipient')
            if saved:
                body.extra['recipient'] = saved
        except (AttributeError, ValueError, TypeError):
            pass
    if c.kind == body.kind and c.msg_type == body.msg_type:
        if not body.target.strip() or body.target == '已配置' or body.target == c.target[:40] + '…':
            body.target = c.target
        if body.target == c.target and (not body.secret):
            body.secret = c.secret or ''
    if body.kind == 'sms':
        try:
            old_ex = _json.loads(c.extra or '{}')
        except Exception:
            old_ex = {}
        new_ex = dict(body.extra or {})
        if not new_ex.get('sk') and old_ex.get('sk'):
            new_ex['sk'] = old_ex['sk']
        if (not new_ex.get('ak') or '****' in str(new_ex.get('ak'))) and old_ex.get('ak'):
            new_ex['ak'] = old_ex['ak']
        body.extra = new_ex
        body.secret = body.secret or c.secret or ''
    _validate_channel(body)
    d = body.model_dump()
    d['extra'] = _json.dumps(d.get('extra') or {}, ensure_ascii=False)
    for k, v in d.items():
        setattr(c, k, v)
    db.commit()
    return _channel_brief(c)

@router.post('/channels/{cid}/test', dependencies=[Depends(_channel_manager)])
def test_channel(cid: int, db: Session=Depends(get_db), user=Depends(_channel_manager)):
    """发送测试消息，验证渠道连通性（加签是否正确当场可见）"""
    c = db.get(NotifyChannel, cid)
    if not c or not c.enabled:
        raise HTTPException(409, '渠道不存在或已停用')
    ok, err = deliver(c, 'AibotOps 渠道测试', f'AibotOps 渠道测试\n渠道名称 {c.name}')
    db.add(AuditLog(action='notify.test', actor_type='human', org_id=user.org_id or 1, user_id=user.username, target=f'channel#{cid}', detail='已受理' if ok else err[:200]))
    db.commit()
    return {'ok': ok, 'err': err}

@router.delete('/channels/{cid}', dependencies=[Depends(_channel_manager)])
def delete_channel(cid: int, db: Session=Depends(get_db)):
    c = db.get(NotifyChannel, cid)
    if c:
        for primary, secondary in db.query(AlertRule.channels, AlertRule.escalate_channels).all():
            if str(cid) in {x.strip() for x in ((primary or '') + ',' + (secondary or '')).split(',')}:
                raise HTTPException(409, '该渠道已绑定告警或升级规则，请先解除关联')
        db.delete(c)
        db.commit()
    return {'ok': True}

class MaintIn(BaseModel):
    name: str
    host_ids: str = ''
    start_at: str
    end_at: str
    reason: str = ''
    enabled: bool = True

def _parse_local_dt(s: str) -> datetime:
    """datetime-local 字符串（北京时间）→ UTC datetime 存储"""
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        raise HTTPException(400, f'时间格式错误: {s}')
    return dt - timedelta(hours=8)

@router.get('/maintenance', dependencies=[Depends(require_perm('monitor_view'))])
def list_maintenance(db: Session=Depends(get_db)):
    now = datetime.utcnow()
    out = []
    for w in db.query(MaintenanceWindow).order_by(MaintenanceWindow.start_at.desc()).all():
        state = 'active' if w.enabled and w.start_at <= now <= w.end_at else 'upcoming' if w.enabled and w.start_at > now else 'ended'
        out.append({'id': w.id, 'name': w.name, 'host_ids': w.host_ids or '', 'start_at': (w.start_at + timedelta(hours=8)).strftime('%Y-%m-%dT%H:%M'), 'end_at': (w.end_at + timedelta(hours=8)).strftime('%Y-%m-%dT%H:%M'), 'reason': w.reason or '', 'enabled': w.enabled, 'state': state, 'created_by': w.created_by or ''})
    return out

@router.post('/maintenance', dependencies=[Depends(require_perm('monitor_manage'))])
def create_maintenance(body: MaintIn, user=Depends(get_current_user), db: Session=Depends(get_db)):
    start = _parse_local_dt(body.start_at)
    end = _parse_local_dt(body.end_at)
    if not body.name.strip():
        raise HTTPException(400, '名称必填')
    if end <= start:
        raise HTTPException(400, '结束时间必须晚于开始时间')
    if (end - start).total_seconds() > 7 * 86400:
        raise HTTPException(400, '单个维护窗口最长 7 天')
    w = MaintenanceWindow(name=body.name.strip(), host_ids=body.host_ids, start_at=start, end_at=end, reason=body.reason.strip(), enabled=body.enabled, created_by=getattr(user, 'username', '') or '')
    db.add(w)
    db.add(AuditLog(action='maintenance.create', actor_type='human', target=body.name, detail=f"{body.start_at} ~ {body.end_at} hosts={body.host_ids or 'ALL'}"))
    db.commit()
    db.refresh(w)
    return {'id': w.id, 'name': w.name}

@router.put('/maintenance/{wid}', dependencies=[Depends(require_perm('monitor_manage'))])
def update_maintenance(wid: int, body: MaintIn, db: Session=Depends(get_db)):
    w = db.get(MaintenanceWindow, wid)
    if not w:
        raise HTTPException(404, '窗口不存在')
    start = _parse_local_dt(body.start_at)
    end = _parse_local_dt(body.end_at)
    if end <= start:
        raise HTTPException(400, '结束时间必须晚于开始时间')
    w.name = body.name.strip()
    w.host_ids = body.host_ids
    w.start_at = start
    w.end_at = end
    w.reason = body.reason.strip()
    w.enabled = body.enabled
    db.add(AuditLog(action='maintenance.update', actor_type='human', target=w.name))
    db.commit()
    return {'ok': True}

@router.delete('/maintenance/{wid}', dependencies=[Depends(require_perm('monitor_manage'))])
def delete_maintenance(wid: int, db: Session=Depends(get_db)):
    w = db.get(MaintenanceWindow, wid)
    if w:
        db.add(AuditLog(action='maintenance.delete', actor_type='human', target=w.name))
        db.delete(w)
        db.commit()
    return {'ok': True}

class MuteIn(BaseModel):
    name: str
    rule_id: Optional[int] = None
    host_id: Optional[int] = None
    metric: str = ''
    start_at: str
    end_at: str
    reason: str = ''
    enabled: bool = True

@router.get('/mutes', dependencies=[Depends(require_perm('monitor_view'))])
def list_mutes(db: Session=Depends(get_db)):
    now = datetime.utcnow()
    out = []
    for m in db.query(AlertMute).order_by(AlertMute.start_at.desc()).all():
        state = 'active' if m.enabled and m.start_at <= now <= m.end_at else 'upcoming' if m.enabled and m.start_at > now else 'ended'
        out.append({'id': m.id, 'name': m.name, 'rule_id': m.rule_id, 'host_id': m.host_id, 'metric': m.metric or '', 'start_at': (m.start_at + timedelta(hours=8)).strftime('%Y-%m-%dT%H:%M'), 'end_at': (m.end_at + timedelta(hours=8)).strftime('%Y-%m-%dT%H:%M'), 'reason': m.reason or '', 'enabled': m.enabled, 'state': state, 'created_by': m.created_by or ''})
    return out

@router.post('/mutes', dependencies=[Depends(require_perm('monitor_manage'))])
def create_mute(body: MuteIn, user=Depends(get_current_user), db: Session=Depends(get_db)):
    start = _parse_local_dt(body.start_at)
    end = _parse_local_dt(body.end_at)
    if not body.name.strip():
        raise HTTPException(400, '名称必填')
    if end <= start:
        raise HTTPException(400, '结束时间必须晚于开始时间')
    if (end - start).total_seconds() > 30 * 86400:
        raise HTTPException(400, '单个静默规则最长 30 天')
    if not body.rule_id and (not body.host_id) and (not (body.metric or '').strip()):
        raise HTTPException(400, '至少指定一个维度（规则/主机/指标），禁止全局静默')
    if (body.metric or '').strip() and body.metric not in ('cpu_percent', 'mem_percent', 'disk_percent', 'load1', 'net_rx_kb', 'net_tx_kb', 'gpu_percent', 'gpu_mem_percent', 'gpu_temp'):
        raise HTTPException(400, f'指标非法: {body.metric}')
    if body.rule_id and (not db.get(AlertRule, body.rule_id)):
        raise HTTPException(400, f'规则 #{body.rule_id} 不存在')
    if body.host_id and (not db.get(Host, body.host_id)):
        raise HTTPException(400, f'主机 #{body.host_id} 不存在')
    m = AlertMute(name=body.name.strip(), rule_id=body.rule_id, host_id=body.host_id, metric=(body.metric or '').strip(), start_at=start, end_at=end, reason=body.reason.strip(), enabled=body.enabled, created_by=getattr(user, 'username', '') or '')
    db.add(m)
    db.add(AuditLog(action='mute.create', actor_type='human', target=m.name, detail=f"rule={body.rule_id or 'ANY'} host={body.host_id or 'ANY'} metric={body.metric or 'ANY'} {body.start_at}~{body.end_at}"))
    db.commit()
    db.refresh(m)
    return {'id': m.id, 'name': m.name}

@router.put('/mutes/{mid}', dependencies=[Depends(require_perm('monitor_manage'))])
def update_mute(mid: int, body: MuteIn, db: Session=Depends(get_db)):
    m = db.get(AlertMute, mid)
    if not m:
        raise HTTPException(404, '静默规则不存在')
    start = _parse_local_dt(body.start_at)
    end = _parse_local_dt(body.end_at)
    if end <= start:
        raise HTTPException(400, '结束时间必须晚于开始时间')
    if not body.rule_id and (not body.host_id) and (not (body.metric or '').strip()):
        raise HTTPException(400, '至少指定一个维度，禁止全局静默')
    m.name = body.name.strip()
    m.rule_id = body.rule_id
    m.host_id = body.host_id
    m.metric = (body.metric or '').strip()
    m.start_at = start
    m.end_at = end
    m.reason = body.reason.strip()
    m.enabled = body.enabled
    db.add(AuditLog(action='mute.update', actor_type='human', target=m.name))
    db.commit()
    return {'ok': True}

@router.delete('/mutes/{mid}', dependencies=[Depends(require_perm('monitor_manage'))])
def delete_mute(mid: int, db: Session=Depends(get_db)):
    m = db.get(AlertMute, mid)
    if m:
        db.add(AuditLog(action='mute.delete', actor_type='human', target=m.name))
        db.delete(m)
        db.commit()
    return {'ok': True}
from ..notifylog_models import NotifyLog
from ..notify_log import safe_error, deliver, record_attempt

def _delivery_scope(db, user):
    """Historical rows have no org_id. Resolve references within the user's organization."""
    from .orgs import is_platform_admin, user_org_id
    from ..service_models import ServiceCheck
    from ..logwatch_models import LogWatchRule
    from ..backup_models import BackupPolicy
    from ..report_models import Report
    from ..sec_models import SecEvent
    from sqlalchemy import String, cast, literal, or_, select
    q = db.query(NotifyLog)
    if is_platform_admin(user):
        return q
    org = user_org_id(user)

    def refs(prefix, model):
        return select(literal(prefix + '#') + cast(model.id, String)).where(model.org_id == org)
    alerts = select(literal('alert#') + cast(Alert.id, String)).join_from(Alert, Host, Alert.host_id == Host.id).where(Host.org_id == org)
    conditions = [NotifyLog.source.in_(['alert', 'baseline', 'escalation']) & NotifyLog.ref.in_(alerts)]
    for src, key, model in [('service', 'service', ServiceCheck), ('backup', 'policy', BackupPolicy), ('logwatch', 'rule', LogWatchRule), ('report', 'report', Report), ('sec', 'sec', SecEvent)]:
        conditions.append((NotifyLog.source == src) & NotifyLog.ref.in_(refs(key, model)))
    return q.filter(or_(*conditions))

def _event_view(r):

    def dt(t):
        return t.isoformat() if t else None
    return dict(id=r.id, channel_id=r.channel_id, channel_name=r.channel_name, kind=r.kind, source=r.source, ref=r.ref, title=r.title, status=r.status, error=safe_error(r.error), retry_count=r.retry_count or 0, next_retry_at=dt(r.next_retry_at) if r.status == 'retrying' else None, created_at=dt(r.created_at), sent_at=dt(r.sent_at) if r.status in ('ok', 'sent_retry') else None)

def _delivery_counts(q):
    counts = dict(q.with_entities(NotifyLog.status, func.count(NotifyLog.id)).group_by(NotifyLog.status).all())
    return counts

@router.get('/notify-diagnostics')
def notify_diagnostics(hours: int=24, user=Depends(get_current_user), db: Session=Depends(get_db)):
    from ..notify_health import report
    if hours not in (24, 168, 720):
        raise HTTPException(422, '仅支持24小时、7天、30天')
    return report(db, _delivery_scope(db, user), hours, _manages_channels(user))

@router.get('/notify-logs')
def list_notify_logs(status: str='', source: str='', channel_id: int=0, limit: int=100, user=Depends(get_current_user), db: Session=Depends(get_db), page: int=0, search: str='', hours: int=0, anchor: int=0):
    q = _delivery_scope(db, user)
    if hours not in (0, 24, 168, 720) or page < 0 or anchor < 0 or (len(search) > 120):
        raise HTTPException(422, '筛选参数不正确')
    if hours:
        q = q.filter(NotifyLog.created_at >= datetime.utcnow() - timedelta(hours=hours))
    size = max(1, min(limit, 500))
    if page:
        top = anchor or q.with_entities(func.max(NotifyLog.id)).scalar() or 0
        q = q.filter(NotifyLog.id <= top)
        sources = sorted((r[0] for r in q.with_entities(NotifyLog.source).distinct() if r[0]))
    if source:
        q = q.filter(NotifyLog.source == source)
    if channel_id:
        q = q.filter(NotifyLog.channel_id == channel_id)
    if search.strip():
        from sqlalchemy import or_
        term = search.strip()
        q = q.filter(or_(*(column.contains(term, autoescape=True) for column in (NotifyLog.ref, NotifyLog.title, NotifyLog.channel_name))))
    if page:
        counts = _delivery_counts(q)
    if status:
        q = q.filter(NotifyLog.status.in_(['ok', 'sent_retry']) if status == 'ok' else NotifyLog.status == status)
    if page:
        total = q.count()
        page = min(page, max(1, (total + size - 1) // size))
    rows = q.order_by(NotifyLog.id.desc()).offset((page - 1) * size if page else 0).limit(size).all()
    items = [_event_view(row) for row in rows]
    if not page:
        return items
    from ..notify_health import reasons
    from ..rbac import has_perm
    if has_perm(user, 'monitor_manage'):
        blocks = reasons(db, rows)
        for item in items:
            item['resend_blocked'] = blocks.get(item['id'], '')
    return dict(items=items, page=page, total=total, counts=counts, sources=sources, anchor=top)

@router.get('/notify-logs/sources')
def notify_log_sources(user=Depends(get_current_user), db: Session=Depends(get_db)):
    q = _delivery_scope(db, user)
    return dict(sources=sorted((r[0] for r in q.with_entities(NotifyLog.source).distinct() if r[0])), counts=_delivery_counts(q))

def _lock_delivery(db, user, nid):
    q = _delivery_scope(db, user).filter(NotifyLog.id == nid)
    row = q.with_for_update(skip_locked=True).first()
    if row is not None:
        return row
    if q.count():
        raise HTTPException(409, '该记录正在处理，请稍后刷新')
    raise HTTPException(404, '未找到投递记录')

def _delivery_audit(db, user, row, action, result):
    db.add(AuditLog(action=action, actor_type='human', user_id=getattr(user, 'username', ''), org_id=getattr(user, 'org_id', 1) or 1, target=f'notify#{row.id}', detail=result))

@router.post('/notify-logs/{nid}/resend', dependencies=[Depends(require_perm('monitor_manage'))])
def resend_notify_log(nid: int, user=Depends(get_current_user), db: Session=Depends(get_db)):
    row = _lock_delivery(db, user, nid)
    if row.status != 'failed':
        raise HTTPException(409, '仅可补发已停止重试的失败记录')
    ch = db.get(NotifyChannel, row.channel_id)
    from ..notify_health import blocked, NotifyBinding
    saved = db.get(NotifyBinding, nid)
    reason = blocked(db, row, ch, saved.digest if saved else '')
    if reason:
        _delivery_audit(db, user, row, 'notify.blocked', reason)
        db.commit()
        raise HTTPException(409, reason)
    ok, err = deliver(ch, row.title, row.body)
    record_attempt(row, ok, err, 0)
    result = '已受理' if ok else '补发失败，已安排自动重试' if row.status == 'retrying' else row.error
    _delivery_audit(db, user, row, 'notify.resend', result)
    db.commit()
    if not ok:
        raise HTTPException(502, result)
    return {'ok': True}

@router.delete('/notify-logs/{nid}', dependencies=[Depends(require_perm('monitor_manage'))])
def delete_notify_log(nid: int, user=Depends(get_current_user), db: Session=Depends(get_db)):
    row = _lock_delivery(db, user, nid)
    if row.status == 'retrying':
        raise HTTPException(409, '自动重试中的记录不可删除')
    _delivery_audit(db, user, row, 'notify.delete', '删除投递记录')
    db.delete(row)
    db.commit()
    return {'ok': True}

@router.get('/notify-templates', dependencies=[Depends(require_perm('monitor_view'))])
def list_templates():
    from ..notify_templates import get_templates
    return get_templates()

class TplIn(BaseModel):
    title: str = ''
    body: str = ''

@router.put('/notify-templates/{kind}', dependencies=[Depends(require_perm('monitor_manage'))])
def save_template(kind: str, body: TplIn, db: Session=Depends(get_db)):
    from ..notify_templates import set_template
    try:
        tpl = set_template(kind, body.title.strip(), body.body.strip())
    except KeyError as e:
        raise HTTPException(404, str(e))
    db.add(AuditLog(action='notify_template.save', actor_type='human', target=kind, detail=f"custom={tpl['customized']}"))
    db.commit()
    return tpl

@router.post('/notify-templates/{kind}/preview', dependencies=[Depends(require_perm('monitor_view'))])
def preview_template(kind: str, body: TplIn):
    """保存前所见即所得预览（用示例数据渲染）"""
    from ..notify_templates import render_preview
    r = render_preview(kind, body.title.strip(), body.body.strip())
    if r.get('error'):
        raise HTTPException(400, r['error'])
    return r

@router.post('/collect-now', dependencies=[Depends(require_perm('monitor_manage'))])
def collect_now():
    """立即触发一轮采集（调试用）"""
    monitor_engine.collect_once()
    return {'ok': True}

@router.post('/reset-silence', dependencies=[Depends(require_perm('monitor_manage'))])
def reset_silence(rule_id: int=0):
    """重置告警静默状态（处理完故障后让告警可立即重新触发）。
    rule_id=0 清全部；否则只清该规则。"""
    n = monitor_engine.clear_silence(rule_id)
    return {'ok': True, 'cleared': n}

class RouteRecipients(BaseModel):
    channel_ids: list[int]
    expected: str

@router.put('/rules/{rule_id}/recipients')
def set_recipients(rule_id: int, body: RouteRecipients, user=Depends(_channel_manager), db: Session=Depends(get_db)):
    rule = db.get(AlertRule, rule_id)
    if not rule:
        raise HTTPException(404, '规则不存在')
    ids = list(dict.fromkeys(body.channel_ids))
    raw = ','.join(map(str, ids))
    if len(raw) > 255 or any((i <= 0 for i in ids)):
        raise HTTPException(400, '渠道数量或编号有误')
    if ids and db.query(NotifyChannel).filter(NotifyChannel.id.in_(ids), NotifyChannel.enabled.is_(True)).count() != len(ids):
        raise HTTPException(409, '有渠道已停用或移除，请刷新后重新选择')
    count = db.query(AlertRule).filter(AlertRule.id == rule_id, func.coalesce(AlertRule.channels, '') == body.expected).update({AlertRule.channels: raw}, synchronize_session=False)
    if count != 1:
        db.rollback()
        raise HTTPException(409, '该规则的收件人已变更，请刷新后核对')
    db.add(AuditLog(action='monitor.recipients', org_id=1, actor_type='human', user_id=user.username[:64], target=f'rule#{rule_id}', detail='channels=' + raw))
    db.commit()
    db.refresh(rule)
    return _rule_brief(rule)
