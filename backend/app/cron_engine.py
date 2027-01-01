"""定时任务引擎：cron 驱动的批量执行，复用 exec 审批流

调度：共享 monitor_engine 的 BackgroundScheduler，每 60 秒与数据库对账一次
（新增/启停/改表达式的任务自动同步 CronTrigger job）。

执行安全：与人工任务同一套流程——
  read 级：直接创建 approved 任务并执行
  change/danger 级：创建 pending 任务，等人工在"任务与审批"页审批后才执行
  黑名单命中：拒绝运行并记录
"""
import logging
from datetime import datetime
from apscheduler.triggers.cron import CronTrigger
from .db import SessionLocal
from .models import ExecJob, AuditLog
from .phase4_models import CronTask, TaskRun
from .risk import classify
log = logging.getLogger('cron_engine')

def run_state(status):
    return {'done': 'ok', 'pending': 'pending_approval', 'approved': 'queued'}.get(status, status)

def sync_run(db, job):
    if job.source != 'cron':
        return
    run = db.query(TaskRun).filter_by(job_id=job.id).order_by(TaskRun.id.desc()).first()
    if not run:
        return
    task = db.query(CronTask).filter_by(id=run.task_id, org_id=job.org_id).with_for_update().first()
    if not task:
        return
    run.status = run_state(job.status)
    newest = db.query(TaskRun.id).filter_by(task_id=task.id).order_by(TaskRun.id.desc()).first()
    if newest and newest[0] == run.id:
        task.last_status = run.status

def run_cron_task(task_id: int, force: bool=False, actor: str=''):
    from .models import Host
    with SessionLocal() as db:
        task = db.query(CronTask).filter_by(id=task_id).with_for_update().first()
        if not task or (not task.enabled and (not force)):
            return
        org = task.org_id or 1
        if force:
            previous = db.query(ExecJob.id).join(TaskRun, TaskRun.job_id == ExecJob.id).filter(TaskRun.task_id == task_id, ExecJob.org_id == org, ExecJob.status.in_(['pending', 'approved', 'running'])).first()
            if previous:
                return {'busy': True, 'job_id': previous[0]}
        risk = classify(task.script)
        now = datetime.utcnow()
        task.last_run_at = now
        tokens = task.host_ids.split(',')
        ids = list(dict.fromkeys((int(x) for x in tokens if x.strip().isdigit() and len(x.strip()) <= 10)))
        invalid = not task.script.strip() or not ids or any((not x.strip().isdigit() or len(x.strip()) > 10 for x in tokens))
        if not invalid:
            invalid = db.query(Host.id).filter(Host.id.in_(ids), Host.org_id == org).count() != len(ids)
        if risk['blocked'] or invalid:
            reason = '脚本为空或目标主机不在该组织，请核对任务' if invalid else risk['reason'][:500]
            task.last_status = 'blocked'
            db.add(TaskRun(task_id=task_id, ts=now, status='blocked', summary=reason))
            db.add(AuditLog(action='cron.blocked', actor_type='system', org_id=org, user_id=actor or 'system', target=f'crontask#{task_id}', detail=reason))
            db.commit()
            return {'status': 'blocked', 'job_id': 0, 'summary': reason}
        auto = risk['risk'] == 'read'
        job = ExecJob(script=task.script, host_ids=','.join(map(str, ids)), risk_level=risk['risk'], source='cron', org_id=org, user_id=actor or task.created_by or 'system', status='approved' if auto else 'pending', approver='system' if auto else '', approved_at=now if auto else None, approval_note=f"[定时任务] {task.name} ({task.cron_expr}) {risk['reason']}"[:255])
        db.add(job)
        db.flush()
        jid = job.id
        status = run_state(job.status)
        task.last_status = status
        summary = f"job#{jid} risk={risk['risk']}"
        db.add(TaskRun(task_id=task_id, ts=now, status=status, job_id=jid, summary=summary))
        db.add(AuditLog(org_id=org, action='cron.fire', actor_type='human' if actor else 'system', user_id=actor or 'system', target=f'crontask#{task_id}', detail=summary))
        db.commit()
    if auto:
        from .routers.exec import _start_job_async
        _start_job_async(jid)
    else:
        from .exec_webhook import notify_pending
        notify_pending(jid)
    return {'status': status, 'job_id': jid, 'summary': summary}

def _sync_jobs(scheduler):
    """与数据库对账：增删改 CronTrigger job"""
    db = SessionLocal()
    try:
        tasks = {t.id: t for t in db.query(CronTask).filter(CronTask.enabled == True).all()}
        specs = {}
        for tid, t in tasks.items():
            try:
                parts = t.cron_expr.strip().split()
                if len(parts) != 5:
                    continue
                trig = CronTrigger(minute=parts[0], hour=parts[1], day=parts[2], month=parts[3], day_of_week=parts[4])
                specs[f'cron_task_{tid}'] = trig
            except Exception:
                log.warning('crontask#%s 表达式不合法: %s', tid, t.cron_expr)
        for j in list(scheduler.get_jobs()):
            if j.id.startswith('cron_task_') and j.id not in specs:
                scheduler.remove_job(j.id)
        for jid, trig in specs.items():
            tid = int(jid.split('_')[-1])
            existing = scheduler.get_job(jid)
            if existing and str(existing.trigger) != str(trig):
                scheduler.remove_job(jid)
                existing = None
            if not existing:
                scheduler.add_job(run_cron_task, trig, args=[tid], id=jid, name=f'cron:{tasks[tid].name}', misfire_grace_time=55, coalesce=True, max_instances=1, replace_existing=True)
    finally:
        db.close()

def start(scheduler):
    """挂到共享调度器上（monitor_engine.start_scheduler 之后调用）"""
    _sync_jobs(scheduler)
    scheduler.add_job(lambda: _sync_jobs(scheduler), 'interval', seconds=60, id='cron_sync', name='cron任务对账', replace_existing=True)
    log.info('cron engine started')
