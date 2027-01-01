"""日志监控引擎：定时增量盯防主机日志关键字，命中→聚合通知(+AI简析)

核心机制：
- 增量读取：每(规则,主机,文件)维护行数游标。远端一条命令完成
  wc -l → 比游标多则 sed -n 'N+1,$p' | egrep pattern，避免拉全量日志
- 轮转检测：当前行数 < 游标 → 日志被 logrotate 截断，游标重置从头读
- 首轮基线：initialized=False 时只记行数不告警（防止把历史日志全炸出来）
- 命中聚合：一轮内同规则同主机的命中合并成一条通知，附样本行
- 安全：读取命令全部只读；pattern 经 shell 单引号转义
"""
import threading
import time
from datetime import datetime
from .db import SessionLocal
from .models import Host, AuditLog
from .logwatch_models import LogWatchHealth, LogWatchRule, LogWatchCursor, LogHit
from .executor import _connect
from .collector import _run_script
_last_run: dict = {}
_lock = threading.Lock()

def _sh_squote(s: str) -> str:
    """shell 单引号安全转义"""
    return "'" + s.replace("'", "'\\''") + "'"

def _read_batch(host, log_path, cursor, pattern, file_id='', baseline=False, max_lines=400):
    script = f"""\nset -o pipefail\nF={_sh_squote(log_path)}\nP={_sh_squote(pattern)}\nif [ ! -f "$F" ] || [ ! -r "$F" ]; then echo "@NOREAD"; exit 0; fi\nFID=$(stat -Lc '%d:%i' -- "$F") || exit 1\nTOTAL=$(wc -l < "$F") || exit 1\nSTART={int(cursor) + 1}\nOLD={_sh_squote(file_id)}\nif [ "$TOTAL" -lt {int(cursor)} ] || {{ [ -n "$OLD" ] && [ "$FID" != "$OLD" ]; }}; then START=1; fi\nif [ {int(baseline)} -eq 1 ]; then START=$((TOTAL+1)); fi\nSTOP=$((START+7999))\nif [ "$STOP" -gt "$TOTAL" ]; then STOP=$TOTAL; fi\necho "@META $FID $TOTAL $START $STOP"\nif [ "$START" -le "$STOP" ]; then\n  sed -n "$START,$STOP p;$STOP q" -- "$F" |\n    {{ grep -anEi -- "$P"; rc=$?; [ "$rc" -le 1 ]; }} |\n    LC_ALL=C awk -v cap={int(max_lines)} 'NR<=cap {{print "M" substr($0,1,425)}}' || exit 1\n  [ "$(wc -l < "$F")" -ge "$STOP" ] || exit 1\nfi\n[ "$(stat -Lc '%d:%i' -- "$F")" = "$FID" ] || exit 1\necho "@END"\n"""
    c = None
    try:
        c = _connect(host.ip, host.port, host.auth_user, host.auth_secret_enc, host.auth_type)
        out = _run_script(c, script, timeout=45, max_bytes=200000)
    except Exception as exc:
        return (cursor, [], file_id, 0, '连接或读取失败 · ' + type(exc).__name__)
    finally:
        if c:
            try:
                c.close()
            except Exception:
                pass
    if '@NOREAD' in out.split('\n'):
        return (cursor, [], file_id, 0, '日志不存在或不可读')
    try:
        lines = out.rstrip('\n').split('\n')
        if lines[-1] != '@END':
            raise ValueError()
        meta = next((i for i, l in enumerate(lines) if l.startswith('@META ')))
        _, fid, tot, first, last = lines[meta].split()
        total, start, stop = map(int, (tot, first, last))
        if not (1 <= start <= stop + 1 <= total + 1 and stop - start < 8000):
            raise ValueError()
        matches = []
        pos = start - 1
        for l in lines[meta + 1:-1]:
            number, sep, msg = l.partition(':')
            if not sep or not number.startswith('M'):
                raise ValueError()
            idx = start + int(number[1:]) - 1
            if not pos < idx <= stop:
                raise ValueError()
            pos = idx
            matches.append(msg.rstrip('\r')[:400])
        advance = pos if len(matches) == max_lines else stop
        return (advance, matches, fid, total - advance, '')
    except (ValueError, IndexError, StopIteration):
        return (cursor, [], file_id, 0, '采集不完整，请检查轮转、表达式及连接')

def _read_new_lines(host, log_path, cursor, pattern, max_lines=400):
    new, rows, _, _, err = _read_batch(host, log_path, cursor, pattern, max_lines=max_lines)
    return (new, rows, err)
AI_LOG_PROMPT = '你是 AibotOps 的日志分析助手。主机 {host_name}({host_ip}) 的日志 {log_path} 命中了盯防规则「{rule_name}」（关键字模式：{pattern}）。\n\n命中的日志行（最多20条样本）：\n{lines}\n\n请给出60字以内的中文简析：1)这是什么事件 2)严重程度 3)建议动作。直接输出结论文本。'

def _notify_hits(rule: LogWatchRule, host: Host, log_path: str, lines: list, ai_text: str):
    from .monitor_models import NotifyChannel
    from .notify import send_webhook, send_email_alert
    sev_icon = {'critical': '🔴', 'high': '🟠', 'medium': '🟡', 'low': '🔵'}.get(rule.severity, '🟡')
    sample = '\n'.join(lines[:rule.max_hits_per_alert or 20])
    from .notify_templates import render as render_tpl
    title, text = render_tpl('logwatch', {'sev_icon': sev_icon, 'rule_name': rule.name, 'host_name': host.name, 'host_ip': host.ip, 'log_path': log_path, 'hit_count': len(lines), 'sample': sample[:1200], 'ai_text': f'【AI 简析】{ai_text[:300]}' if ai_text else ''})
    text += f"\n时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
    results = []
    if rule.channels:
        db = SessionLocal()
        try:
            ids = [int(x) for x in rule.channels.split(',') if x.strip().isdigit()]
            chans = db.query(NotifyChannel).filter(NotifyChannel.id.in_(ids), NotifyChannel.enabled == True).all()
            from .notify_log import notify_logged
            for ch in chans:
                try:
                    ok, err = notify_logged(ch, title, text, source='logwatch', ref=f'rule#{rule.id}')
                    results.append(f"{ch.name}:{('ok' if ok else err[:40])}")
                except Exception as e:
                    results.append(f'{ch.name}:err {str(e)[:40]}')
        finally:
            db.close()
    return ';'.join(results)[:250]

def _analyze(rule, host, log_path, lines) -> str:
    if not rule.ai_analyze or not lines:
        return ''
    try:
        from .llm import chat
        prompt = AI_LOG_PROMPT.format(host_name=host.name, host_ip=host.ip, log_path=log_path, rule_name=rule.name, pattern=rule.pattern, lines='\n'.join(lines[:20])[:3000])
        reply = chat([{'role': 'user', 'content': prompt}], tier='worker', timeout=60, caller='logwatch')
        return (reply.get('content') or '').strip()[:500]
    except Exception:
        return ''
_active_rules = set()

def check_rule_once(rule_id: int):
    with _lock:
        if rule_id in _active_rules:
            return
        _active_rules.add(rule_id)
    try:
        _collect_rule(rule_id)
    finally:
        with _lock:
            _active_rules.discard(rule_id)

def _collect_rule(rule_id):
    db = SessionLocal()
    try:
        rule = db.get(LogWatchRule, rule_id)
        if not rule or not rule.enabled:
            return
        hosts = watch_hosts(db, rule)
        for h in hosts:
            for lp in dict.fromkeys((p.strip() for p in rule.log_paths.split(',') if p.strip())):
                try:
                    _collect_path(db, rule, h, lp)
                except Exception as e:
                    db.rollback()
                    db.add(AuditLog(action='logwatch.error', actor_type='system', org_id=rule.org_id, target=f'rule#{rule_id} host#{h.id}', detail=type(e).__name__))
                    db.commit()
    finally:
        db.close()

def watch_hosts(db, rule):
    q = db.query(Host).filter(Host.asset_type == 'linux', Host.org_id == rule.org_id)
    if rule.host_ids.strip():
        ids = [int(i) for i in rule.host_ids.split(',') if i.strip().isdigit()]
        q = q.filter(Host.id.in_(ids))
    return q.all()

def _collect_path(db, rule, h, lp):
    query = db.query(LogWatchCursor).filter_by(rule_id=rule.id, host_id=h.id, log_path=lp)
    cur = query.first()
    if cur is None:
        db.query(LogWatchRule).filter_by(id=rule.id).with_for_update().one()
        cur = query.first()
        if cur is None:
            cur = LogWatchCursor(rule_id=rule.id, host_id=h.id, log_path=lp, line_count=0, initialized=False)
            db.add(cur)
        db.commit()
    for _ in range(4):
        db.refresh(cur)
        was = (cur.line_count, cur.initialized, cur.updated_at)
        diag = db.get(LogWatchHealth, cur.id)
        prior = diag.file_id if diag else ''
        pattern = rule.pattern
        end, matched, fid, left, err = _read_batch(h, lp, cur.line_count or 0, pattern, prior, not cur.initialized)
        cur = query.populate_existing().with_for_update().one()
        if (cur.line_count, cur.initialized, cur.updated_at) != was:
            db.rollback()
            return
        db.refresh(rule)
        if not rule.enabled or rule.pattern != pattern:
            db.rollback()
            return
        diag = db.get(LogWatchHealth, cur.id)
        if not diag:
            diag = LogWatchHealth(cursor_id=cur.id)
            db.add(diag)
        now = datetime.utcnow()
        diag.attempted = now
        diag.error = err
        target = f'rule#{rule.id} host#{h.id}'
        if err:
            db.add(AuditLog(org_id=rule.org_id, action='logwatch.error', actor_type='system', target=target, detail=err))
            db.commit()
            return
        first = not cur.initialized
        diag.file_id = fid
        diag.backlog = left
        cur.line_count = end
        cur.updated_at = now
        cur.initialized = True
        hit = None
        if matched and (not first):
            hit = LogHit(rule_id=rule.id, host_id=h.id, host_name=h.name, log_path=lp, lines='\n'.join(matched), hit_count=len(matched))
            db.add(hit)
            db.add(AuditLog(org_id=rule.org_id, action='logwatch.hit', actor_type='system', target=target, detail=f'命中 {len(matched)} 行，余 {left} 行'))
        db.commit()
        if hit:
            sample = matched[:100]
            hit.ai_analysis = _analyze(rule, h, lp, sample) or ''
            hit.notified = _notify_hits(rule, h, lp, matched, hit.ai_analysis)
            db.commit()
        if not left:
            return

def tick_once():
    """调度轮：到期的启用规则并发检查"""
    db = SessionLocal()
    try:
        rules = db.query(LogWatchRule).filter(LogWatchRule.enabled == True).all()
        rule_ids = []
        now = time.time()
        for r in sorted(rules, key=lambda item: _last_run.get(item.id, 0)):
            if len(rule_ids) >= 8:
                break
            with _lock:
                if r.id in _active_rules:
                    continue
                last = _last_run.get(r.id, 0)
                if now - last < max(30, r.interval or 120) - 5:
                    continue
                _last_run[r.id] = now
            rule_ids.append(r.id)
    finally:
        db.close()
    if not rule_ids:
        return
    threads = [threading.Thread(target=check_rule_once, args=(rid,), daemon=True) for rid in rule_ids[:8]]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=90)

def start(scheduler):
    if not scheduler.get_job('logwatch'):
        scheduler.add_job(tick_once, 'interval', seconds=60, id='logwatch', max_instances=1, coalesce=True)
