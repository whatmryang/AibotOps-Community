"""数据保留策略 API（管理员）：
GET  /api/retention        配置 + 各表当前行数
PUT  /api/retention        保存配置（自动重排调度）
POST /api/retention/preview  dry_run 预览将删除多少行
POST /api/retention/run     立即执行清理（审计）
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from ..db import get_db
from ..deps import get_current_user, require_perm
from ..models import AuditLog
from .. import retention
from ..monitor_engine import get_scheduler
router = APIRouter(prefix='/api/retention', tags=['retention'], dependencies=[Depends(require_perm('settings_manage'))])

class TableCfg(BaseModel):
    enabled: bool | None = None
    days: int | None = None

class RetentionIn(BaseModel):
    enabled: bool | None = None
    hour: int | None = None
    minute: int | None = None
    vacuum_after: bool | None = None
    tables: dict[str, TableCfg] | None = None

@router.get('')
def get_retention():
    cfg = retention.get_config()
    try:
        sch = get_scheduler()
        job = sch.get_job('retention_cleanup') if sch else None
        cfg['job_scheduled'] = bool(job and job.next_run_time)
        cfg['next_run'] = str(job.next_run_time)[:19] if cfg['job_scheduled'] else None
    except Exception:
        cfg['job_scheduled'] = False
        cfg['next_run'] = None
    return cfg

@router.put('')
def put_retention(body: RetentionIn, user=Depends(get_current_user), db: Session=Depends(get_db)):
    payload = body.dict(exclude_none=True)
    if 'tables' in payload:
        payload['tables'] = {k: {kk: vv for kk, vv in t.items() if vv is not None} for k, t in payload['tables'].items()}
    try:
        cfg = retention.save_config(payload)
    except ValueError as e:
        raise HTTPException(400, str(e))
    db.add(AuditLog(action='retention.config', actor_type='human', target='retention', detail=str(payload)[:300]))
    db.commit()
    try:
        retention.reschedule(get_scheduler())
    except Exception:
        pass
    return cfg

@router.post('/preview')
def preview():
    return retention.run_retention(dry_run=True)

@router.post('/run')
def run_now(user=Depends(get_current_user), db: Session=Depends(get_db)):
    r = retention.run_retention(dry_run=False)
    if r['total_deleted']:
        db.add(AuditLog(action='retention.run', actor_type='human', target='data', detail=f"手动清理 {r['total_deleted']} 行过期数据，涉及 {len(r['items'])} 张表"))
        db.commit()
    return r
