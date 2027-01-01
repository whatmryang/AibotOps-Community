"""配置备份路由：策略 CRUD、立即备份、快照列表、diff 查看、文件还原下载"""
import json, hashlib
from pathlib import Path
import zipfile
import tempfile
from contextlib import nullcontext
from urllib.parse import quote
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask
from pydantic import BaseModel
from sqlalchemy.orm import Session
from ..db import get_db
from ..deps import get_current_user, require_perm
from ..models import Host, AuditLog
from ..backup_models import BackupPolicy, ConfigSnapshot
from ..backup_engine import run_policy, _snapshot_dir, _remove_files, _safe_path, _targets, reserve, release, running, coverage, CHUNK_BYTES, space_available
from .orgs import is_platform_admin, user_org_id
router = APIRouter(prefix='/api/backup', tags=['backup'], dependencies=[Depends(get_current_user)])
PRESET_PATHS = {'ssh': '/etc/ssh/sshd_config,/etc/ssh/ssh_config', 'firewall': '/etc/firewalld,/etc/ufw,/etc/sysconfig/iptables', 'cron': '/etc/crontab,/etc/cron.d,/var/spool/cron', 'nginx': '/etc/nginx', 'system': '/etc/passwd,/etc/group,/etc/sudoers,/etc/hosts', 'services': '/etc/systemd/system'}

class PolicyIn(BaseModel):
    name: str
    host_ids: str = ''
    paths: str
    interval_hours: int = 24
    keep: int = 7
    diff_notify: bool = True
    channels: str = ''
    ai_review: bool = False
    enabled: bool = True

def _validate(b, db, oid):
    b.name = b.name.strip()
    if not 1 <= len(b.name) <= 128 or len(b.host_ids) > 512 or len(b.channels) > 255:
        raise HTTPException(400, '请检查名称、主机和通知渠道长度')
    paths = list(dict.fromkeys((i.strip().rstrip('/') for i in b.paths.split(','))))
    if not all((_safe_path(i) for i in paths)) or any((a.startswith(t + '/') for a in paths for t in paths)):
        raise HTTPException(400, '请使用非根目录绝对路径，避免父子路径重复')
    b.paths = ','.join(paths)
    if b.host_ids.strip():
        parts = [x.strip() for x in b.host_ids.split(',')]
        if not all((x.isdecimal() and len(x) <= 10 and (0 < int(x) <= 2147483647) for x in parts)):
            raise HTTPException(400, '主机编号格式不正确')
        ids = sorted(set(map(int, parts)))
        b.host_ids = ','.join(map(str, ids))
        if len(_targets(db, BackupPolicy(org_id=oid, host_ids=b.host_ids))) != len(ids):
            raise HTTPException(400, '只能选择本租户的 Linux 主机，请重新选择')
    else:
        b.host_ids = ''
    if not 1 <= b.interval_hours <= 168 or not 1 <= b.keep <= 90:
        raise HTTPException(400, '周期 1–168 小时，保留 1–90 份')

@router.get('/targets', dependencies=[Depends(require_perm('monitor_manage'))])
def targets(org: int=0, user=Depends(get_current_user), db: Session=Depends(get_db)):
    oid = org if org and is_platform_admin(user) else user_org_id(user)
    return [dict(id=h.id, name=h.name) for h in _targets(db, BackupPolicy(org_id=oid))]

def _audit(db, user, p, act, detail=''):
    db.add(AuditLog(org_id=p.org_id, user_id=user.username, actor_type='human', action='backup.' + act, target=f'policy#{p.id} {p.name}', detail=detail))

def _brief(p: BackupPolicy):
    return {'org_id': p.org_id, 'id': p.id, 'name': p.name, 'host_ids': p.host_ids, 'paths': p.paths, 'interval_hours': p.interval_hours, 'keep': p.keep, 'diff_notify': p.diff_notify, 'channels': p.channels, 'ai_review': p.ai_review, 'enabled': p.enabled, 'last_run_at': p.last_run_at.isoformat() if p.last_run_at else None, 'created_at': p.created_at.isoformat() if p.created_at else None}

def _snap_brief(s: ConfigSnapshot):
    return {'id': s.id, 'policy_id': s.policy_id, 'host_id': s.host_id, 'host_name': s.host_name, 'file_count': s.file_count, 'total_bytes': s.total_bytes, 'changed': s.changed, 'status': s.status, 'error': '快照不完整' if s.error else '', 'created_at': s.created_at.isoformat() if s.created_at else None}

@router.get('/presets')
def presets():
    return PRESET_PATHS

@router.get('/policies')
def list_policies(user=Depends(get_current_user), db: Session=Depends(get_db)):
    from .orgs import is_platform_admin, user_org_id
    q = db.query(BackupPolicy)
    if not is_platform_admin(user):
        q = q.filter(BackupPolicy.org_id == user_org_id(user))
    rows = q.order_by(BackupPolicy.id).all()
    metrics = coverage(db, rows)
    return [dict(_brief(p), health=metrics[p.id]) for p in rows]

@router.post('/policies', dependencies=[Depends(require_perm('monitor_manage'))])
def create_policy(body: PolicyIn, user=Depends(get_current_user), db: Session=Depends(get_db)):
    _validate(body, db, user_org_id(user))
    from ..enterprise import feature_limit
    lim = feature_limit('config_backup')
    if lim is not None:
        cnt = db.query(BackupPolicy).count()
        if cnt >= lim:
            raise HTTPException(403, f'社区版配置备份最多 {lim} 个策略（当前 {cnt} 个），激活企业 License 解锁不限数量')
    p = BackupPolicy(**body.model_dump(), org_id=getattr(user, 'org_id', None) or 1)
    db.add(p)
    db.flush()
    _audit(db, user, p, 'policy.create')
    db.commit()
    db.refresh(p)
    return _brief(p)

def _policy_scoped(db: Session, user, pid: int) -> BackupPolicy:
    from .orgs import is_platform_admin, user_org_id
    p = db.get(BackupPolicy, pid)
    if not p:
        raise HTTPException(404, '策略不存在')
    if not is_platform_admin(user) and (p.org_id or 1) != user_org_id(user):
        raise HTTPException(404, '策略不存在')
    return p

def _snap_scoped(db: Session, user, sid: int) -> ConfigSnapshot:
    s = db.get(ConfigSnapshot, sid)
    if not s:
        raise HTTPException(404, '快照不存在')
    p = _policy_scoped(db, user, s.policy_id)
    if not db.query(Host.id).filter(Host.id == s.host_id, Host.org_id == p.org_id).first():
        raise HTTPException(404, '主机不属于该策略租户')
    return s

@router.put('/policies/{pid}', dependencies=[Depends(require_perm('monitor_manage'))])
def update_policy(pid: int, body: PolicyIn, user=Depends(get_current_user), db: Session=Depends(get_db)):
    p = _policy_scoped(db, user, pid)
    if running(pid):
        raise HTTPException(409, '运行中，请稍后修改')
    _validate(body, db, p.org_id)
    _audit(db, user, p, 'policy.update', f'enabled={body.enabled} interval={body.interval_hours} keep={body.keep}')
    for k, v in body.model_dump().items():
        setattr(p, k, v)
    db.commit()
    return _brief(p)

@router.delete('/policies/{pid}', dependencies=[Depends(require_perm('monitor_manage'))])
def delete_policy(pid: int, confirm_count: int=-1, user=Depends(get_current_user), db: Session=Depends(get_db)):
    p = _policy_scoped(db, user, pid)
    if p.enabled or running(pid):
        raise HTTPException(409, '请先停用策略并等待任务结束')
    snaps = db.query(ConfigSnapshot).filter(ConfigSnapshot.policy_id == pid).all()
    if confirm_count != len(snaps):
        raise HTTPException(409, '请刷新并确认要清理的快照数')
    _audit(db, user, p, 'policy.delete', f'snapshots={len(snaps)}')
    for s in snaps:
        _remove_files(db, s)
        db.delete(s)
    db.delete(p)
    db.commit()
    return {'ok': True}

@router.post('/policies/{pid}/run-now', dependencies=[Depends(require_perm('monitor_manage'))])
def run_now(pid: int, user=Depends(get_current_user), db: Session=Depends(get_db)):
    p = _policy_scoped(db, user, pid)
    import threading
    if not p.enabled or not _targets(db, p):
        raise HTTPException(409, '策略未启用或没有可用目标')
    if not reserve(pid):
        raise HTTPException(409, '该策略已在运行')
    try:
        _audit(db, user, p, 'policy.request')
        db.commit()
        threading.Thread(target=run_policy, args=(pid, True), daemon=True).start()
    except Exception:
        release(pid)
        raise
    return {'ok': True, 'message': '备份已触发（SFTP 拉取可能需要十几秒），稍后刷新快照列表'}

@router.get('/snapshots')
def list_snapshots(policy_id: int=0, host_id: int=0, changed_only: bool=False, limit: int=50, user=Depends(get_current_user), db: Session=Depends(get_db), page: int=0, status: str='', anchor: int=0):
    S = ConfigSnapshot
    q = db.query(S).join(BackupPolicy, BackupPolicy.id == S.policy_id).join(Host, Host.id == S.host_id).filter(BackupPolicy.org_id == Host.org_id)
    if not is_platform_admin(user):
        q = q.filter(BackupPolicy.org_id == user_org_id(user))
    if status:
        q = q.filter(S.status == status)
    if anchor:
        q = q.filter(S.id <= anchor)
    if policy_id:
        q = q.filter(ConfigSnapshot.policy_id == policy_id)
    if host_id:
        q = q.filter(ConfigSnapshot.host_id == host_id)
    if changed_only:
        q = q.filter(ConfigSnapshot.changed == True)
    from sqlalchemy import func
    limit = max(1, min(200, limit))
    top = anchor or q.with_entities(func.max(S.id)).scalar() or 0
    q = q.filter(S.id <= top)
    from sqlalchemy.orm import defer
    rows = q.options(defer(S.files_json), defer(S.ai_review), defer(S.diff_summary)).order_by(S.id.desc()).offset(max(0, page - 1) * limit).limit(limit)
    items = [_snap_brief(row) for row in rows]
    return dict(items=items, total=q.count(), anchor=top) if page else items

@router.get('/snapshots/{sid}', dependencies=[Depends(require_perm('monitor_manage'))])
def snapshot_detail(sid: int, user=Depends(get_current_user), db: Session=Depends(get_db)):
    s = _snap_scoped(db, user, sid)
    d = _snap_brief(s)
    d['diff_summary'] = s.diff_summary
    d.update(error=s.error, ai_review=s.ai_review)
    return d

def _verified(s, download=False):
    try:
        if s.status not in ('first', 'done') or s.error or (not s.file_count):
            raise ValueError()
        root = _snapshot_dir(s)
        manifest = json.loads(s.files_json)
        if not isinstance(manifest, dict) or len(manifest) != s.file_count:
            raise ValueError()
        total = 0
        if download and (not space_available(root.parent, s.total_bytes)):
            raise HTTPException(507, '备份盘空间不足，无法生成临时下载文件')
        buf = tempfile.TemporaryFile(dir=root.parent) if download else None
        try:
            with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED, allowZip64=True) if download else nullcontext() as z:
                for rel, m in manifest.items():
                    if not isinstance(m, dict) or not _safe_path('/' + rel) or Path(rel).as_posix() != rel:
                        raise ValueError()
                    f = root / rel
                    if not f.is_relative_to(root) or f.resolve() != f or (not f.is_file()):
                        raise ValueError()
                    size = f.stat().st_size
                    if size != m['size']:
                        raise ValueError()
                    total += size
                    digest = hashlib.sha256()
                    left = size
                    with f.open('rb') as stream, z.open(rel, 'w', force_zip64=True) if download else nullcontext() as entry:
                        while left:
                            chunk = stream.read(min(CHUNK_BYTES, left))
                            if not chunk:
                                raise ValueError()
                            digest.update(chunk)
                            if download:
                                entry.write(chunk)
                            left -= len(chunk)
                        if stream.read(1) or digest.hexdigest() != m['sha256']:
                            raise ValueError()
            if total != s.total_bytes:
                raise ValueError()
            if not download:
                return dict(ok=True, files=len(manifest), bytes=total)
            buf.seek(0)
            return buf
        except BaseException:
            if buf is not None:
                buf.close()
            raise
    except (OSError, KeyError, ValueError, TypeError, RuntimeError):
        raise HTTPException(409, '快照缺失、不完整或与清单不一致，已停止导出，请重新备份')

def _inspect(db, user, sid, download):
    s = _snap_scoped(db, user, sid)
    p = _policy_scoped(db, user, s.policy_id)
    try:
        result = _verified(s, download)
    except HTTPException:
        _audit(db, user, p, 'verify.failed', f'snapshot#{sid}')
        db.commit()
        raise
    try:
        _audit(db, user, p, 'download' if download else 'verify', f'snapshot#{sid}')
        db.commit()
    except BaseException:
        if download:
            result.close()
        raise
    return result

@router.get('/snapshots/{sid}/verify', dependencies=[Depends(require_perm('monitor_manage'))])
def verify_snapshot(sid: int, user=Depends(get_current_user), db: Session=Depends(get_db)):
    return _inspect(db, user, sid, False)

@router.get('/snapshots/{sid}/download', dependencies=[Depends(require_perm('monitor_manage'))])
def download_snapshot(sid: int, user=Depends(get_current_user), db: Session=Depends(get_db)):
    data = _inspect(db, user, sid, True)

    def blocks():
        with data:
            yield from iter(lambda: data.read(CHUNK_BYTES), b'')
    return StreamingResponse(blocks(), background=BackgroundTask(data.close), media_type='application/zip', headers={'Content-Disposition': f'attachment; filename=backup_{sid}.zip', 'Cache-Control': 'no-store'})
