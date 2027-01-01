"""告警事件聚合根因分析引擎。

触发（自动）：_fire_alert 新建告警后检查——最近 STORM_WINDOW_MIN 分钟内新建的
非静默告警 >= STORM_THRESHOLD 条，且距上次自动分析超过 COOLDOWN_MIN 分钟，
则后台线程聚合分析。手动：POST /api/incidents/analyze 立即分析当前 firing 告警。

分析：把告警明细 + 涉及主机最近指标快照喂给 LLM（worker 档），要求输出
JSON {summary, root_cause, suggestion}；解析失败则整段文本塞 root_cause。

通知：复用告警规则里配置的渠道？不——事件通知走「所有启用的渠道」太吵，
这里只发第一个启用渠道（若无渠道则只记录）。模板 incident。
"""
from __future__ import annotations
import json
import logging
import threading
from datetime import datetime, timedelta
from .db import SessionLocal
from .models import Host, AuditLog
from .monitor_models import Alert, Metric, NotifyChannel
from .incident_models import Incident
log = logging.getLogger('aibotops.incident')
STORM_WINDOW_MIN = 10
STORM_THRESHOLD = 3
COOLDOWN_MIN = 30
_last_auto_at: datetime | None = None
_lock = threading.Lock()
ANALYZE_PROMPT = '你是资深运维专家（SRE）。下面是运维平台在 {window} 分钟窗口内聚合的一批告警，请做根因关联分析。\n\n## 告警列表（{count} 条）\n{alerts}\n\n## 涉及主机最近指标快照\n{metrics}\n\n## 要求\n1. 判断这些告警是同一根因引发的连锁反应，还是多个独立问题\n2. 找出最可能的根因（哪台主机哪个指标是先导异常，哪些是派生症状）\n3. 给出处置建议（按优先级排序，具体可执行）\n\n只输出 JSON，格式：\n{{"summary": "一句话概括事件", "root_cause": "根因分析（可多行）", "suggestion": "处置建议（可多行，按1. 2. 3.编号）"}}'

def _fmt_alert(a: Alert, host: Host | None) -> str:
    t = a.created_at.strftime('%H:%M:%S') if a.created_at else '?'
    hn = host.name if host else f'host#{a.host_id}'
    return f'- [{t}] {hn}: {a.message}' + (f' (已触发{a.fire_count}次)' if (a.fire_count or 1) > 1 else '')

def _metrics_snapshot(db, host_ids: list[int]) -> str:
    lines = []
    for hid in host_ids[:8]:
        h = db.get(Host, hid)
        m = db.query(Metric).filter(Metric.host_id == hid).order_by(Metric.id.desc()).first()
        if not h or not m:
            continue
        parts = [f'CPU {m.cpu_percent:.0f}%', f'内存 {m.mem_percent:.0f}%', f'磁盘 {m.disk_percent:.0f}%', f'负载 {m.load1:.2f}']
        if m.gpu_percent is not None:
            parts.append(f'GPU {m.gpu_percent:.0f}%')
        if m.gpu_temp is not None:
            parts.append(f'GPU温度 {m.gpu_temp:.0f}C')
        lines.append(f'- {h.name}({h.ip}): ' + ' '.join(parts))
    return '\n'.join(lines) if lines else '(无指标快照)'

def analyze_incident(trigger: str='manual', minutes: int | None=None) -> Incident | None:
    """聚合当前窗口内的告警并做 AI 根因分析。同步执行（调用方决定是否放线程）。
    无告警可聚合时返回 None。"""
    window = minutes or STORM_WINDOW_MIN
    db = SessionLocal()
    try:
        since = datetime.utcnow() - timedelta(minutes=window)
        alerts = db.query(Alert).filter(Alert.created_at >= since, Alert.suppressed == False).order_by(Alert.id).all()
        firing_old = db.query(Alert).filter(Alert.status == 'firing', Alert.created_at < since, Alert.suppressed == False).order_by(Alert.id).all()
        seen = {a.id for a in alerts}
        alerts += [a for a in firing_old if a.id not in seen]
        if not alerts:
            return None
        host_ids = sorted({a.host_id for a in alerts if a.host_id})
        hosts = {h.id: h for h in db.query(Host).filter(Host.id.in_(host_ids)).all()} if host_ids else {}
        inc = Incident(started_at=datetime.utcnow(), trigger=trigger, alert_ids=','.join((str(a.id) for a in alerts))[:4000], alert_count=len(alerts), host_ids=','.join((str(x) for x in host_ids))[:250], host_names=','.join((hosts[h].name for h in host_ids if h in hosts))[:500], status='analyzing')
        db.add(inc)
        db.commit()
        db.refresh(inc)
        inc_id = inc.id
        alert_lines = '\n'.join((_fmt_alert(a, hosts.get(a.host_id)) for a in alerts[:50]))
        prompt = ANALYZE_PROMPT.format(window=window, count=len(alerts), alerts=alert_lines, metrics=_metrics_snapshot(db, host_ids))
    finally:
        db.close()
    from .llm import chat
    db = SessionLocal()
    try:
        inc = db.get(Incident, inc_id)
        try:
            reply = chat([{'role': 'user', 'content': prompt}], tier='worker', timeout=120, caller='incident_rca')
            content = (reply.get('content') or '').strip()
            inc.raw_analysis = content[:8000]
            parsed = _parse_json(content)
            if parsed:
                inc.summary = str(parsed.get('summary', ''))[:500]
                inc.root_cause = str(parsed.get('root_cause', ''))[:6000]
                inc.suggestion = str(parsed.get('suggestion', ''))[:6000]
            else:
                inc.summary = content.split('\n', 1)[0][:500] or 'AI 分析完成（非结构化输出）'
                inc.root_cause = content[:6000]
            inc.status = 'done'
        except Exception as e:
            inc.status = 'failed'
            inc.summary = f'AI 分析失败: {str(e)[:200]}'
            log.warning('incident rca failed: %s', e)
        inc.finished_at = datetime.utcnow()
        db.add(AuditLog(action='incident.analyze', actor_type='ai', target=f'incident#{inc.id}', detail=f'{trigger} 聚合{inc.alert_count}条告警 status={inc.status}'))
        db.commit()
        if inc.status == 'done':
            _notify_incident(db, inc)
        db.refresh(inc)
        return inc
    finally:
        db.close()

def _parse_json(content: str) -> dict | None:
    """容错解析 LLM 输出的 JSON（可能裹 ```json 围栏或前后有废话）"""
    s = content.strip()
    if s.startswith('```'):
        s = s.strip('`')
        if s.lower().startswith('json'):
            s = s[4:]
    try:
        return json.loads(s)
    except Exception:
        pass
    i, j = (s.find('{'), s.rfind('}'))
    if 0 <= i < j:
        try:
            return json.loads(s[i:j + 1])
        except Exception:
            return None
    return None

def _notify_incident(db, inc: Incident):
    """事件分析完成 → 发第一个启用渠道（避免全渠道轰炸）"""
    try:
        from .notify import send_webhook, send_email_alert
        from .notify_templates import render as render_tpl
        ch = db.query(NotifyChannel).filter(NotifyChannel.enabled == True).first()
        if not ch:
            return
        title, text = render_tpl('incident', {'count': inc.alert_count, 'hosts': inc.host_names or '-', 'summary': inc.summary, 'root_cause': inc.root_cause[:800], 'suggestion': inc.suggestion[:800], 'window': STORM_WINDOW_MIN})
        from .notify_log import notify_logged
        ok, err = notify_logged(ch, title, text, source='incident', ref=f'incident#{inc.id}')
        inc.notified = f"{ch.name}:{('ok' if ok else err[:60])}"
        db.commit()
    except Exception as e:
        log.warning('incident notify failed: %s', e)

def maybe_auto_analyze():
    """_fire_alert 后调用：风暴判定 + 冷却，满足则后台线程分析。非阻塞。"""
    global _last_auto_at
    with _lock:
        now = datetime.utcnow()
        if _last_auto_at and now - _last_auto_at < timedelta(minutes=COOLDOWN_MIN):
            return
        db = SessionLocal()
        try:
            since = now - timedelta(minutes=STORM_WINDOW_MIN)
            n = db.query(Alert).filter(Alert.created_at >= since, Alert.suppressed == False).count()
        finally:
            db.close()
        if n < STORM_THRESHOLD:
            return
        _last_auto_at = now
    log.info('告警风暴检测: %s分钟内%s条告警，启动事件聚合分析', STORM_WINDOW_MIN, n)
    threading.Thread(target=_safe_analyze, daemon=True).start()

def _safe_analyze():
    try:
        analyze_incident(trigger='auto')
    except Exception as e:
        log.error('auto incident analyze crashed: %s', e, exc_info=True)
