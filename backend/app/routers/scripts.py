"""运维脚本库 API：脚本沉淀（人工/AI）、风险预分级、审核、一键执行（复用 exec 流水线）"""
from datetime import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from ..db import get_db
from ..deps import get_current_user, require_perm, require_admin
from ..models import AuditLog
from ..risk import classify
from ..script_models import ScriptItem, ScriptRunLog
router = APIRouter(prefix='/api/scripts', tags=['scripts'], dependencies=[Depends(get_current_user)])
CATEGORIES = ('inspect', 'deploy', 'backup', 'restore', 'cleanup', 'security', 'other')
ASSET_TYPES = ('linux', 'windows', 'network', 'database')

class ScriptIn(BaseModel):
    name: str
    category: str = 'other'
    description: str = ''
    content: str
    asset_types: str = 'linux'
    tags: str = ''
    enabled: bool = True

class RunIn(BaseModel):
    host_ids: List[int]

def _brief(s: ScriptItem) -> dict:
    return {'id': s.id, 'name': s.name, 'category': s.category, 'description': s.description or '', 'content': s.content, 'risk_level': s.risk_level, 'risk_reason': s.risk_reason or '', 'asset_types': s.asset_types or 'linux', 'tags': s.tags or '', 'created_by': s.created_by or '', 'reviewed': bool(s.reviewed), 'use_count': s.use_count or 0, 'enabled': bool(s.enabled), 'created_at': s.created_at.isoformat() if s.created_at else None, 'updated_at': s.updated_at.isoformat() if s.updated_at else None}

def _validate(body: ScriptIn):
    if not body.name.strip():
        raise HTTPException(400, '脚本名称必填')
    if not body.content.strip():
        raise HTTPException(400, '脚本内容必填')
    if len(body.content) > 64 * 1024:
        raise HTTPException(400, '脚本内容过长（>64KB）')
    if body.category not in CATEGORIES:
        raise HTTPException(400, f"category 必须是 {'/'.join(CATEGORIES)}")
    for t in (body.asset_types or 'linux').split(','):
        if t.strip() and t.strip() not in ASSET_TYPES:
            raise HTTPException(400, f'资产类型非法: {t}')

def _auto_risk(content: str):
    """自动风险分级（存储仅供展示；执行时以 exec 流水线实时分级为准）"""
    r = classify(content)
    if r.get('blocked'):
        return ('blocked', str(r.get('reason', ''))[:250])
    return (r.get('risk', 'change'), str(r.get('reason', ''))[:250])

def _visible_script_q(db: Session, user):
    """双层可见：平台共享库(org=1) + 本租户私有"""
    from .orgs import is_platform_admin, user_org_id
    q = db.query(ScriptItem)
    if not is_platform_admin(user):
        q = q.filter(ScriptItem.org_id.in_([1, user_org_id(user)]))
    return q

def _script_editable(db: Session, user, sid: int) -> ScriptItem:
    """编辑/删除权限：平台管理员任意；租户只能改自己租户私有脚本（共享库只读）"""
    from .orgs import is_platform_admin, user_org_id
    s = db.get(ScriptItem, sid)
    if not s:
        raise HTTPException(404, '脚本不存在')
    if not is_platform_admin(user) and (s.org_id or 1) != user_org_id(user):
        raise HTTPException(404, '脚本不存在')
    return s

@router.get('')
def list_scripts(category: str='', q: str='', include_disabled: bool=True, user=Depends(get_current_user), db: Session=Depends(get_db)):
    query = _visible_script_q(db, user)
    if category:
        query = query.filter(ScriptItem.category == category)
    if not include_disabled:
        query = query.filter(ScriptItem.enabled == True)
    rows = query.order_by(ScriptItem.id.desc()).limit(200).all()
    if q:
        kw = q.lower()
        rows = [s for s in rows if kw in s.name.lower() or kw in (s.tags or '').lower() or kw in (s.description or '').lower()]
    return [_brief(s) for s in rows]

@router.get('/{sid}')
def get_script(sid: int, user=Depends(get_current_user), db: Session=Depends(get_db)):
    from .orgs import is_platform_admin, user_org_id
    s = db.get(ScriptItem, sid)
    if not s:
        raise HTTPException(404, '脚本不存在')
    if not is_platform_admin(user) and (s.org_id or 1) not in (1, user_org_id(user)):
        raise HTTPException(404, '脚本不存在')
    return _brief(s)

@router.post('', dependencies=[Depends(require_perm('exec_submit'))])
def create_script(body: ScriptIn, user=Depends(get_current_user), db: Session=Depends(get_db)):
    _validate(body)
    level, reason = _auto_risk(body.content)
    if level == 'blocked':
        raise HTTPException(400, f'脚本命中黑名单，禁止入库：{reason}')
    s = ScriptItem(name=body.name.strip(), category=body.category, description=body.description.strip()[:500], content=body.content, risk_level=level, risk_reason=reason, asset_types=body.asset_types or 'linux', tags=body.tags.strip()[:250], created_by=f"human:{getattr(user, 'username', '') or ''}", reviewed=True, enabled=body.enabled, org_id=getattr(user, 'org_id', None) or 1)
    db.add(s)
    db.add(AuditLog(action='script.create', actor_type='human', target=s.name, detail=f'category={s.category} risk={level}'))
    db.commit()
    db.refresh(s)
    return {'id': s.id, 'name': s.name, 'risk_level': level}

@router.put('/{sid}', dependencies=[Depends(require_perm('exec_submit'))])
def update_script(sid: int, body: ScriptIn, user=Depends(get_current_user), db: Session=Depends(get_db)):
    s = _script_editable(db, user, sid)
    _validate(body)
    level, reason = _auto_risk(body.content)
    if level == 'blocked':
        raise HTTPException(400, f'脚本命中黑名单，禁止保存：{reason}')
    content_changed = s.content != body.content
    s.name = body.name.strip()
    s.category = body.category
    s.description = body.description.strip()[:500]
    s.content = body.content
    s.risk_level = level
    s.risk_reason = reason
    s.asset_types = body.asset_types or 'linux'
    s.tags = body.tags.strip()[:250]
    s.enabled = body.enabled
    if content_changed:
        s.reviewed = True
        s.created_by = f"human:{getattr(user, 'username', '') or ''}"
    db.add(AuditLog(action='script.update', actor_type='human', target=s.name, detail=f'risk={level} content_changed={content_changed}'))
    db.commit()
    return {'ok': True, 'risk_level': level}

@router.post('/{sid}/review', dependencies=[Depends(require_admin)])
def review_script(sid: int, user=Depends(get_current_user), db: Session=Depends(get_db)):
    """人工审核 AI 脚本转正（admin）"""
    s = _script_editable(db, user, sid)
    if s.reviewed:
        return {'ok': True, 'already': True}
    s.reviewed = True
    db.add(AuditLog(action='script.review', actor_type='human', target=s.name, detail=f"by={getattr(user, 'username', '')}"))
    db.commit()
    return {'ok': True}

@router.delete('/{sid}', dependencies=[Depends(require_perm('exec_submit'))])
def delete_script(sid: int, user=Depends(get_current_user), db: Session=Depends(get_db)):
    s = _script_editable(db, user, sid)
    db.query(ScriptRunLog).filter(ScriptRunLog.script_id == sid).delete()
    db.add(AuditLog(action='script.delete', actor_type='human', target=s.name))
    db.delete(s)
    db.commit()
    return {'ok': True}

@router.post('/{sid}/run', dependencies=[Depends(require_perm('exec_submit'))])
def run_script(sid: int, body: RunIn, user=Depends(get_current_user), db: Session=Depends(get_db)):
    """一键执行：复用 exec.create_job 同一流水线（实时 classify + 审批闸门，不可绕过）"""
    from .exec import create_job, JobIn
    from .orgs import is_platform_admin, user_org_id
    s = db.get(ScriptItem, sid)
    if not s:
        raise HTTPException(404, '脚本不存在')
    if not is_platform_admin(user) and (s.org_id or 1) not in (1, user_org_id(user)):
        raise HTTPException(404, '脚本不存在')
    if not s.enabled:
        raise HTTPException(400, '脚本已停用')
    if not s.reviewed:
        raise HTTPException(400, 'AI 生成脚本需管理员审核后才能执行')
    if not body.host_ids:
        raise HTTPException(400, '至少选择一台主机')
    job = create_job(JobIn(script=s.content, host_ids=body.host_ids), me=user, db=db)
    s.use_count = (s.use_count or 0) + 1
    db.add(ScriptRunLog(script_id=s.id, job_id=job.get('id'), host_count=len(body.host_ids), actor=f"human:{getattr(user, 'username', '') or ''}"))
    db.add(AuditLog(action='script.run', actor_type='human', target=s.name, detail=f"job#{job.get('id')} hosts={len(body.host_ids)} risk={job.get('risk_level')}"))
    db.commit()
    return job

@router.get('/{sid}/runs')
def script_runs(sid: int, limit: int=20, user=Depends(get_current_user), db: Session=Depends(get_db)):
    from .orgs import is_platform_admin, user_org_id
    s = db.get(ScriptItem, sid)
    if not s:
        raise HTTPException(404, '脚本不存在')
    if not is_platform_admin(user) and (s.org_id or 1) not in (1, user_org_id(user)):
        raise HTTPException(404, '脚本不存在')
    rows = db.query(ScriptRunLog).filter(ScriptRunLog.script_id == sid).order_by(ScriptRunLog.id.desc()).limit(min(limit, 100)).all()
    return [{'id': r.id, 'job_id': r.job_id, 'host_count': r.host_count, 'actor': r.actor, 'created_at': r.created_at.isoformat() if r.created_at else None} for r in rows]
SEED_SCRIPTS = [{'name': '磁盘与inode巡检', 'category': 'inspect', 'asset_types': 'linux', 'description': '查看各分区使用率与 inode 占用，只读', 'content': "df -h\necho '--- inode ---'\ndf -i", 'tags': '磁盘,巡检'}, {'name': '内存TOP进程', 'category': 'inspect', 'asset_types': 'linux', 'description': '按内存排序前15进程，只读', 'content': 'free -m\nps aux --sort=-%mem | head -16', 'tags': '内存,进程'}, {'name': '负载与TOP CPU', 'category': 'inspect', 'asset_types': 'linux', 'description': '系统负载与 CPU 占用前10，只读', 'content': 'uptime\ntop -bn1 | head -20', 'tags': 'CPU,负载'}, {'name': '系统日志近期错误', 'category': 'inspect', 'asset_types': 'linux', 'description': '近1小时 error/critical 级系统日志（journald 或 /var/log/messages）', 'content': "if command -v journalctl >/dev/null 2>&1; then journalctl -p err -S '-1h' --no-pager | tail -50; else tail -200 /var/log/messages 2>/dev/null | egrep -i 'error|critical|fail' | tail -50; fi", 'tags': '日志,排错'}, {'name': '网络连接概况', 'category': 'inspect', 'asset_types': 'linux', 'description': '监听端口与连接状态统计，只读', 'content': "ss -tlnp | head -30\necho '--- 状态统计 ---'\nss -tan | awk 'NR>1{s[$1]++} END{for(k in s) print k, s[k]}'", 'tags': '网络,端口'}, {'name': '清理yum/apt缓存', 'category': 'cleanup', 'asset_types': 'linux', 'description': '释放包管理器缓存占用的磁盘空间（变更操作，需审批）', 'content': 'if command -v yum >/dev/null 2>&1; then yum clean all; elif command -v apt-get >/dev/null 2>&1; then apt-get clean; fi\ndf -h /', 'tags': '清理,磁盘'}]

@router.post('/seed', dependencies=[Depends(require_admin)])
def seed_scripts(db: Session=Depends(get_db)):
    added = 0
    for tpl in SEED_SCRIPTS:
        exists = db.query(ScriptItem).filter(ScriptItem.name == tpl['name']).first()
        if exists:
            continue
        level, reason = _auto_risk(tpl['content'])
        s = ScriptItem(name=tpl['name'], category=tpl['category'], description=tpl['description'], content=tpl['content'], risk_level=level, risk_reason=reason, asset_types=tpl['asset_types'], tags=tpl['tags'], created_by='system:seed', reviewed=True, org_id=1)
        db.add(s)
        added += 1
    db.add(AuditLog(action='script.seed', actor_type='human', target=f'+{added}'))
    db.commit()
    return {'added': added, 'total': db.query(ScriptItem).count()}
