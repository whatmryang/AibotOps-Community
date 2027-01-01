"""值班排班引擎：根据轮值表算出某天/当前值班人，含换班覆盖

轮转算法（无状态，随时可算）：
- 按天：offset_days = (day - start_date).days，index = offset_days % len(members)
- 按周：以 start_date 所在周一为第0周，index = (weeks_between) % len(members)
- 换班覆盖：DutyOverride 命中该日期则直接返回覆盖人
所有日期按北京时间（UTC+8）计算"今天"。
"""
import json
from datetime import datetime, date, timedelta
from .db import SessionLocal
from .duty_models import DutyRoster, DutyOverride
BJT = timedelta(hours=8)

def parse_members(raw: str) -> list:
    try:
        m = json.loads(raw or '[]')
        return m if isinstance(m, list) else []
    except Exception:
        return []

def _today_bjt() -> date:
    return (datetime.utcnow() + BJT).date()

def _week_start(d: date) -> date:
    """周一为一周起点"""
    return d - timedelta(days=d.weekday())

def member_on(roster: DutyRoster, day: date) -> dict:
    """算出 roster 在 day（北京日期）的轮值成员（不含换班覆盖）"""
    members = parse_members(roster.members)
    if not members:
        return {}
    start = (roster.start_date + BJT).date() if roster.start_date else day
    if roster.rotation == 'week':
        delta_weeks = (_week_start(day) - _week_start(start)).days // 7
        idx = delta_weeks % len(members)
    else:
        delta_days = (day - start).days
        idx = delta_days % len(members)
    if idx < 0:
        idx += len(members)
    m = members[idx]
    return {'name': m.get('name', '?'), 'phone': m.get('phone', ''), 'email': m.get('email', ''), 'index': idx, 'rotation': roster.rotation}

def on_duty(day: date | None=None, db=None) -> dict:
    """当前（或指定日期）值班人。多张启用轮值表时返回第一张的当值 + 全部表列表。

    返回 {on_duty: {name,phone,email,roster}, rosters: [{name, today_member, members_count}], overridden: bool}
    """
    day = day or _today_bjt()
    own_db = db is None
    if own_db:
        db = SessionLocal()
    try:
        rosters = db.query(DutyRoster).filter(DutyRoster.enabled == True).order_by(DutyRoster.id).all()
        overrides = {o.roster_id: o for o in db.query(DutyOverride).filter(DutyOverride.duty_date == datetime(day.year, day.month, day.day)).all()}
        result_rosters = []
        primary = None
        for r in rosters:
            ovr = overrides.get(r.id)
            if ovr:
                mem = {'name': ovr.member_name, 'phone': ovr.member_phone, 'email': '', 'index': -1, 'rotation': r.rotation}
                overridden = True
            else:
                mem = member_on(r, day)
                overridden = False
            entry = {'id': r.id, 'name': r.name, 'rotation': r.rotation, 'members_count': len(parse_members(r.members)), 'today_member': mem, 'overridden': overridden}
            result_rosters.append(entry)
            if primary is None and mem:
                primary = {'on_duty': mem, 'roster': r.name, 'roster_id': r.id, 'overridden': overridden}
        return {'date': day.isoformat(), 'on_duty': primary['on_duty'] if primary else {}, 'roster': primary['roster'] if primary else '', 'overridden': primary['overridden'] if primary else False, 'rosters': result_rosters}
    finally:
        if own_db:
            db.close()

def schedule_range(roster_id: int, days: int=14) -> list:
    """未来 N 天的排班表（含换班覆盖），用于日历预览"""
    db = SessionLocal()
    try:
        r = db.get(DutyRoster, roster_id)
        if not r:
            return []
        overrides = {o.duty_date.date(): o for o in db.query(DutyOverride).filter(DutyOverride.roster_id == roster_id).all()}
        base = _today_bjt()
        out = []
        for i in range(max(1, min(days, 90))):
            d = base + timedelta(days=i)
            ovr = overrides.get(d)
            if ovr:
                mem = {'name': ovr.member_name, 'phone': ovr.member_phone, 'email': ''}
                ov = True
            else:
                mem = member_on(r, d)
                ov = False
            out.append({'date': d.isoformat(), 'weekday': ['一', '二', '三', '四', '五', '六', '日'][d.weekday()], 'member': mem, 'overridden': ov})
        return out
    finally:
        db.close()
import json as _json
import threading
from pathlib import Path
from .config import DATA_DIR
_CFG_FILE = DATA_DIR / 'duty_reminder.json'
DEFAULT_CFG = {'enabled': False, 'hour': 9, 'minute': 0, 'channels': ''}

def load_reminder_cfg() -> dict:
    try:
        if _CFG_FILE.exists():
            cfg = {**DEFAULT_CFG, **_json.loads(_CFG_FILE.read_text(encoding='utf-8'))}
            return cfg
    except Exception:
        pass
    return dict(DEFAULT_CFG)

def save_reminder_cfg(cfg: dict):
    merged = {**load_reminder_cfg(), **cfg}
    merged['hour'] = max(0, min(23, int(merged.get('hour', 9))))
    merged['minute'] = max(0, min(59, int(merged.get('minute', 0))))
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    _CFG_FILE.write_text(_json.dumps(merged, ensure_ascii=False, indent=2), encoding='utf-8')
    try:
        import os
        os.chmod(_CFG_FILE, 384)
    except OSError:
        pass
    return merged

def _yesterday_summary(db) -> str:
    """昨日告警统计（北京时间口径）"""
    try:
        from .monitor_models import Alert
        today0 = datetime.combine(_today_bjt(), datetime.min.time())
        y0_utc = today0 - timedelta(days=1) - BJT
        y1_utc = today0 - BJT
        rows = db.query(Alert).filter(Alert.created_at >= y0_utc, Alert.created_at < y1_utc).all()
        if not rows:
            return '昨日告警：0 条'
        resolved = sum((1 for a in rows if a.status == 'resolved'))
        firing = sum((1 for a in rows if a.status == 'firing'))
        return f'昨日告警：{len(rows)} 条（已恢复 {resolved} / 未处理 {firing}）'
    except Exception:
        return ''

def send_reminder() -> dict:
    """推送今日值班提醒（供调度器/手动触发）"""
    cfg = load_reminder_cfg()
    if not cfg.get('enabled'):
        return {'skipped': 'disabled'}
    if not (cfg.get('channels') or '').strip():
        return {'skipped': 'no_channels'}
    info = on_duty()
    od = info.get('on_duty') or {}
    if not od.get('name'):
        return {'skipped': 'no_roster'}
    db = SessionLocal()
    try:
        from .monitor_models import NotifyChannel
        from .notify import send_webhook, send_email_alert
        from .notify_templates import render as render_tpl
        ids = [int(x) for x in cfg['channels'].split(',') if x.strip().isdigit()]
        chans = db.query(NotifyChannel).filter(NotifyChannel.id.in_(ids), NotifyChannel.enabled == True).all()
        title, text = render_tpl('duty_reminder', {'date': info.get('date', ''), 'member_name': od.get('name', ''), 'member_phone': f" {od['phone']}" if od.get('phone') else '', 'roster': info.get('roster', ''), 'overridden': '（今日为换班代值）\n' if info.get('overridden') else '', 'yesterday_summary': _yesterday_summary(db)})
        results = []
        from .notify_log import notify_logged
        for ch in chans:
            try:
                ok, err = notify_logged(ch, title, text, source='duty_reminder', ref=info.get('date', ''))
                results.append(f"{ch.name}:{('ok' if ok else err[:60])}")
            except Exception as e:
                results.append(f'{ch.name}:err {str(e)[:40]}')
        from .models import AuditLog
        db.add(AuditLog(action='duty.reminder', actor_type='system', target=od.get('name', ''), detail=';'.join(results)[:250]))
        db.commit()
        return {'sent': results}
    finally:
        db.close()

def register_jobs(scheduler):
    """注册每日提醒 cron 到主调度器（时区按系统本地=北京时间部署假设）"""
    from apscheduler.triggers.cron import CronTrigger
    cfg = load_reminder_cfg()
    scheduler.add_job(send_reminder, CronTrigger(hour=cfg['hour'], minute=cfg['minute']), id='duty_reminder', replace_existing=True, max_instances=1, coalesce=True)

def reschedule(scheduler_holder):
    """配置变更后重排（scheduler_holder: callable 返回 scheduler 实例）"""
    sch = scheduler_holder()
    if sch:
        register_jobs(sch)
