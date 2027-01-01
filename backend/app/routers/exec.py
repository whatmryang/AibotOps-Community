"""批量执行路由：任务创建(自动风险分级) → 审批 → 后台并发执行 → 结果查询"""
import threading
from datetime import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from ..db import get_db, SessionLocal
from ..deps import get_current_user, require_perm, require_feature
from ..models import Host, ExecJob, ExecResult, AuditLog
from ..risk import classify
from ..executor import run_batch
router = APIRouter(prefix='/api/exec', tags=['exec'], dependencies=[Depends(get_current_user)])
import json, hashlib
from sqlalchemy import Column, Integer, Text, Boolean, ForeignKey
from ..db import Base

class JobIn(BaseModel):
    script: str
    host_ids: List[int]
    ai_session_id: Optional[int] = None

class ApproveIn(BaseModel):
    decision: str
    note: str = ''
    confirm_text: str = ''
    source: str = 'web'
    external_ref: str = ''
APPROVAL_SOURCES = ('web', 'cli', 'wechat', 'api')

def _job_brief(j: ExecJob) -> dict:
    return {'id': j.id, 'user_id': j.user_id, 'approved_at': j.approved_at.isoformat() if j.approved_at else None, 'script': j.script, 'host_ids': j.host_ids.lstrip(','), 'risk_level': j.risk_level, 'status': j.status, 'ai_session_id': j.ai_session_id, 'source': j.source or 'manual', 'approval_note': j.approval_note, 'approver': j.approver, 'approval_source': j.approval_source or 'web', 'external_ref': j.external_ref or '', 'created_at': j.created_at.isoformat() if j.created_at else None, 'finished_at': j.finished_at.isoformat() if j.finished_at else None}

@router.post('/classify')
def classify_script(body: JobIn):
    """预检接口：AI/前端在创建任务前先测风险"""
    return classify(body.script)

def create_job(body: JobIn, me=Depends(get_current_user), db: Session=Depends(get_db)):
    from ..rbac import has_perm
    if not has_perm(me, 'exec_submit'):
        raise HTTPException(403, '当前角色无提交执行任务权限（exec_submit）')
    script = body.script.strip()
    if not script:
        raise HTTPException(400, '脚本为空')
    if not body.host_ids or len(','.join(map(str, set(body.host_ids)))) > 512:
        raise HTTPException(400, '请选择目标主机，主机过多时请分批提交')
    hosts = db.query(Host).filter(Host.id.in_(body.host_ids)).all()
    if len(hosts) != len(set(body.host_ids)):
        raise HTTPException(404, '包含不存在的主机')
    from .orgs import is_platform_admin, user_org_id
    if not is_platform_admin(me):
        my_org = user_org_id(me)
        if any(((h.org_id or 1) != my_org for h in hosts)):
            raise HTTPException(404, '包含不存在的主机')
    bad = []
    is_relay_host = lambda h: False
    for h in hosts:
        at = h.asset_type or 'linux'
        if at == 'linux':
            continue
        if at == 'windows' and (h.win_mode or 'rdp') == 'winrm':
            continue
        if at == 'network' and (h.net_mode or 'snmp') == 'ssh':
            continue
        bad.append(f'{h.name}({at})')
    if bad:
        raise HTTPException(400, f"以下资产不支持命令执行: {', '.join(bad)}（Windows需WinRM模式、网络设备需SSH模式、数据库请用一键巡检）")
    net_hosts = [h for h in hosts if (h.asset_type or '') == 'network']
    if net_hosts:
        for line in script.splitlines():
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            first = line.split()[0].lower()
            if first not in ('display', 'show', 'dir', 'get', 'ping', 'tracert', 'traceroute'):
                raise HTTPException(400, f'网络设备仅允许只读命令（display/show/dir/get/ping/tracert），拒绝: {line[:60]}')
    risk = classify(script)
    if risk['blocked']:
        db.add(AuditLog(action='job.blocked', org_id=me.org_id or 1, user_id=me.username, actor_type='ai' if body.ai_session_id else 'human', target=script[:100], detail=risk['reason']))
        db.commit()
        raise HTTPException(403, risk['reason'])
    j = ExecJob(script=script, host_ids=','.join((str(h.id) for h in hosts)), org_id=getattr(me, 'org_id', None) or 1, user_id=getattr(me, 'username', '') or 'admin', risk_level=risk['risk'], ai_session_id=body.ai_session_id, source='ai' if body.ai_session_id else 'manual', status='approved' if risk['risk'] == 'read' else 'pending', approval_note=risk['reason'], approver='system' if risk['risk'] == 'read' else '', approved_at=datetime.utcnow() if risk['risk'] == 'read' else None)
    plan = None
    db.add(j)
    db.flush()
    db.add(AuditLog(org_id=j.org_id, user_id=j.user_id, action='job.create', actor_type='ai' if body.ai_session_id else 'human', target=f'job#{j.id} hosts={j.host_ids}'[:255], detail=f"risk={risk['risk']} reason={risk['reason']} script={script[:300]}"))
    db.commit()
    db.refresh(j)
    if j.status == 'pending':
        from ..exec_webhook import notify_pending
        notify_pending(j.id)
    resp = _job_brief(j)
    resp['risk'] = risk
    return resp

def _get_job_scoped(db: Session, me, job_id: int) -> ExecJob:
    """取任务并校验租户归属（跨租户404）"""
    from .orgs import is_platform_admin, user_org_id
    j = db.get(ExecJob, job_id)
    if not j:
        raise HTTPException(404, '任务不存在')
    if not is_platform_admin(me) and (j.org_id or 1) != user_org_id(me):
        raise HTTPException(404, '任务不存在')
    from ..enterprise import feature_enabled
    if not feature_enabled('team_jobs'):
        from ..script_models import ScriptRunLog
        from ..phase4_models import TaskRun
        script = feature_enabled('scripts') and db.query(ScriptRunLog.id).filter_by(job_id=j.id).first()
        cron = feature_enabled('cron') and db.query(TaskRun.id).filter_by(job_id=j.id).first()
        if not script and (not cron):
            raise HTTPException(403, '当前版本仅可在脚本库或定时任务内处理相关作业')
    return j

def _job_audit(j, action, actor, detail):
    return AuditLog(action=action, actor_type='human' if actor else 'system', user_id=actor or 'system', org_id=j.org_id or 1, target=f'job#{j.id}', detail=detail[:500])

@router.post('/jobs/{job_id}/approve', dependencies=[Depends(require_perm('exec_approve'))])
def approve_job(job_id: int, body: ApproveIn, me=Depends(get_current_user), db: Session=Depends(get_db)):
    from ..cron_engine import sync_run
    j = _get_job_scoped(db, me, job_id)
    if body.decision not in ('approve', 'reject'):
        raise HTTPException(400, '请选择批准或拒绝')
    src = (body.source or 'web').strip().lower()
    ref = body.external_ref.strip()
    note = body.note.strip()
    if src not in APPROVAL_SOURCES or len(ref) > 128 or len(note) > 255:
        raise HTTPException(400, '请检查审批来源、引用长度和审批意见（最多255字）')
    accept = body.decision == 'approve'
    if accept and j.risk_level == 'danger' and (body.confirm_text != 'CONFIRM'):
        raise HTTPException(400, '危险级任务需输入 CONFIRM 二次确认')
    change = dict(status='approved' if accept else 'rejected', approver=me.username, approval_source=src, external_ref=ref, approved_at=datetime.utcnow() if accept else None)
    if note or not accept:
        change['approval_note'] = note or '人工拒绝'
    if not accept:
        change['finished_at'] = datetime.utcnow()
    n = db.query(ExecJob).filter_by(id=job_id, status='pending', org_id=j.org_id).update(change, synchronize_session=False)
    if not n:
        db.rollback()
        raise HTTPException(409, '任务已被处理，请查看最新状态')
    db.refresh(j)
    db.add(_job_audit(j, 'job.' + body.decision, me.username, f'risk={j.risk_level} source={src} external_ref={ref} note={note}'))
    sync_run(db, j)
    db.commit()
    if accept:
        _start_job_async(job_id)
    db.refresh(j)
    return _job_brief(j)

@router.post('/jobs/{job_id}/run')
def run_job(job_id: int, me=Depends(get_current_user), db: Session=Depends(get_db)):
    from ..rbac import has_perm
    j = _get_job_scoped(db, me, job_id)
    if not has_perm(me, 'exec_submit') and (not has_perm(me, 'exec_approve')):
        raise HTTPException(403, '没有启动作业权限')
    if j.status != 'approved' or not _start_job_async(job_id):
        raise HTTPException(409, '任务已启动或尚未批准，请刷新状态')
    return {'ok': True, 'job_id': job_id, 'status': 'running'}

def _fail_job(job_id, message):
    from ..cron_engine import sync_run
    with SessionLocal() as db:
        j = db.query(ExecJob).filter_by(id=job_id, status='running').with_for_update().first()
        if not j:
            return
        j.status = 'failed'
        j.finished_at = datetime.utcnow()
        db.add(_job_audit(j, 'job.error', None, message))
        sync_run(db, j)
        db.commit()

def _start_job_async(job_id: int):
    from ..cron_engine import sync_run
    with SessionLocal() as db:
        if not db.query(ExecJob).filter_by(id=job_id, status='approved').update({'status': 'running'}, synchronize_session=False):
            return False
        j = db.get(ExecJob, job_id)
        sync_run(db, j)
        db.add(_job_audit(j, 'job.start', None, '已领取执行任务'))
        db.commit()
    _spawn(job_id)
    return True

def _spawn(job_id):
    try:
        threading.Thread(target=_worker, args=(job_id,), daemon=True).start()
    except Exception:
        _fail_job(job_id, '无法启动执行线程，未派发作业')
        raise
    return True

def _targets(j):
    return list(dict.fromkeys((int(i) for i in j.host_ids.split(',') if i.strip().isdigit())))

def _worker(job_id):
    while _wave(job_id):
        pass

def _wave(job_id):
    from concurrent.futures import as_completed
    from ..cron_engine import sync_run
    from ..notify_log import safe_error
    try:
        with SessionLocal() as db:
            j = db.get(ExecJob, job_id)
            if not j or j.status != 'running':
                return
            ids = _targets(j)
            staged = False
            hosts = db.query(Host).filter(Host.id.in_(ids)).all()
            script = j.script
            if any(((h.org_id or 1) != (j.org_id or 1) for h in hosts)):
                from ..auth_models import User
                from .orgs import is_platform_admin
                creator = db.query(User).filter_by(username=j.user_id, is_active=True).first()
                if j.source == 'cron' or not creator or (not is_platform_admin(creator)):
                    hosts = []
            if not staged and any((not part.strip().isdigit() for part in j.host_ids.split(','))):
                hosts = []
            db.expunge_all()
        if not ids or len(ids) != len(hosts) or (not script.strip()):
            _fail_job(job_id, '未派发。脚本为空或目标主机已缺失，请核对任务范围')
            return
        accepted = []
        pending = dict(zip(run_batch(hosts, script), [h.id for h in hosts], strict=True))
        ok = True
        for future in as_completed(pending):
            hid = pending[future]
            try:
                result = future.result()
                if result['host_id'] != hid:
                    raise ValueError('host mismatch')
                rc = result.get('rc')
                err = safe_error(result.get('error'))
                if err and rc in (0, None):
                    rc = -1
                stderr = result.get('stderr') or ''
                if err:
                    stderr = (stderr + '\n' + err).strip()
                if rc is None:
                    stderr = (stderr + '\n未返回退出码，请核对执行结果').strip()
                rec = ExecResult(job_id=job_id, host_id=hid, rc=rc, stdout=result.get('stdout') or '', stderr=stderr, started_at=result.get('started'), finished_at=result.get('finished') or datetime.utcnow())
            except Exception as exc:
                rec = ExecResult(job_id=job_id, host_id=hid, rc=-1, stderr='执行器异常 (' + type(exc).__name__ + ')', finished_at=datetime.utcnow())
            if rec.rc == 0:
                accepted.append(hid)
            ok = ok and rec.rc == 0
            with SessionLocal() as db:
                db.add(rec)
                db.commit()
        with SessionLocal() as db:
            j = db.get(ExecJob, job_id)
            j.status = 'done' if ok else 'failed'
            j.finished_at = datetime.utcnow()
            db.add(_job_audit(j, 'job.finish', None, 'status=' + j.status))
            sync_run(db, j)
            db.commit()
    except Exception as exc:
        _fail_job(job_id, '执行流程异常 (' + type(exc).__name__ + ')，部分主机可能已执行，请先核对')
        return

def _progress(db, rows):
    from sqlalchemy import func, case
    if not rows:
        return []
    totals = {i: (n, ok) for i, n, ok in db.query(ExecResult.job_id, func.count(), func.sum(case((ExecResult.rc == 0, 1), else_=0))).filter(ExecResult.job_id.in_([j.id for j in rows])).group_by(ExecResult.job_id)}
    items = []
    for j in rows:
        n, ok = totals.get(j.id, (0, 0))
        items.append(dict(_job_brief(j), total_hosts=len(_targets(j)), completed=n, succeeded=ok, failed=n - ok))
    return items

@router.get('/jobs/{job_id}')
def job_detail(job_id: int, me=Depends(get_current_user), db: Session=Depends(get_db)):
    j = _get_job_scoped(db, me, job_id)
    results = db.query(ExecResult).filter(ExecResult.job_id == job_id).order_by(ExecResult.id).all()
    host_ids = _targets(j)
    hosts = {h.id: h for h in db.query(Host).filter(Host.id.in_(host_ids)).all()}
    brief = _progress(db, [j])[0]
    brief['targets'] = [{'id': i, 'name': hosts[i].name if i in hosts else f'#{i}'} for i in _targets(j)]
    err = db.query(AuditLog.detail).filter_by(action='job.error', org_id=j.org_id, target=f'job#{j.id}').order_by(AuditLog.id.desc()).first() if j.status == 'failed' else None
    brief['failure'] = err[0] if err and err[0].startswith(('未派发。', '执行流程异常 (', '无法启动执行线程')) else ''
    return {'job': brief, 'results': [{'host_id': r.host_id, 'host_name': hosts.get(r.host_id).name if hosts.get(r.host_id) else f'#{r.host_id}', 'host_ip': hosts.get(r.host_id).ip if hosts.get(r.host_id) else '', 'rc': r.rc, 'stdout': r.stdout, 'stderr': r.stderr, 'started_at': r.started_at.isoformat() if r.started_at else None, 'finished_at': r.finished_at.isoformat() if r.finished_at else None} for r in results]}
