"""待审任务出站 webhook（微信审批通道 · 平台侧）

change/danger 任务进入 pending 时，主动 POST 通知外部审批渠道
（如 Hermes zongguan → 老板微信卡片）。设计要点（安全不变量不变）：
- 本模块只发通知，不开任何执行/审批绕过通道；审批仍走
  POST /api/exec/jobs/{id}/approve（Bearer 认证 + exec_approve 权限 + danger CONFIRM）。
- 默认关闭：未配置 URL 时不推任何数据。
- 配置优先级：DATA_DIR/exec_webhook.json（设置页热更新，写入后即为权威，
  空 url = 显式关闭）> 环境变量 AIBOTOPS_EXEC_WEBHOOK_URL / AIBOTOPS_EXEC_WEBHOOK_SECRET。
- 密钥头 X-Webhook-Secret；发送失败重试 1 次（共 2 次尝试）；
  daemon 线程异步发送，绝不阻塞任务创建主流程。
- 幂等：每任务 webhook_sent_at 标记 + 在途去重，同一任务不重复推。
- payload 契约见 docs/微信审批通道接口契约.md。
"""
import json
import logging
import os
import tempfile
import threading
import time
from datetime import datetime
from urllib.parse import urlsplit
import httpx
from .config import DATA_DIR
log = logging.getLogger('exec_webhook')
CONF_PATH = os.path.join(DATA_DIR, 'exec_webhook.json')
EVENT_PENDING = 'exec.pending'
EVENT_TEST = 'webhook.test'
TIMEOUT_S = 5.0
_lock = threading.Lock()
_inflight: set = set()

def load_conf() -> dict:
    """设置文件优先（存在即为权威）；无文件回退 env。读坏文件按关闭处理"""
    if os.path.exists(CONF_PATH):
        try:
            with open(CONF_PATH, encoding='utf-8') as f:
                d = json.load(f)
            return {'url': str(d.get('url') or '').strip(), 'secret': str(d.get('secret') or '').strip()}
        except Exception:
            log.exception('exec_webhook 配置损坏，按关闭处理')
            return {'url': '', 'secret': ''}
    return {'url': os.environ.get('AIBOTOPS_EXEC_WEBHOOK_URL', '').strip(), 'secret': os.environ.get('AIBOTOPS_EXEC_WEBHOOK_SECRET', '').strip()}

def save_conf(url: str, secret: str):
    os.makedirs(DATA_DIR, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=DATA_DIR, prefix='.exec_webhook_', suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump({'url': url, 'secret': secret}, f, ensure_ascii=False, indent=2)
        os.replace(tmp, CONF_PATH)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)

def mask_url(url: str) -> str:
    """审计展示：只保留 scheme://host[:port]/path，剥离 userinfo 与 query（可能含凭据）"""
    try:
        p = urlsplit(url)
        host = p.hostname or ''
        if ':' in host:
            host = f'[{host}]'
        netloc = f'{host}:{p.port}' if p.port else host
        return f'{p.scheme}://{netloc}{p.path}'
    except Exception:
        return '(invalid url)'

def build_payload(db, j) -> dict:
    """exec.pending 契约：job_id/host_ids/host_names/risk/script/created_at/approval_note"""
    from .models import Host
    ids = [int(x) for x in (j.host_ids or '').split(',') if x.strip()]
    names = {}
    if ids:
        q = db.query(Host).filter(Host.id.in_(ids))
        if (j.org_id or 1) != 1:
            q = q.filter(Host.org_id == j.org_id)
        names = {h.id: h.name for h in q.all()}
    return {'event': EVENT_PENDING, 'job_id': j.id, 'host_ids': ids, 'host_names': [names.get(i, f'#{i}') for i in ids], 'risk': j.risk_level, 'script': j.script or '', 'created_at': j.created_at.isoformat() if j.created_at else '', 'approval_note': j.approval_note or ''}

def post_with_retry(url: str, secret: str, payload: dict):
    """首发 + 失败重试 1 次。返回 (ok, err, attempts)；不抛异常"""
    err = ''
    for attempt in (1, 2):
        try:
            r = httpx.post(url, json=payload, headers={'X-Webhook-Secret': secret}, timeout=TIMEOUT_S, follow_redirects=False)
            if 200 <= r.status_code < 300:
                return (True, '', attempt)
            err = f'HTTP {r.status_code}'
        except Exception as e:
            err = f'{type(e).__name__}: {str(e)[:120]}'
        if attempt == 1:
            time.sleep(1.0)
    return (False, err, 2)

def _worker(job_id: int):
    from .db import SessionLocal
    from .models import ExecJob, AuditLog
    db = SessionLocal()
    try:
        j = db.get(ExecJob, job_id)
        if not j or j.status != 'pending' or j.webhook_sent_at:
            return
        conf = load_conf()
        if not conf['url']:
            return
        payload = build_payload(db, j)
        ok, err, attempts = post_with_retry(conf['url'], conf['secret'], payload)
        j.webhook_sent_at = datetime.utcnow()
        msg = f'ok attempts={attempts}' if ok else f'failed({err}) attempts={attempts}'
        msg += f" url={mask_url(conf['url'])}"
        db.add(AuditLog(action='job.webhook', actor_type='system', target=f'job#{j.id}', detail=msg[:250]))
        db.commit()
        log.info('exec webhook job#%s %s', j.id, 'ok' if ok else f'failed: {err}')
    except Exception:
        log.exception('exec webhook job#%s error', job_id)
        try:
            db.rollback()
        except Exception:
            pass
    finally:
        db.close()
        with _lock:
            _inflight.discard(job_id)

def notify_pending(job_id: int):
    """任务创建 commit 后调用。关闭/重复调用直接返回；绝不阻塞、绝不抛进主流程"""
    try:
        if not load_conf()['url']:
            return
        with _lock:
            if job_id in _inflight:
                return
            _inflight.add(job_id)
        threading.Thread(target=_worker, args=(job_id,), daemon=True, name=f'exec-webhook-{job_id}').start()
    except Exception:
        log.exception('exec webhook notify_pending error')
        with _lock:
            _inflight.discard(job_id)
