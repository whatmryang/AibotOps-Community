"""告警事件（Incident）API：列表 / 详情 / 手动分析 / 删除"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from ..db import get_db
from ..deps import get_current_user, require_perm
from ..models import AuditLog
from ..incident_models import Incident
from ..incident_engine import analyze_incident
router = APIRouter(prefix='/api/incidents', tags=['incidents'], dependencies=[Depends(require_perm('monitor_view'))])

def _view(i: Incident) -> dict:
    return {'id': i.id, 'started_at': i.started_at.isoformat() if i.started_at else None, 'finished_at': i.finished_at.isoformat() if i.finished_at else None, 'alert_ids': i.alert_ids or '', 'alert_count': i.alert_count or 0, 'host_ids': i.host_ids or '', 'host_names': i.host_names or '', 'trigger': i.trigger, 'status': i.status, 'summary': i.summary or '', 'root_cause': i.root_cause or '', 'suggestion': i.suggestion or '', 'notified': i.notified or ''}

@router.get('')
def list_incidents(limit: int=50, db: Session=Depends(get_db)):
    limit = max(1, min(200, limit))
    rows = db.query(Incident).order_by(Incident.id.desc()).limit(limit).all()
    return [_view(i) for i in rows]

@router.get('/{iid}')
def get_incident(iid: int, db: Session=Depends(get_db)):
    i = db.get(Incident, iid)
    if not i:
        raise HTTPException(404, '事件不存在')
    v = _view(i)
    v['raw_analysis'] = i.raw_analysis or ''
    return v

@router.post('/analyze', dependencies=[Depends(require_perm('monitor_manage'))])
def analyze_now(minutes: int=60, user=Depends(get_current_user), db: Session=Depends(get_db)):
    """手动分析：聚合最近 minutes 分钟（默认60）的告警做根因分析。同步执行，最长约2分钟"""
    minutes = max(5, min(1440, minutes))
    inc = analyze_incident(trigger='manual', minutes=minutes)
    if not inc:
        raise HTTPException(400, f'最近 {minutes} 分钟内没有可聚合的告警')
    db.add(AuditLog(action='incident.manual', actor_type='human', target=f'incident#{inc.id}', detail=f'手动根因分析 窗口{minutes}分钟 聚合{inc.alert_count}条'))
    db.commit()
    return _view(inc)

@router.delete('/{iid}', dependencies=[Depends(require_perm('monitor_manage'))])
def delete_incident(iid: int, db: Session=Depends(get_db)):
    i = db.get(Incident, iid)
    if i:
        db.add(AuditLog(action='incident.delete', actor_type='human', target=f'incident#{iid}'))
        db.delete(i)
        db.commit()
    return {'ok': True}
