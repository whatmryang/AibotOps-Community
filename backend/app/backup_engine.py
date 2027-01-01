"""配置备份引擎：SSH/SFTP 拉取主机关键配置 → 本地快照 → 与上份 diff → 变更通知(+可选AI审查)

设计：
- 快照落盘 data/backups/{host_id}/{YYYYmmdd_HHMMSS}/（保持源目录结构），DB 只存元数据+文件哈希清单
- diff 基于 sha256 清单对比：新增/删除/修改三类，修改文件生成 unified diff 摘要（截断存储）
- 首轮只记基线（status=first）不告警——与日志监控同一防炸屏哲学
- 保留策略：每主机滚动保留 keep 份，超出删最旧
- 全程只读远端；快照按块写入，按实际磁盘余量保护存储，不按版本限制备份容量
"""
import hashlib
import shutil
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from .config import DATA_DIR
from .db import SessionLocal
from .models import Host, AuditLog
from .backup_models import BackupPolicy, ConfigSnapshot
from .executor import _connect
BACKUP_ROOT = DATA_DIR / 'backups'
CHUNK_BYTES = 256 * 1024
DIFF_PREVIEW_BYTES = 512 * 1024

def space_available(folder, needed):
    disk = shutil.disk_usage(folder)
    return disk.free >= needed + min(disk.total // 100, 512 * 1024 * 1024)
MAX_DIFF_CHARS = 8000
_last_run: dict = {}
_lock = threading.Lock()
_running = set()

def reserve(pid):
    with _lock:
        if pid in _running:
            return False
        _running.add(pid)
        return True

def release(pid):
    with _lock:
        _running.discard(pid)

def running(pid):
    with _lock:
        return pid in _running

def _snapshot_dir(s):
    import re
    raw = s.rel_dir or ''
    if not re.fullmatch(str(s.host_id) + '/[0-9]{8}_[0-9]{6}(?:_[0-9]+_[0-9]+)?', raw):
        raise ValueError('快照目录标识无效')
    root = BACKUP_ROOT.resolve()
    path = root / raw
    if path.resolve() != path or not path.is_relative_to(root):
        raise ValueError('快照目录异常')
    return path

def _remove_files(db, s):
    other = db.query(ConfigSnapshot.id).filter(ConfigSnapshot.id != s.id, ConfigSnapshot.rel_dir == s.rel_dir).first()
    if other:
        return
    path = _snapshot_dir(s)
    if path.exists():
        shutil.rmtree(path)

def _safe_path(p):
    return p.startswith('/') and bool(p.strip('/')) and (not any((c in p for c in ('\\', ':', '\x00', '\n', '\r')))) and (not any((part in ('..', '.') for part in p.split('/'))))

def _targets(db, p):
    query = db.query(Host).filter(Host.org_id == p.org_id)
    if (p.host_ids or '').strip():
        ids = {int(i) for i in p.host_ids.split(',') if i.strip().isdigit()}
        if not ids:
            return []
        query = query.filter(Host.id.in_(ids))
    return [h for h in query if (h.asset_type or 'linux') == 'linux']

def _sha256(fp: Path) -> str:
    h = hashlib.sha256()
    with open(fp, 'rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()

def _sftp_fetch_tree(sftp, remote_path: str, local_root: Path, budget: dict) -> list:
    """递归拉取远端路径到 local_root（保持相对结构）。budget 跟踪字节数与存储不足状态。
    返回 [(rel_path, size, sha256, mtime)]"""
    out = []
    import stat as statmod
    if budget['exceeded']:
        return out
    if not _safe_path(remote_path) or len(Path(remote_path).parts) > 64:
        budget['miss'] += 1
        return out
    try:
        st = sftp.lstat(remote_path)
        if statmod.S_ISDIR(st.st_mode):
            for e in sftp.listdir_attr(remote_path):
                if budget['exceeded']:
                    break
                if not e.filename or '/' in e.filename or e.filename in ('.', '..'):
                    budget['miss'] += 1
                    continue
                out.extend(_sftp_fetch_tree(sftp, remote_path.rstrip('/') + '/' + e.filename, local_root, budget))
            return out
        if statmod.S_ISLNK(st.st_mode):
            return out
        if not statmod.S_ISREG(st.st_mode) or st.st_size is None or st.st_size < 0:
            budget['miss'] += 1
            return out
        size = st.st_size
        if not space_available(local_root, size):
            budget['exceeded'] = True
            return out
        rel = Path(remote_path.lstrip('/')).as_posix()
        dest = local_root / rel
        if not dest.resolve().is_relative_to(local_root.resolve()):
            raise ValueError('备份路径越界')
        if rel in budget['seen']:
            return out
        dest.parent.mkdir(parents=True, exist_ok=True)
        left = size
        try:
            with sftp.open(remote_path, 'rb') as src, dest.open('xb') as dst:
                while left:
                    chunk = src.read(min(CHUNK_BYTES, left))
                    if not chunk or len(chunk) > left:
                        raise OSError('源文件长度变化')
                    if not space_available(local_root, len(chunk)):
                        budget['exceeded'] = True
                        raise OSError('存储空间不足')
                    dst.write(chunk)
                    left -= len(chunk)
                if src.read(1):
                    raise OSError('源文件长度变化')
                end = sftp.lstat(remote_path)
                if end.st_size != size or end.st_mtime != st.st_mtime or (not statmod.S_ISREG(end.st_mode)):
                    raise OSError('备份中源文件已变化')
        except FileExistsError:
            raise
        except OSError:
            dest.unlink(missing_ok=True)
            raise
        budget['seen'].add(rel)
        budget['total'] += size
        out.append((rel, size, _sha256(dest), datetime.utcfromtimestamp(st.st_mtime).isoformat() if st.st_mtime else ''))
    except IOError:
        budget['miss'] += 1
    return out

def _diff_snapshots(prev_files: dict, cur_files: dict) -> tuple:
    """对比两份文件清单，返回 (changed, summary_text, changed_rel_list)"""
    added = [p for p in cur_files if p not in prev_files]
    removed = [p for p in prev_files if p not in cur_files]
    modified = [p for p in cur_files if p in prev_files and cur_files[p].get('sha256') != prev_files[p].get('sha256')]
    changed = bool(added or removed or modified)
    lines = []
    if added:
        lines.append(f'新增 {len(added)}: ' + ', '.join(added[:10]))
    if removed:
        lines.append(f'删除 {len(removed)}: ' + ', '.join(removed[:10]))
    if modified:
        lines.append(f'修改 {len(modified)}: ' + ', '.join(modified[:10]))
    return (changed, '\n'.join(lines), modified)

def _file_diff(prev_dir: Path, cur_dir: Path, rel: str) -> str:
    """生成单文件 unified diff（文本文件；二进制只报哈希变化）"""
    import difflib
    try:
        if max((prev_dir / rel).stat().st_size, (cur_dir / rel).stat().st_size) > DIFF_PREVIEW_BYTES:
            return f'文件内容已变更，大文件仅比对完整哈希：{rel}'
        old = (prev_dir / rel).read_text(encoding='utf-8', errors='replace').splitlines()
        new = (cur_dir / rel).read_text(encoding='utf-8', errors='replace').splitlines()
        d = list(difflib.unified_diff(old, new, fromfile=f'上一份/{rel}', tofile=f'当前/{rel}', lineterm='', n=2))
        return '\n'.join(d[:120])
    except Exception:
        return f'(二进制或读取失败: {rel})'
AI_REVIEW_PROMPT = '你是 AibotOps 的配置审计助手。主机 {host_name}({host_ip}) 的配置备份检测到变更。\n\n变更摘要：\n{summary}\n\n变更内容 diff（截断）：\n{diffs}\n\n请判断（80字内）：1)这是什么性质的变更（正常运维/软件升级/可疑篡改）2)是否有安全风险（如 SSH 放开 root 登录、防火墙关闭、新增可疑 cron/账户）3)需要人工关注吗。直接输出结论。'

def _ai_review(host, summary: str, diffs: str) -> str:
    try:
        from .llm import chat
        prompt = AI_REVIEW_PROMPT.format(host_name=host.name, host_ip=host.ip, summary=summary[:1500], diffs=diffs[:6000])
        reply = chat([{'role': 'user', 'content': prompt}], tier='worker', timeout=90, caller='config_review')
        return (reply.get('content') or '').strip()[:800]
    except Exception:
        return ''

def _notify_change(policy: BackupPolicy, host: Host, snap: ConfigSnapshot):
    if not policy.diff_notify or not policy.channels:
        return
    from .monitor_models import NotifyChannel
    from .notify import send_webhook, send_email_alert
    db = SessionLocal()
    try:
        ids = [int(x) for x in policy.channels.split(',') if x.strip().isdigit()]
        chans = db.query(NotifyChannel).filter(NotifyChannel.id.in_(ids), NotifyChannel.enabled == True).all()
        from .notify_templates import render as render_tpl
        title, text = render_tpl('config_change', {'host_name': host.name if host else '-', 'policy_name': policy.name, 'diff_summary': snap.diff_summary[:600], 'ai_review': f'【AI 审查】{snap.ai_review[:400]}' if snap.ai_review else ''})
        from .notify_log import notify_logged
        for ch in chans:
            try:
                notify_logged(ch, title, text, source='backup', ref=f'policy#{policy.id}')
            except Exception:
                pass
    finally:
        db.close()

def run_policy(policy_id: int, reserved=False):
    if not reserved and (not reserve(policy_id)):
        return False
    try:
        return _execute_policy(policy_id)
    finally:
        release(policy_id)

def _execute_policy(policy_id: int):
    """执行一轮策略：对每台目标主机做快照 → diff → 通知"""
    db = SessionLocal()
    try:
        policy = db.get(BackupPolicy, policy_id)
        if not policy or not policy.enabled:
            return
        hosts = _targets(db, policy)
        if not hosts:
            raise ValueError('本组织无可备份的 Linux 主机')
        paths = [p.strip() for p in (policy.paths or '').split(',') if p.strip()]
        if not paths or not all((_safe_path(p) for p in paths)):
            raise ValueError('请核对备份路径')
        for h in hosts:
            _snapshot_host(db, policy, h, paths)
        policy.last_run_at = datetime.utcnow()
        db.commit()
        with _lock:
            _last_run[policy_id] = time.time()
        return True
    except Exception as e:
        db.rollback()
        try:
            db.add(AuditLog(org_id=policy.org_id if policy else 1, action='backup.error', actor_type='system', target=f'policy#{policy_id}', detail=str(e)[:300]))
            db.commit()
        except Exception:
            pass
    finally:
        db.close()

def _snapshot_host(db, policy: BackupPolicy, host: Host, paths: list):
    ts = datetime.utcnow()
    if policy.org_id != host.org_id:
        raise ValueError('目标归属已变化')
    rel_dir = f"{host.id}/{ts.strftime('%Y%m%d_%H%M%S')}_{policy.id}_{ts.microsecond}"
    local_root = _snapshot_dir(ConfigSnapshot(host_id=host.id, rel_dir=rel_dir))
    local_root.mkdir(parents=True, exist_ok=False, mode=448)
    files = []
    err = ''
    c = None
    try:
        c = _connect(host.ip, host.port, host.auth_user, host.auth_secret_enc, host.auth_type)
        sftp = c.open_sftp()
        budget = {'total': 0, 'exceeded': False, 'miss': 0, 'seen': set()}
        try:
            for p in paths:
                files.extend(_sftp_fetch_tree(sftp, p, local_root, budget))
        finally:
            sftp.close()
        if budget['miss']:
            err = f"有 {budget['miss']} 项不可读或已变化，未形成完整基线"
        if budget['exceeded']:
            err = '备份存储可用空间不足，已中止并清理本次未完成的快照'
    except Exception as e:
        err = '读取失败，请核对主机连接和路径权限'
    finally:
        if c:
            try:
                c.close()
            except Exception:
                pass
    if err or not files:
        err = err or '未读取到可备份文件'
        shutil.rmtree(local_root, ignore_errors=True)
        snap = ConfigSnapshot(policy_id=policy.id, host_id=host.id, host_name=host.name, rel_dir=rel_dir, status='failed', error=err)
        db.add(snap)
        db.add(AuditLog(org_id=policy.org_id, action='backup.failed', actor_type='system', target=f'{host.name}', detail=err[:250]))
        db.commit()
        return
    import json
    files_map = {rel: {'size': sz, 'sha256': sha, 'mtime': mt} for rel, sz, sha, mt in files}
    prev = db.query(ConfigSnapshot).filter(ConfigSnapshot.host_id == host.id, ConfigSnapshot.policy_id == policy.id, ConfigSnapshot.status.in_(['done', 'first'])).order_by(ConfigSnapshot.id.desc()).first()
    snap = ConfigSnapshot(policy_id=policy.id, host_id=host.id, host_name=host.name, rel_dir=rel_dir, file_count=len(files), total_bytes=sum((f[1] for f in files)), files_json=json.dumps(files_map, ensure_ascii=False))
    if err:
        snap.error = err[:500]
    if not prev:
        snap.status = 'first'
        snap.diff_summary = f'首轮基线：{len(files)} 个文件'
    else:
        try:
            prev_map = json.loads(prev.files_json or '{}')
        except Exception:
            prev_map = {}
        changed, summary, modified = _diff_snapshots(prev_map, files_map)
        snap.changed = changed
        snap.status = 'done'
        if changed:
            prev_dir = _snapshot_dir(prev)
            diffs = []
            for rel in modified[:8]:
                d = _file_diff(prev_dir, local_root, rel)
                if d:
                    diffs.append(d)
            diff_text = '\n\n'.join(diffs)[:MAX_DIFF_CHARS]
            snap.diff_summary = (summary + ('\n\n' + diff_text if diff_text else ''))[:MAX_DIFF_CHARS + 1000]
            if policy.ai_review:
                snap.ai_review = _ai_review(host, summary, diff_text)
    db.add(snap)
    db.add(AuditLog(org_id=policy.org_id, action='backup.snapshot', actor_type='system', target=host.name, detail=f'policy={policy.name} files={len(files)} status={snap.status}' + (' 有变更' if snap.changed else '')))
    db.commit()
    db.refresh(snap)
    if snap.changed and snap.status == 'done':
        from types import SimpleNamespace
        threading.Thread(target=_notify_change, args=(SimpleNamespace(id=policy.id, name=policy.name, diff_notify=policy.diff_notify, channels=policy.channels), SimpleNamespace(name=host.name), SimpleNamespace(diff_summary=snap.diff_summary, ai_review=snap.ai_review)), daemon=True).start()
    keep = max(1, policy.keep or 7)
    olds = db.query(ConfigSnapshot).filter(ConfigSnapshot.host_id == host.id, ConfigSnapshot.policy_id == policy.id, ConfigSnapshot.status != 'failed').order_by(ConfigSnapshot.id.desc()).offset(keep).all()
    for o in olds:
        _remove_files(db, o)
        db.delete(o)
    if olds:
        db.commit()

def tick_once():
    db = SessionLocal()
    try:
        policies = db.query(BackupPolicy).filter(BackupPolicy.enabled == True).all()
        now = datetime.utcnow()
        due = []
        with _lock:
            for p in policies:
                if p.id in _running:
                    continue
                interval = max(600, (p.interval_hours or 24) * 3600) - 30
                if p.last_run_at and (now - p.last_run_at).total_seconds() < interval:
                    continue
                if time.time() - _last_run.get(p.id, 0) < interval:
                    continue
                due.append((p.last_run_at or datetime.min, p.id))
            selected = sorted(due)[:4]
            for _, pid in selected:
                _last_run[pid] = time.time()
    finally:
        db.close()
    for _, pid in selected:
        try:
            run_policy(pid)
        except Exception:
            pass

def start(scheduler):
    if not scheduler.get_job('config_backup'):
        scheduler.add_job(tick_once, 'interval', seconds=300, id='config_backup', max_instances=1, coalesce=True)

def coverage(db, policies):
    """Only snapshot metadata is required, including for a platform-wide check."""
    from sqlalchemy import func
    S = ConfigSnapshot
    ids = [p.id for p in policies]
    if not ids:
        return {}
    hosts = {}
    for hid, oid, kind in db.query(Host.id, Host.org_id, Host.asset_type).filter(Host.org_id.in_({p.org_id for p in policies})):
        if (kind or 'linux') == 'linux':
            hosts.setdefault(oid, set()).add(hid)
    latest = db.query(func.max(S.id)).filter(S.policy_id.in_(ids)).group_by(S.policy_id, S.host_id)
    rows = db.query(S.policy_id, S.host_id, S.created_at, S.status, S.file_count, S.error).filter(S.id.in_(latest))
    states = {(a, b): (ts, st, num, err) for a, b, ts, st, num, err in rows}
    counts = dict(db.query(S.policy_id, func.count(S.id)).filter(S.policy_id.in_(ids)).group_by(S.policy_id).all())
    result = {}
    now = datetime.utcnow()
    for p in policies:
        valid = hosts.get(p.org_id, set())
        targets = {int(x) for x in p.host_ids.split(',') if x.strip().isdigit()} if (p.host_ids or '').strip() else valid
        d = dict(targets=len(targets), ok=0, missing=0, failed=0, late=0, running=running(p.id), snapshots=counts.get(p.id, 0))
        for hid in targets:
            row = states.get((p.id, hid))
            if hid not in valid or not row:
                d['missing'] += 1
            elif row[1] not in ('first', 'done') or not row[2] or row[3]:
                d['failed'] += 1
            elif not row[0] or now - row[0] > timedelta(hours=2 * max(1, p.interval_hours or 24)):
                d['late'] += 1
            else:
                d['ok'] += 1
        d['state'] = 'disabled' if not p.enabled else 'empty' if not targets else next((k for k in ('failed', 'missing', 'late') if d[k]), 'ok')
        result[p.id] = d
    return result
