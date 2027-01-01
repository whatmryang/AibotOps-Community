"""审计日志路由：查询/筛选/统计/CSV导出（治理审计）"""
import io, re, csv
from sqlalchemy import func
from ..rbac import effective_role
from .orgs import is_platform_admin, user_org_id
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session
from ..db import get_db
from ..deps import get_current_user, require_perm
from ..models import AuditLog
router = APIRouter(prefix='/api/audit', tags=['audit'], dependencies=[Depends(get_current_user)])

def _parse_ts(s: str, end: bool=False):
    """北京时间 YYYY-MM-DD → UTC datetime（end=True 取次日零点=当天末尾）"""
    try:
        d = datetime.strptime(s, '%Y-%m-%d')
    except ValueError:
        raise HTTPException(400, f'日期格式错误（应 YYYY-MM-DD）: {s}')
    if end:
        d = d + timedelta(days=1)
    return d - timedelta(hours=8)

def _scoped_q(db, q, user):
    if is_platform_admin(user):
        return q
    q = q.filter(AuditLog.org_id == user_org_id(user))
    if effective_role(user) != 'admin':
        q = q.filter(AuditLog.user_id == user.username, AuditLog.actor_type == 'human')
        if getattr(user, 'created_at', None):
            q = q.filter(AuditLog.ts >= user.created_at)
    return q
_sensitive = re.compile('(?i)(["\']?(?:password|passwd|pwd|secret|client_secret|api[_-]?key|access_token|refresh_token|token|authorization|cookie|密码|密钥)["\']?\\s*[:=]\\s*)(?:"[^"]*"|\'[^\']*\'|(?:bearer\\s+)?[^\\s,;}&]+)')

def _redact(v):
    s = str(v or '')
    if 'PRIVATE KEY-----' in s:
        return '[已隐藏密钥内容]'
    s = _sensitive.sub(lambda m: m[1] + '***', s)
    s = re.sub('(?i)\\bBearer\\s+\\S+', 'Bearer ***', s)
    s = re.sub('(?i)\\bsk-[\\w-]{10,}', '***', s)
    s = re.sub('(?i)(https?://)[^\\s/@]+@', '\\1***@', s)
    return s

def _filtered(db, actor_type, action, user_id, start, end, kw, exact=False, target_user=0):
    q = db.query(AuditLog)
    if actor_type:
        q = q.filter(AuditLog.actor_type == actor_type)
    if action:
        q = q.filter(AuditLog.action == action if exact else AuditLog.action.startswith(action[:64], autoescape=True))
    if user_id:
        q = q.filter(AuditLog.user_id.contains(user_id.strip()[:64], autoescape=True))
    if start and end and (_parse_ts(start) > _parse_ts(end)):
        raise HTTPException(400, '开始日期不能晚于结束日期')
    if start:
        q = q.filter(AuditLog.ts >= _parse_ts(start))
    if end:
        q = q.filter(AuditLog.ts < _parse_ts(end, end=True))
    if target_user:
        q = q.filter(AuditLog.action.startswith('user.'), AuditLog.detail.startswith(f'uid={target_user} '))
    if kw.strip():
        word = kw.strip()[:120]
        q = q.filter(AuditLog.target.contains(word, autoescape=True) | AuditLog.action.contains(word, autoescape=True))
    return q

def _view(r):
    return dict(id=r.id, org_id=r.org_id, user_id=r.user_id, actor_type=r.actor_type, action=r.action, target=_redact(r.target), detail=_redact(r.detail), ts=r.ts.isoformat() if r.ts else None)

@router.get('/logs')
def logs(limit: int=100, actor_type: str='', action: str='', user_id: str='', start: str='', end: str='', kw: str='', me=Depends(get_current_user), db: Session=Depends(get_db), page: int=0, anchor: int=0, exact: bool=False, target_user: int=0):
    q = _scoped_q(db, _filtered(db, actor_type, action, user_id, start, end, kw, exact, target_user), me)
    size = min(500, max(1, limit))
    if page < 1:
        return [_view(r) for r in q.order_by(AuditLog.id.desc()).limit(size)]
    top = anchor if anchor > 0 else q.with_entities(func.max(AuditLog.id)).scalar() or 0
    q = q.filter(AuditLog.id <= top)
    total = q.count()
    page = min(page, max(1, (total + size - 1) // size))
    rows = q.order_by(AuditLog.id.desc()).offset((page - 1) * size).limit(size)
    return dict(total=total, page=page, anchor=top, items=[_view(r) for r in rows])

@router.get('/actions')
def distinct_actions(me=Depends(get_current_user), db: Session=Depends(get_db)):
    """全部出现过的 action（筛选下拉用）"""
    rows = _scoped_q(db, db.query(AuditLog.action).distinct(), me).all()
    return sorted({r[0] for r in rows if r[0]})

@router.get('/stats')
def stats(days: int=14, me=Depends(get_current_user), db: Session=Depends(get_db)):
    """审计统计：按天量、TOP 操作、执行者分布、AI/人工/系统占比"""
    days = max(1, min(days, 90))
    now_bjt = datetime.utcnow() + timedelta(hours=8)
    start_bjt = (now_bjt - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    start_utc = start_bjt - timedelta(hours=8)
    rows = _scoped_q(db, db.query(AuditLog.ts, AuditLog.action, AuditLog.actor_type, AuditLog.user_id).filter(AuditLog.ts >= start_utc, AuditLog.ts <= datetime.utcnow()), me).yield_per(1000)
    total = 0
    buckets = {}
    for i in range(days):
        d = (start_bjt + timedelta(days=i)).date().isoformat()
        buckets[d] = {'date': d, 'total': 0, 'ai': 0, 'human': 0, 'system': 0}
    by_action: dict = {}
    by_actor_type = {'ai': 0, 'human': 0, 'system': 0}
    by_user: dict = {}
    for r in rows:
        total += 1
        d = (r.ts + timedelta(hours=8)).date().isoformat() if r.ts else None
        b = buckets.get(d) if d else None
        at = r.actor_type or 'system'
        if b:
            b['total'] += 1
            if at in b:
                b[at] += 1
        by_action[r.action or '?'] = by_action.get(r.action or '?', 0) + 1
        by_actor_type[at] = by_actor_type.get(at, 0) + 1
        who = r.user_id or ('AI' if at == 'ai' else 'system')
        by_user[who] = by_user.get(who, 0) + 1
    top = lambda d, n=10: [{'name': k, 'count': v} for k, v in sorted(d.items(), key=lambda x: -x[1])[:n]]
    return {'days': days, 'total': total, 'trend': list(buckets.values()), 'top_actions': top(by_action), 'top_users': top(by_user, 8), 'by_actor_type': by_actor_type}

@router.get('/export.csv', dependencies=[Depends(require_perm('settings_manage'))])
def export_csv(actor_type: str='', action: str='', user_id: str='', start: str='', end: str='', kw: str='', me=Depends(get_current_user), db: Session=Depends(get_db), anchor: int=0, exact: bool=False, target_user: int=0):
    q = _scoped_q(db, _filtered(db, actor_type, action, user_id, start, end, kw, exact, target_user), me)
    if anchor > 0:
        q = q.filter(AuditLog.id <= anchor)
    if q.limit(50001).count() > 50000:
        raise HTTPException(400, '超过五万条，请缩小范围后导出')
    buf = io.StringIO(newline='')
    writer = csv.writer(buf)
    writer.writerow(['ID', '时间(北京)', '组织', '执行者类型', '用户', '操作', '对象', '详情'])

    def cell(v):
        s = str(v if v is not None else '')
        return "'" + s if s.lstrip(' \t\n\r\ufeff').startswith(('=', '+', '-', '@')) or s.startswith(('\t', '\n', '\r')) else s
    count = 0
    for r in q.order_by(AuditLog.id.desc()).limit(50001).yield_per(500):
        count += 1
        if count > 50000:
            raise HTTPException(400, '请缩小范围后重试')
        ts = (r.ts + timedelta(hours=8)).strftime('%Y-%m-%d %H:%M:%S') if r.ts else ''
        row = _view(r)
        writer.writerow([cell(x) for x in [r.id, ts, r.org_id, r.actor_type, r.user_id, r.action, row['target'], row['detail']]])
    db.add(AuditLog(org_id=user_org_id(me), user_id=me.username[:64], actor_type='human', action='audit.export', target='audit.csv', detail=f'rows={count}'))
    db.commit()
    filename = 'aibotops_audit_' + datetime.utcnow().strftime('%Y%m%d_%H%M') + '.csv'
    return Response(content=buf.getvalue().encode('utf-8-sig'), media_type='text/csv', headers={'Content-Disposition': 'attachment; filename=' + filename, 'Cache-Control': 'no-store'})
