"""Phase4 路由：定时任务管理"""
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from ..db import get_db
from ..deps import get_current_user, require_perm
from ..models import Host, ExecJob, AuditLog
from ..phase4_models import CronTask, TaskRun
from ..risk import classify
router = APIRouter(prefix='/api/phase4', tags=['phase4'], dependencies=[Depends(get_current_user)])

class CronTaskIn(BaseModel):
    name: str
    script: str
    host_ids: str
    cron_expr: str
    enabled: bool = True

def _valid_targets(db, body, org):
    tokens = body.host_ids.split(',')
    if not body.script.strip() or not body.name.strip() or (not body.host_ids) or (len(body.host_ids) > 255) or (len(body.cron_expr) > 64) or any((not x.strip().isdigit() or len(x.strip()) > 10 for x in tokens)):
        raise HTTPException(400, '名称、脚本、目标主机或计划格式不正确')
    ids = list(dict.fromkeys(map(int, tokens)))
    if db.query(Host.id).filter(Host.org_id == org, Host.id.in_(ids)).count() != len(ids):
        raise HTTPException(404, '请在任务所属组织内选择主机')
    return ','.join(map(str, ids))

def _validate_cron(expr: str):
    parts = expr.strip().split()
    if len(parts) != 5:
        raise HTTPException(400, "cron 表达式必须是 5 段（分 时 日 月 周），如 '*/5 * * * *'")
    try:
        from apscheduler.triggers.cron import CronTrigger
        CronTrigger(minute=parts[0], hour=parts[1], day=parts[2], month=parts[3], day_of_week=parts[4])
    except Exception as e:
        raise HTTPException(400, f'cron 表达式不合法: {e}')

def _task_brief(t: CronTask, db: Session):
    from ..cron_engine import run_state
    latest = db.query(TaskRun.job_id, ExecJob.status).outerjoin(ExecJob, (TaskRun.job_id == ExecJob.id) & (ExecJob.org_id == t.org_id)).filter(TaskRun.task_id == t.id).order_by(TaskRun.id.desc()).first()
    status = run_state(latest[1]) if latest and latest[1] else t.last_status
    if latest and latest[0] and (not latest[1]):
        status = 'unknown'
    hosts = db.query(Host).filter(Host.id.in_([int(x) for x in t.host_ids.split(',') if x.strip().isdigit()])).all()
    return {'id': t.id, 'name': t.name, 'script': t.script, 'host_ids': t.host_ids, 'host_names': [h.name for h in hosts], 'cron_expr': t.cron_expr, 'risk_level': t.risk_level, 'enabled': t.enabled, 'last_run_at': t.last_run_at.isoformat() if t.last_run_at else None, 'last_status': status, 'last_job_id': latest[0] if latest and latest[1] else None, 'created_by': t.created_by, 'created_at': t.created_at.isoformat() if t.created_at else None}

def _task_scoped(db: Session, user, tid: int) -> CronTask:
    from .orgs import is_platform_admin, user_org_id
    t = db.get(CronTask, tid)
    if not t:
        raise HTTPException(404, '任务不存在')
    if not is_platform_admin(user) and (t.org_id or 1) != user_org_id(user):
        raise HTTPException(404, '任务不存在')
    return t

@router.get('/cron-tasks')
def list_cron_tasks(user=Depends(get_current_user), db: Session=Depends(get_db)):
    from .orgs import is_platform_admin, user_org_id
    q = db.query(CronTask)
    if not is_platform_admin(user):
        q = q.filter(CronTask.org_id == user_org_id(user))
    return [_task_brief(t, db) for t in q.order_by(CronTask.id.desc()).all()]

@router.post('/cron-tasks', dependencies=[Depends(require_perm('cron_manage'))])
def create_cron_task(body: CronTaskIn, user=Depends(get_current_user), db: Session=Depends(get_db)):
    if not body.script.strip():
        raise HTTPException(400, '脚本为空')
    _validate_cron(body.cron_expr)
    targets = _valid_targets(db, body, user.org_id or 1)
    risk = classify(body.script)
    if risk['blocked']:
        db.add(AuditLog(action='cron.blocked', user_id=user.username, org_id=user.org_id or 1, actor_type='human', target=body.name, detail=risk['reason'][:300]))
        db.commit()
        raise HTTPException(403, f"脚本命中黑名单：{risk['reason']}")
    t = CronTask(name=body.name[:128], script=body.script.strip(), host_ids=targets, created_by=user.username, cron_expr=body.cron_expr.strip(), risk_level=risk['risk'], enabled=body.enabled, org_id=getattr(user, 'org_id', None) or 1)
    db.add(t)
    db.add(AuditLog(action='cron.create', user_id=user.username, org_id=user.org_id or 1, actor_type='human', target=f'crontask:{body.name}', detail=f"cron={body.cron_expr} risk={risk['risk']} hosts={t.host_ids}"))
    db.commit()
    db.refresh(t)
    return _task_brief(t, db)

@router.put('/cron-tasks/{tid}', dependencies=[Depends(require_perm('cron_manage'))])
def update_cron_task(tid: int, body: CronTaskIn, user=Depends(get_current_user), db: Session=Depends(get_db)):
    t = _task_scoped(db, user, tid)
    _validate_cron(body.cron_expr)
    targets = _valid_targets(db, body, t.org_id or 1)
    risk = classify(body.script)
    if risk['blocked']:
        raise HTTPException(403, f"脚本命中黑名单：{risk['reason']}")
    t.name, t.script = (body.name[:128], body.script.strip())
    t.host_ids, t.cron_expr = (targets, body.cron_expr.strip())
    t.risk_level = risk['risk']
    if 'enabled' in body.model_fields_set:
        t.enabled = body.enabled
    db.add(AuditLog(action='cron.update', user_id=user.username, org_id=t.org_id or 1, actor_type='human', target=f'crontask#{tid}', detail=f"cron={body.cron_expr} risk={risk['risk']} enabled={t.enabled}"))
    db.commit()
    return _task_brief(t, db)

@router.put('/cron-tasks/{tid}/toggle', dependencies=[Depends(require_perm('cron_manage'))])
def toggle_cron_task(tid: int, user=Depends(get_current_user), db: Session=Depends(get_db)):
    t = _task_scoped(db, user, tid)
    t.enabled = not t.enabled
    db.add(AuditLog(action='cron.toggle', user_id=user.username, org_id=t.org_id or 1, actor_type='human', target=f'crontask#{tid}', detail=f'enabled={t.enabled}'))
    db.commit()
    return _task_brief(t, db)

@router.delete('/cron-tasks/{tid}', dependencies=[Depends(require_perm('cron_manage'))])
def delete_cron_task(tid: int, user=Depends(get_current_user), db: Session=Depends(get_db)):
    t = _task_scoped(db, user, tid)
    db.add(AuditLog(action='cron.delete', user_id=user.username, org_id=t.org_id or 1, actor_type='human', target=f'crontask#{tid}:{t.name}', detail=''))
    db.delete(t)
    db.commit()
    return {'ok': True}

@router.post('/cron-tasks/{tid}/run-now', dependencies=[Depends(require_perm('cron_manage'))])
def run_cron_task_now(tid: int, user=Depends(get_current_user), db: Session=Depends(get_db)):
    """立即触发一次（走同款风险分级/审批流）"""
    t = _task_scoped(db, user, tid)
    from ..cron_engine import run_cron_task
    result = run_cron_task(tid, force=True, actor=user.username)
    if not result:
        raise HTTPException(404, '计划已不存在')
    if result.get('busy'):
        raise HTTPException(409, f"任务 #{result['job_id']} 尚未结束，请先查看历史")
    return {'task_status': result['status'], 'run': result}

@router.get('/cron-tasks/{tid}/runs')
def list_task_runs(tid: int, limit: int=20, user=Depends(get_current_user), db: Session=Depends(get_db)):
    from ..cron_engine import run_state
    t = _task_scoped(db, user, tid)
    rows = db.query(TaskRun, ExecJob.status).outerjoin(ExecJob, (TaskRun.job_id == ExecJob.id) & (ExecJob.org_id == t.org_id)).filter(TaskRun.task_id == tid).order_by(TaskRun.id.desc()).limit(max(1, min(limit, 100))).all()
    return [dict(id=r.id, ts=r.ts.isoformat() if r.ts else None, status=run_state(st) if st else 'unknown' if r.job_id else r.status, job_id=r.job_id if st else None, summary=r.summary) for r, st in rows]
