"""安全中心引擎：共享 monitor scheduler 60s tick，每主机按 interval(默认300s) 独立到期。

设计 v1.1（Documents/devops/AibotOps安全监控移植设计方案.md）：
- 采集：Windows secprobe.ps1（relay / WinRM run_ps UTF-8 / SSH SFTP落盘-File GBK）、
        Linux linuxprobe.sh（executor.run_on_host base64管道，relay自动分流）
- 检测：sec_rules 纯函数（parse→rules），基线落 sec_baselines，事件落 sec_events（open事件同源合并）
- 通知复用 monitor 管线：NotifyChannel + notify_templates.render('sec_event') + notify_logged
- AI初诊复用 collector.collect_diagnose + llm.chat(tier='worker')，异步线程不阻塞采集轮
- 白名单铁律：内网/环回/云元数据段永不告警（sec_rules.ip_in_whitelist）；
  维护窗口(maintenance_active)/cfg.mute_until 静默：记录 suppressed 不通知
- P1 检测全只读；P3 sec_response 处置引擎：L6/H6红 事件落库后 auto_ban=True 自动封禁
  （白名单永不封+台账+可解封），每轮探针后台账对账 reconcile_bans
"""
import json
import logging
import os
import re
import threading
import traceback
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from . import sec_rules
from .db import SessionLocal
from .executor import run_on_host, _connect
from .models import Host, AuditLog
from .monitor_engine import maintenance_active, _on_duty_line
from .sec_models import SecEvent, SecBaseline, SecProbeCfg, ensure_cfg, cfg_rule_on, cfg_whitelist, _jload
log = logging.getLogger('aibotops.sec')
_PROBE_DIR = os.path.join(os.path.dirname(__file__), 'probes')
_MAX_EVIDENCE = 4096
_probe_lock = threading.Lock()
SEC_DIAG_PROMPT = '你是 AibotOps 的安全事件初诊助手。主机触发了安全中心入侵面告警，以下是事件详情与自动采集的诊断信息。\n请给出简洁的中文初诊报告（200字以内）：1)最可能的入侵/误报判断 2)风险程度 3)建议处置动作（具体命令，只给只读核查命令+处置建议，不要直接执行变更）。\n\n安全事件：[{rule}] {detail}\n对象：{obj}\n主机：{host_name} ({host_ip})\n\n诊断采集数据：\n{diag}\n'

def _probe_text(name: str) -> str:
    with open(os.path.join(_PROBE_DIR, name), encoding='utf-8') as f:
        return f.read()

def _cfg_val(cfg, key, default):
    """每主机阈值覆盖：rule_enabled JSON 里混存非bool键（int/str/list）即阈值覆盖。"""
    m = _jload(cfg.rule_enabled, {})
    v = m.get(key)
    return v if v is not None else default

def _win_probe_script(cfg) -> str:
    s = _probe_text('secprobe.ps1')
    th = sec_rules.DEFAULT_THRESHOLDS
    win = int(_cfg_val(cfg, 'h6_lookback_min', th['h6_lookback_min']))
    lb8 = int(_cfg_val(cfg, 'h8_lookback_min', th['h8_lookback_min']))
    lb3 = int(_cfg_val(cfg, 'h11_lookback_min', th['h11_lookback_min']))
    return s.replace('__WIN__', str(max(5, win))).replace('__LB8__', str(max(5, lb8))).replace('__LB3__', str(max(5, lb3)))

def _linux_probe_script(cfg) -> str:
    s = _probe_text('linuxprobe.sh')
    th = sec_rules.DEFAULT_THRESHOLDS
    fw = int(_cfg_val(cfg, 'l_fail_lookback_min', th['l_fail_lookback_min']))
    rw = int(_cfg_val(cfg, 'l_recent_win_min', th['l_recent_win_min']))
    dirs = _cfg_val(cfg, 'l_recent_dirs', ['/data/samba', '/www/wwwroot', '/var/www'])
    svcs = _cfg_val(cfg, 'l_services', ['sshd', 'crond', 'smb', 'nginx', 'docker'])
    if isinstance(dirs, str):
        dirs = dirs.split()
    if isinstance(svcs, str):
        svcs = svcs.split()
    dirs = ' '.join((str(d) for d in dirs if re.fullmatch('[A-Za-z0-9_./-]+', str(d)))) or '/tmp'
    svcs = ' '.join((str(x) for x in svcs if re.fullmatch('[A-Za-z0-9_.@-]+', str(x)))) or 'sshd'
    return s.replace('__FAIL_WIN__', str(max(5, fw))).replace('__RECENT_WIN__', str(max(2, rw))).replace('__RECENT_DIRS__', dirs).replace('__SVCS__', svcs)

def _win_ssh_probe(host, script: str) -> str:
    """SSH 通道 Windows：SFTP 落盘再 -File（EncodedCommand 8191 上限坑），PS5.1 控制台输出 GBK。
    脚本文件用完即删（best effort），不留常驻文件。"""
    remote = 'C:/Windows/Temp/_aibotops_secprobe.ps1'
    c = None
    try:
        port = host.port if host.port not in (3389, 5985, 5986) else 22
        c = _connect(host.ip, port, host.auth_user, host.auth_secret_enc, getattr(host, 'auth_type', 'password'))
        sftp = c.open_sftp()
        try:
            with sftp.open(remote, 'wb') as f:
                f.write(script.encode('utf-8-sig'))
        finally:
            sftp.close()
        _, out, errch = c.exec_command('powershell -NoProfile -ExecutionPolicy Bypass -File ' + remote, timeout=150)
        raw = out.read()
        stderr_text = ''
        try:
            stderr_text = errch.read().decode('gbk', 'replace')
        except Exception:
            pass
        try:
            c.exec_command('del /f /q C:\\Windows\\Temp\\_aibotops_secprobe.ps1', timeout=10)
        except Exception:
            pass
        result = raw.decode('gbk', 'replace')
        if stderr_text.strip() and (not result.strip()):
            result += '\n##STDERR##\n' + stderr_text[:500]
        return result
    finally:
        if c:
            try:
                c.close()
            except Exception:
                pass

def _collect(host: Host, cfg) -> str:
    """下发探针取回文本。全只读脚本。通道：relay > WinRM > SSH(Windows) / run_on_host(Linux)。"""
    is_relay_host = lambda h: False
    at = (getattr(host, 'asset_type', 'linux') or 'linux').lower()
    if at == 'windows':
        script = _win_probe_script(cfg)
        if is_relay_host(host) or (getattr(host, 'win_mode', 'rdp') or 'rdp') == 'winrm':
            r = run_on_host(host, script)
            if r.get('error') or r.get('rc') not in (0, None):
                raise RuntimeError('探针执行失败: ' + str(r.get('error') or r.get('stderr'))[:200])
            return r.get('stdout') or ''
        return _win_ssh_probe(host, script)
    if at != 'linux':
        raise RuntimeError('安全探针仅支持 linux/windows 主机（当前 asset_type=%s）' % at)
    script = _linux_probe_script(cfg)
    r = run_on_host(host, script)
    if r.get('error') or (r.get('rc') not in (0, None) and (not r.get('stdout'))):
        raise RuntimeError('探针执行失败: ' + str(r.get('error') or r.get('stderr'))[:200])
    return r.get('stdout') or ''

class _BL:
    """基线存取适配：kind→sec_baselines（JSON 序列化；get 返回 None=首轮建基线不告警）。"""

    def __init__(self, db: Session, host_id: int, org_id: int):
        self.db, self.host_id, self.org_id = (db, host_id, org_id)
        self._cache = {}

    def get(self, kind):
        if kind in self._cache:
            return self._cache[kind]
        row = self.db.query(SecBaseline).filter(SecBaseline.host_id == self.host_id, SecBaseline.kind == kind).first()
        v = None
        if row is not None:
            try:
                v = json.loads(row.value)
            except Exception:
                v = row.value
        self._cache[kind] = v
        return v

    def set(self, kind, value):
        self._cache[kind] = value
        row = self.db.query(SecBaseline).filter(SecBaseline.host_id == self.host_id, SecBaseline.kind == kind).first()
        text = json.dumps(value, ensure_ascii=False)
        if row is None:
            self.db.add(SecBaseline(org_id=self.org_id, host_id=self.host_id, kind=kind, value=text))
        else:
            row.value = text
            row.updated_at = datetime.utcnow()
NO_DIAG_RULES = {'L6', 'L7', 'H6', 'H7'}
NO_NOTIFY_RULES = {'L6', 'L7'}

def _notify_and_diagnose(event_id: int):
    """异步：AI初诊（先做，报告随通知发）→ 通知渠道。复用 monitor 同款管线。"""
    from .notify_templates import render as render_tpl
    from .notify_log import notify_logged
    from .monitor_models import NotifyChannel
    db = SessionLocal()
    try:
        ev = db.get(SecEvent, event_id)
        if not ev or ev.suppressed:
            return
        host = db.get(Host, ev.host_id)
        cfg = db.query(SecProbeCfg).filter(SecProbeCfg.host_id == ev.host_id).first()
        diagnosis = ''
        if ev.rule in NO_DIAG_RULES:
            ev.ai_diagnosis_status = 'skipped'
            ev.ai_diagnosis = ''
            db.commit()
        elif cfg is None or cfg.ai_diagnose:
            try:
                from .collector import collect_diagnose
                from .llm import chat
                diag_text = collect_diagnose(host) if host else ''
                prompt = SEC_DIAG_PROMPT.format(rule=ev.rule, detail=ev.detail[:1500], obj=ev.obj, host_name=host.name if host else f'host#{ev.host_id}', host_ip=host.ip if host else '-', diag=diag_text[:9000])
                reply = chat([{'role': 'user', 'content': prompt}], tier='worker', timeout=90, caller='sec_diag')
                diagnosis = reply.get('content', '')
                ev.ai_diagnosis = diagnosis[:4000]
                ev.ai_diagnosis_status = 'done'
            except Exception as e:
                ev.ai_diagnosis_status = 'failed'
                ev.ai_diagnosis = f'(AI 初诊失败: {str(e)[:200]})'
                diagnosis = ev.ai_diagnosis
            db.commit()
        if ev.rule in NO_NOTIFY_RULES:
            ev.notified = '静默:NO_NOTIFY_RULES(暴破/台账类不推送,自动封禁照常)'
            db.commit()
            return
        title, text = render_tpl('sec_event', {'level': '红' if ev.level == 'red' else '黄', 'rule': ev.rule, 'host_name': host.name if host else f'host#{ev.host_id}', 'host_ip': host.ip if host else '-', 'obj': ev.obj, 'detail': ev.detail[:800], 'time': (ev.created_at + timedelta(hours=8)).strftime('%Y-%m-%d %H:%M:%S') if ev.created_at else '', 'on_duty': _on_duty_line(db), 'diagnosis': '【AI 初诊】\n' + diagnosis[:800] if diagnosis else ''})
        q = db.query(NotifyChannel).filter(NotifyChannel.enabled == True)
        chan_ids = [int(x) for x in (cfg.channels or '').split(',') if x.strip().isdigit()] if cfg else []
        if chan_ids:
            q = q.filter(NotifyChannel.id.in_(chan_ids))
        results = []
        for ch in q.all():
            try:
                ok, err = notify_logged(ch, title, text, source='sec', ref=f'sec#{ev.id}')
                results.append(f"{ch.name}:{('ok' if ok else str(err)[:60])}")
            except Exception as e:
                results.append(f'{ch.name}:err {str(e)[:40]}')
        ev.notified = ';'.join(results)[:250]
        db.commit()
    except Exception:
        db.rollback()
        log.exception('sec notify/diagnose failed event=%s', event_id)
    finally:
        db.close()

def _geo_of(obj: str) -> str:
    """事件 obj 是纯 IPv4 时补离线归属地（ip2region xdb）；其余对象（账号/路径/键名）留空。
    任何失败静默返空——归属地是增强信息，绝不影响告警主链路（sec_geo 内部已兜底）。"""
    from .sec_response import _valid_ipv4
    if not _valid_ipv4(obj or ''):
        return ''
    from . import sec_geo
    return sec_geo.geo_short(obj)

def _emit_event(db: Session, host: Host, cfg, level: str, rule: str, obj: str, detail: str, evidence: str='') -> bool:
    """事件落库+同源合并+异步通知。返回是否新事件。
    去重口径：同 dedup_key 的 open 事件合并计数不重复通知；已 handled/fp 后再犯=新事件。"""
    now = datetime.utcnow()
    dedup_key = ('%s|%d|%s' % (rule, host.id, obj))[:255]
    ev = db.query(SecEvent).filter(SecEvent.dedup_key == dedup_key, SecEvent.status == 'open').order_by(SecEvent.id.desc()).first()
    if ev is not None:
        ev.fire_count = (ev.fire_count or 1) + 1
        ev.last_fire_at = now
        ev.detail = detail[:2000]
        if level == 'red' and ev.level != 'red':
            ev.level = 'red'
        db.commit()
        return False
    suppressed = maintenance_active(db, host.id) or bool(cfg.mute_until and now < cfg.mute_until)
    ev = SecEvent(org_id=host.org_id or 1, host_id=host.id, rule=rule, level=level, obj=obj[:255], detail=detail[:2000], evidence=(evidence or detail)[:_MAX_EVIDENCE], geo=_geo_of(obj), dedup_key=dedup_key, status='open', fire_count=1, last_fire_at=now, suppressed=bool(suppressed), created_at=now, ai_diagnosis_status='' if suppressed else 'skipped' if rule in NO_DIAG_RULES else 'pending')
    db.add(ev)
    db.add(AuditLog(org_id=host.org_id or 1, action='sec.fire', actor_type='system', target=host.name, detail=('[%s] %s' % (rule, detail) + (' [维护/静音静默]' if suppressed else ''))[:300]))
    db.commit()
    db.refresh(ev)
    if not suppressed:
        threading.Thread(target=_notify_and_diagnose, args=(ev.id,), daemon=True).start()
    return True

def _auto_respond(event_id: int):
    return None
_BAN_RULES_MAP = {}
_BAN_RULES = tuple(_BAN_RULES_MAP)

def _probe_host(db: Session, host: Host):
    cfg = ensure_cfg(db, host)
    if not cfg.enabled:
        return
    try:
        out = _collect(host, cfg)
    except Exception as ex:
        cfg.last_probe_at = datetime.utcnow()
        cfg.last_status = 'error'
        cfg.last_error = str(ex)[:255]
        db.commit()
        log.warning('sec probe %s failed: %s', host.name, ex)
        return
    at = (getattr(host, 'asset_type', 'linux') or 'linux').lower()
    if at == 'windows':
        r = sec_rules.parse_windows(out)
        runner = sec_rules.windows_rules
    else:
        r = sec_rules.parse_linux(out)
        runner = sec_rules.linux_rules
    if not r.get('done'):
        cfg.last_status, cfg.last_error = ('error', '探针输出不完整(%d字符,无DONE标记)' % len(out))
        cfg.last_probe_at = datetime.utcnow()
        db.commit()
        return
    bl = _BL(db, host.id, host.org_id or 1)
    first_round = bl.get('_init') is None
    rule_cfg = {'whitelist': cfg_whitelist(cfg)}
    for k, v in _jload(cfg.rule_enabled, {}).items():
        if not isinstance(v, bool):
            rule_cfg[k] = v
    events = []

    def emit(level, rule, obj, detail, evidence=''):
        if not cfg_rule_on(cfg, rule):
            return
        events.append((level, rule, obj, detail, evidence))
    runner(r, rule_cfg, bl, emit, lambda rule: cfg_rule_on(cfg, rule))
    db.commit()
    n_new = 0
    for level, rule, obj, detail, evidence in events:
        try:
            if _emit_event(db, host, cfg, level, rule, obj, detail, evidence):
                n_new += 1
        except Exception:
            db.rollback()
            log.exception('sec emit failed host=%s rule=%s', host.name, rule)
    if first_round:
        bl.set('_init', {'ts': datetime.utcnow().isoformat(), 'note': '首轮基线已建'})
        db.commit()
    cfg.last_probe_at = datetime.utcnow()
    cfg.last_status = 'baseline' if first_round else 'ok'
    cfg.last_error = ''
    db.commit()
    log.info('sec probe %s ok: events=%d new=%d first=%s', host.name, len(events), n_new, first_round)

def sec_tick():
    """共享 scheduler 每60s调一次；每主机按 interval 独立到期。串行防探针风暴。"""
    from .enterprise import feature_enabled
    if not feature_enabled('security_center'):
        return
    if not _probe_lock.acquire(blocking=False):
        return
    db: Session = SessionLocal()
    try:
        now = datetime.utcnow()
        hosts = db.query(Host).filter(Host.asset_type.in_(['linux', 'windows']), Host.status != 'offline').all()
        for host in hosts:
            try:
                cfg = ensure_cfg(db, host)
                if not cfg.enabled:
                    continue
                interval = max(60, cfg.interval or 300)
                if cfg.last_probe_at and (now - cfg.last_probe_at).total_seconds() < interval:
                    continue
                _probe_host(db, host)
            except Exception:
                db.rollback()
                log.error('sec_tick host %s error:\n%s', host.id, traceback.format_exc())
    finally:
        db.close()
        _probe_lock.release()

def register_jobs(scheduler):
    """挂共享 monitor scheduler（main._startup 调用，与 cron/report/service 同款）"""
    scheduler.add_job(sec_tick, 'interval', seconds=60, id='sec_probe', max_instances=1, coalesce=True)
