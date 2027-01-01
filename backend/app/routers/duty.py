"""值班排班 API：轮值表 CRUD、换班覆盖、当前值班人、排班预览"""
import json
from datetime import datetime, date, timedelta
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from ..db import get_db
from ..deps import get_current_user, require_perm
from ..models import AuditLog
from ..duty_models import DutyRoster, DutyOverride
from ..duty_engine import on_duty, schedule_range, parse_members
router = APIRouter(prefix='/api/duty', tags=['duty'], dependencies=[Depends(require_perm('monitor_view'))])

class MemberIn(BaseModel):
    name: str
    phone: str = ''
    email: str = ''

class RosterIn(BaseModel):
    name: str
    members: list
    rotation: str = 'day'
    start_date: str
    enabled: bool = True

def _parse_date(s: str) -> date:
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        raise HTTPException(400, f'日期格式错误（应 YYYY-MM-DD）: {s}')

def _roster_brief(r: DutyRoster) -> dict:
    return {'id': r.id, 'name': r.name, 'members': parse_members(r.members), 'rotation': r.rotation, 'start_date': (r.start_date + timedelta(hours=8)).strftime('%Y-%m-%d') if r.start_date else '', 'enabled': r.enabled, 'created_by': r.created_by or ''}

@router.get('/now')
def duty_now():
    """当前值班人（供 Dashboard/AI 工具调用）"""
    return on_duty()

@router.get('/rosters')
def list_rosters(db: Session=Depends(get_db)):
    return [_roster_brief(r) for r in db.query(DutyRoster).order_by(DutyRoster.id).all()]

@router.post('/rosters', dependencies=[Depends(require_perm('monitor_manage'))])
def create_roster(body: RosterIn, user=Depends(get_current_user), db: Session=Depends(get_db)):
    if not body.name.strip():
        raise HTTPException(400, '名称必填')
    if body.rotation not in ('day', 'week'):
        raise HTTPException(400, 'rotation 必须是 day 或 week')
    members = [{'name': (m.get('name') or '').strip(), 'phone': (m.get('phone') or '').strip(), 'email': (m.get('email') or '').strip()} for m in body.members if isinstance(m, dict) and (m.get('name') or '').strip()]
    if len(members) < 2:
        raise HTTPException(400, '至少 2 名成员才能轮值')
    start = _parse_date(body.start_date)
    r = DutyRoster(name=body.name.strip(), members=json.dumps(members, ensure_ascii=False), rotation=body.rotation, start_date=datetime(start.year, start.month, start.day) - timedelta(hours=8), enabled=body.enabled, created_by=getattr(user, 'username', '') or '')
    db.add(r)
    db.add(AuditLog(action='duty.roster.create', actor_type='human', target=r.name, detail=f'rotation={r.rotation} members={len(members)} start={body.start_date}'))
    db.commit()
    db.refresh(r)
    return {'id': r.id, 'name': r.name}

@router.put('/rosters/{rid}', dependencies=[Depends(require_perm('monitor_manage'))])
def update_roster(rid: int, body: RosterIn, db: Session=Depends(get_db)):
    r = db.get(DutyRoster, rid)
    if not r:
        raise HTTPException(404, '轮值表不存在')
    if body.rotation not in ('day', 'week'):
        raise HTTPException(400, 'rotation 必须是 day 或 week')
    members = [{'name': (m.get('name') or '').strip(), 'phone': (m.get('phone') or '').strip(), 'email': (m.get('email') or '').strip()} for m in body.members if isinstance(m, dict) and (m.get('name') or '').strip()]
    if len(members) < 2:
        raise HTTPException(400, '至少 2 名成员才能轮值')
    start = _parse_date(body.start_date)
    r.name = body.name.strip()
    r.members = json.dumps(members, ensure_ascii=False)
    r.rotation = body.rotation
    r.start_date = datetime(start.year, start.month, start.day) - timedelta(hours=8)
    r.enabled = body.enabled
    db.add(AuditLog(action='duty.roster.update', actor_type='human', target=r.name))
    db.commit()
    return {'ok': True}

@router.delete('/rosters/{rid}', dependencies=[Depends(require_perm('monitor_manage'))])
def delete_roster(rid: int, db: Session=Depends(get_db)):
    r = db.get(DutyRoster, rid)
    if r:
        db.query(DutyOverride).filter(DutyOverride.roster_id == rid).delete()
        db.add(AuditLog(action='duty.roster.delete', actor_type='human', target=r.name))
        db.delete(r)
        db.commit()
    return {'ok': True}

@router.get('/rosters/{rid}/schedule')
def roster_schedule(rid: int, days: int=14):
    """未来 N 天排班预览（默认14，最长90）"""
    rows = schedule_range(rid, days)
    if not rows:
        raise HTTPException(404, '轮值表不存在')
    return rows

class OverrideIn(BaseModel):
    duty_date: str
    member_name: str
    member_phone: str = ''
    reason: str = ''

@router.post('/rosters/{rid}/overrides', dependencies=[Depends(require_perm('monitor_manage'))])
def add_override(rid: int, body: OverrideIn, user=Depends(get_current_user), db: Session=Depends(get_db)):
    r = db.get(DutyRoster, rid)
    if not r:
        raise HTTPException(404, '轮值表不存在')
    if not body.member_name.strip():
        raise HTTPException(400, '值班人姓名必填')
    d = _parse_date(body.duty_date)
    o = db.query(DutyOverride).filter(DutyOverride.roster_id == rid, DutyOverride.duty_date == datetime(d.year, d.month, d.day)).first()
    if o:
        o.member_name = body.member_name.strip()
        o.member_phone = body.member_phone.strip()
        o.reason = body.reason.strip()
    else:
        o = DutyOverride(roster_id=rid, duty_date=datetime(d.year, d.month, d.day), member_name=body.member_name.strip(), member_phone=body.member_phone.strip(), reason=body.reason.strip())
        db.add(o)
    db.add(AuditLog(action='duty.override', actor_type='human', target=f'{r.name} {d}', detail=f"{body.member_name} 原因:{body.reason or '-'}"))
    db.commit()
    return {'id': o.id}

@router.delete('/overrides/{oid}', dependencies=[Depends(require_perm('monitor_manage'))])
def delete_override(oid: int, db: Session=Depends(get_db)):
    o = db.get(DutyOverride, oid)
    if o:
        db.add(AuditLog(action='duty.override.delete', actor_type='human', target=str(o.duty_date.date()), detail=o.member_name))
        db.delete(o)
        db.commit()
    return {'ok': True}

@router.get('/rosters/{rid}/overrides')
def list_overrides(rid: int, db: Session=Depends(get_db)):
    rows = db.query(DutyOverride).filter(DutyOverride.roster_id == rid).order_by(DutyOverride.duty_date.desc()).limit(60).all()
    return [{'id': o.id, 'duty_date': o.duty_date.strftime('%Y-%m-%d'), 'member_name': o.member_name, 'member_phone': o.member_phone, 'reason': o.reason or ''} for o in rows]

class ReminderIn(BaseModel):
    enabled: bool = False
    hour: int = 9
    minute: int = 0
    channels: str = ''

@router.get('/reminder')
def get_reminder():
    from ..duty_engine import load_reminder_cfg
    return load_reminder_cfg()

@router.put('/reminder', dependencies=[Depends(require_perm('monitor_manage'))])
def put_reminder(body: ReminderIn, user=Depends(get_current_user), db: Session=Depends(get_db)):
    from ..duty_engine import save_reminder_cfg, reschedule
    from ..monitor_engine import get_scheduler
    cfg = save_reminder_cfg({'enabled': body.enabled, 'hour': body.hour, 'minute': body.minute, 'channels': body.channels})
    reschedule(get_scheduler)
    db.add(AuditLog(action='duty.reminder.config', actor_type='human', target=f"{cfg['hour']:02d}:{cfg['minute']:02d}", detail=f"enabled={cfg['enabled']} channels={cfg['channels']}"))
    db.commit()
    return cfg

@router.post('/reminder/test', dependencies=[Depends(require_perm('monitor_manage'))])
def test_reminder():
    """立即发送一次提醒（验证渠道与模板）"""
    from ..duty_engine import send_reminder
    return send_reminder()
