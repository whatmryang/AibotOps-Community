"""通知投递日志 + 失败自动重试。

设计：
- notify_logged(ch, title, text, source, ref) 是各引擎统一入口：发送→写 NotifyLog
- 失败进重试队列：指数退避 1/5/15 分钟，最多 3 次（RETRY_DELAYS）
- retry_tick() 由调度器每分钟驱动，扫 next_retry_at 到期的 failed 行补发
- 手动补发：POST /api/monitor/notify-logs/{id}/resend（重置计数立即发）
- 日志保留 30 天，由清理任务删除（retention 不接管，量大且独立生命周期）
"""
from __future__ import annotations
import logging
from datetime import datetime, timedelta
from .db import SessionLocal
from .notify import send_webhook, send_email_alert
from .notifylog_models import NotifyLog, NotifyBinding
from .notify_health import binding, blocked, partial
log = logging.getLogger('aibotops.notifylog')
RETRY_DELAYS = [1, 5, 15]
MAX_RETRY = len(RETRY_DELAYS)
KEEP_DAYS = 30

def safe_error(value):
    import re
    s = str(value or '')
    s = re.sub('(?i)https?://\\S+', '[地址已隐藏]', s)
    s = re.sub('(?i)(?:authorization|password|token|secret|signature|access_key|api[_-]?key|webhook|accesskeyid|key)["\']?\\s*[:=].*', '[凭据已隐藏]', s)
    s = re.sub('[\\w.+-]+@[\\w.-]+', '[邮箱]', s)
    return re.sub('(?<!\\d)1[3-9]\\d{9}(?!\\d)', '[手机号]', s)[:250]

def deliver(ch, title, text):
    try:
        if ch.kind == 'webhook':
            ok, err = send_webhook(ch.msg_type, ch.target, title, text, secret=ch.secret or '')
        elif ch.kind == 'sms':
            import json
            from .notify import send_sms
            extra = json.loads(ch.extra or '{}')
            ok, err = send_sms(ch.msg_type, ch.target, title, text, extra)
        elif ch.kind == 'email':
            ok, err = send_email_alert(ch.target, title[:80], text)
        else:
            return (False, '未知渠道类型')
        return (ok, '' if ok else safe_error(err))
    except Exception as exc:
        return (False, '通知渠道调用异常 (' + type(exc).__name__ + ')')

def record_attempt(row, ok, err, retries):
    now = datetime.utcnow()
    row.status = 'ok' if ok else 'failed' if retries >= MAX_RETRY or partial(err) else 'retrying'
    row.retry_count = retries
    row.sent_at = now if ok else None
    row.error = '' if ok else safe_error(err)
    row.next_retry_at = now + timedelta(minutes=RETRY_DELAYS[retries]) if row.status == 'retrying' else None

def notify_logged(ch, title: str, text: str, source: str='', ref: str='') -> tuple:
    ok, err = deliver(ch, title, text)
    db = SessionLocal()
    try:
        row = NotifyLog(channel_id=ch.id, channel_name=ch.name or '', kind=ch.kind, source=source[:32], ref=ref[:64], title=str(title)[:250], body=str(text)[:20000])
        record_attempt(row, ok, err, 0)
        db.add(row)
        if not ok:
            db.flush()
            db.add(NotifyBinding(log_id=row.id, digest=binding(ch)))
        db.commit()
    except Exception as exc:
        db.rollback()
        log.warning('notify log write failed: %s', type(exc).__name__)
    finally:
        db.close()
    return (ok, err)

def retry_tick():
    from .monitor_models import NotifyChannel
    now = datetime.utcnow()
    due = (NotifyLog.status == 'retrying') & (NotifyLog.next_retry_at <= now)
    with SessionLocal() as db:
        ids = [n for n, in db.query(NotifyLog.id).filter(due).order_by(NotifyLog.next_retry_at, NotifyLog.id).limit(20)]
    for nid in ids:
        try:
            with SessionLocal() as db:
                row = db.query(NotifyLog).filter(due, NotifyLog.id == nid).with_for_update(skip_locked=True).first()
                if not row:
                    continue
                ch = db.get(NotifyChannel, row.channel_id)
                snapshot = db.get(NotifyBinding, row.id)
                reason = blocked(db, row, ch, snapshot.digest if snapshot else '')
                if reason:
                    row.status = 'failed'
                    row.error = reason
                    row.next_retry_at = None
                else:
                    ok, err = deliver(ch, row.title, row.body)
                    record_attempt(row, ok, err, (row.retry_count or 0) + 1)
                db.commit()
        except Exception as exc:
            log.error('notify retry #%s failed: %s', nid, type(exc).__name__)
    with SessionLocal() as db:
        db.query(NotifyLog).filter(NotifyLog.created_at < now - timedelta(days=KEEP_DAYS), NotifyLog.status != 'retrying').delete(synchronize_session=False)
        db.commit()

def register_jobs(scheduler):
    from apscheduler.triggers.interval import IntervalTrigger
    scheduler.add_job(retry_tick, IntervalTrigger(minutes=1), id='notify_retry', replace_existing=True, max_instances=1, misfire_grace_time=120)
    log.info('通知重试任务已调度（每分钟）')
