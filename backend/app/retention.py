"""数据保留策略引擎：定期清理只增不减的数据表，防止库无限膨胀。

设计原则：
- 每类数据独立配置保留天数 + 开关；默认值按数据价值分级（采集指标短、审计长）
- audit_logs 强制最少 180 天（等保要求日志留存≥6个月），API 层拦截
- alerts 只清 resolved 且恢复超过保留期的；firing/ack 永不自动删
- dry_run 预览只数不删；执行结果写 last_run + 审计
- SQLite 可选清理后 VACUUM 回收文件空间（默认关，VACUUM 期间锁库）
"""
from __future__ import annotations
import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
from sqlalchemy import text
from .db import SessionLocal, db_dialect
log = logging.getLogger('aibotops.retention')
CONFIG_PATH = Path(__file__).resolve().parent.parent / 'data' / 'retention.json'
TABLE_SPECS: dict = {'metrics': ('metrics', 'ts', 30, 7, '主机采集指标', ''), 'service_results': ('service_results', 'ts', 60, 7, '服务拨测结果', ''), 'log_hits': ('log_hits', 'ts', 90, 7, '日志监控命中', ''), 'waf_events': ('waf_events', 'ts', 60, 7, 'WAF 事件', ''), 'biz_metrics': ('biz_metrics', 'ts', 180, 7, '业务打点数据', ''), 'llm_usage': ('llm_usage', 'ts', 180, 7, 'LLM 用量记录', ''), 'task_runs': ('task_runs', 'ts', 60, 7, '定时任务运行记录', ''), 'kb_usage_logs': ('kb_usage_logs', 'ts', 180, 7, '知识库引用日志', ''), 'exec_results': ('exec_results', 'started_at', 90, 7, '批量执行结果', ''), 'script_run_logs': ('script_run_logs', 'created_at', 180, 7, '脚本执行记录', ''), 'anomaly_scans': ('anomaly_scans', 'started_at', 90, 7, '异常排查扫描', ''), 'vuln_scans': ('vuln_scans', 'started_at', 180, 7, '漏洞巡检扫描', ''), 'discovery_scans': ('discovery_scans', 'created_at', 90, 7, '资产发现扫描', ''), 'inspections': ('inspections', 'started_at', 180, 7, '一键巡检记录', ''), 'reports': ('reports', 'created_at', 365, 30, '运维报表', ''), 'ai_messages': ('ai_messages', 'created_at', 180, 7, 'AI 对话消息', ''), 'alerts': ('alerts', 'resolved_at', 180, 30, '已恢复告警', 'resolved_alerts'), 'sec_events': ('sec_events', 'created_at', 365, 180, '安全事件（等保≥180天）', 'closed_sec_events'), 'sec_handle': ('sec_handle', 'ts', 365, 180, '安全处置流水（等保≥180天）', ''), 'sec_ban_ledger': ('sec_ban_ledger', 'ts', 365, 180, '封禁台账（等保≥180天）', 'lifted_ban_ledger'), 'term_sessions': ('term_sessions', 'started_at', 180, 30, '终端会话录制', 'term_sessions'), 'audit_logs': ('audit_logs', 'ts', 365, 180, '审计日志（等保≥180天）', '')}
DEFAULTS = {'enabled': True, 'hour': 3, 'minute': 30, 'vacuum_after': False, 'tables': {k: {'enabled': True, 'days': spec[2]} for k, spec in TABLE_SPECS.items()}, 'last_run': None}

def _load() -> dict:
    cfg = json.loads(json.dumps(DEFAULTS))
    if CONFIG_PATH.exists():
        try:
            saved = json.loads(CONFIG_PATH.read_text(encoding='utf-8'))
            cfg['enabled'] = bool(saved.get('enabled', True))
            cfg['hour'] = max(0, min(23, int(saved.get('hour', 3))))
            cfg['minute'] = max(0, min(59, int(saved.get('minute', 30))))
            cfg['vacuum_after'] = bool(saved.get('vacuum_after', False))
            cfg['last_run'] = saved.get('last_run')
            for k, t in (saved.get('tables') or {}).items():
                if k in cfg['tables']:
                    spec = TABLE_SPECS[k]
                    cfg['tables'][k]['enabled'] = bool(t.get('enabled', True))
                    cfg['tables'][k]['days'] = max(spec[3], int(t.get('days', spec[2])))
        except Exception as e:
            log.warning('保留策略配置读取失败，用默认: %s', e)
    return cfg

def _save(cfg: dict):
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding='utf-8')

def get_config() -> dict:
    cfg = _load()
    out_tables = {}
    db = SessionLocal()
    try:
        for k, (table, tcol, ddays, dmin, label, special) in TABLE_SPECS.items():
            try:
                n = db.execute(text(f'SELECT COUNT(*) FROM {table}')).scalar() or 0
            except Exception:
                n = -1
            out_tables[k] = {**cfg['tables'][k], 'label': label, 'table': table, 'default_days': ddays, 'min_days': dmin, 'rows': n}
    finally:
        db.close()
    return {'enabled': cfg['enabled'], 'hour': cfg['hour'], 'minute': cfg['minute'], 'vacuum_after': cfg['vacuum_after'], 'last_run': cfg['last_run'], 'tables': out_tables}

def save_config(body: dict) -> dict:
    """校验并保存；返回新配置。非法值直接抛 ValueError（路由层转 400）"""
    cfg = _load()
    if 'enabled' in body:
        cfg['enabled'] = bool(body['enabled'])
    if 'hour' in body:
        h = int(body['hour'])
        if not 0 <= h <= 23:
            raise ValueError('hour 需在 0-23')
        cfg['hour'] = h
    if 'minute' in body:
        m = int(body['minute'])
        if not 0 <= m <= 59:
            raise ValueError('minute 需在 0-59')
        cfg['minute'] = m
    if 'vacuum_after' in body:
        cfg['vacuum_after'] = bool(body['vacuum_after'])
    for k, t in (body.get('tables') or {}).items():
        if k not in TABLE_SPECS:
            raise ValueError(f'未知数据类别: {k}')
        spec = TABLE_SPECS[k]
        if 'days' in t:
            d = int(t['days'])
            if d < spec[3]:
                raise ValueError(f'{spec[4]} 保留天数不能少于 {spec[3]} 天')
            if d > 3650:
                raise ValueError(f'{spec[4]} 保留天数不能超过 3650 天')
            cfg['tables'][k]['days'] = d
        if 'enabled' in t:
            cfg['tables'][k]['enabled'] = bool(t['enabled'])
    _save(cfg)
    return get_config()

def run_retention(dry_run: bool=False) -> dict:
    """执行一轮清理。dry_run 只统计不删除。返回 {items, total, dry_run, started/finished}"""
    cfg = _load()
    started = datetime.now()
    items = []
    total_counted = total_deleted = 0
    db = SessionLocal()
    try:
        for k, (table, tcol, _, _, label, special) in TABLE_SPECS.items():
            tcfg = cfg['tables'][k]
            if not tcfg['enabled']:
                continue
            cutoff = datetime.utcnow() - timedelta(days=tcfg['days'])
            try:
                if special == 'resolved_alerts':
                    where = f"status = 'resolved' AND {tcol} IS NOT NULL AND {tcol} < :cut"
                elif special == 'closed_sec_events':
                    where = f"status IN ('handled','fp') AND {tcol} IS NOT NULL AND {tcol} < :cut"
                elif special == 'lifted_ban_ledger':
                    where = f"state IN ('lifted','skipped') AND {tcol} IS NOT NULL AND {tcol} < :cut"
                elif special == 'term_sessions':
                    where = f"status != 'open' AND {tcol} IS NOT NULL AND {tcol} < :cut"
                else:
                    where = f'{tcol} IS NOT NULL AND {tcol} < :cut'
                n = db.execute(text(f'SELECT COUNT(*) FROM {table} WHERE {where}'), {'cut': cutoff}).scalar() or 0
                deleted = 0
                if n and (not dry_run):
                    if special == 'term_sessions':
                        rows = db.execute(text(f'SELECT record_path FROM {table} WHERE {where}'), {'cut': cutoff}).fetchall()
                        files_gone = 0
                        for rp, in rows:
                            if rp:
                                f = Path(__file__).resolve().parent.parent / 'data' / rp
                                try:
                                    if f.exists() and f.is_file():
                                        f.unlink()
                                        files_gone += 1
                                except Exception as fe:
                                    log.warning('录制文件删除失败 %s: %s', f, fe)
                        log.info('终端录制清理: 删除 %s 个录制文件', files_gone)
                    res = db.execute(text(f'DELETE FROM {table} WHERE {where}'), {'cut': cutoff})
                    deleted = res.rowcount if res.rowcount is not None else n
                    db.commit()
                total_counted += n
                total_deleted += deleted
                if n:
                    items.append({'key': k, 'label': label, 'table': table, 'days': tcfg['days'], 'expired': n, 'deleted': deleted})
            except Exception as e:
                db.rollback()
                log.warning('保留清理 %s 失败: %s', table, e)
                items.append({'key': k, 'label': label, 'table': table, 'days': tcfg['days'], 'expired': 0, 'deleted': 0, 'error': str(e)[:120]})
        if not dry_run and cfg['vacuum_after'] and (db_dialect() == 'sqlite'):
            try:
                db.execute(text('VACUUM'))
            except Exception as e:
                log.warning('VACUUM 失败: %s', e)
    finally:
        db.close()
    result = {'dry_run': dry_run, 'started_at': started.isoformat(timespec='seconds'), 'duration_ms': int((datetime.now() - started).total_seconds() * 1000), 'items': items, 'total_expired': total_counted, 'total_deleted': total_deleted}
    if not dry_run:
        cfg2 = _load()
        cfg2['last_run'] = {'at': result['started_at'], 'total_deleted': total_deleted, 'tables_touched': len(items)}
        _save(cfg2)
    return result
_job_id = 'retention_cleanup'

def register_jobs(scheduler):
    cfg = _load()
    if not cfg['enabled']:
        return
    from apscheduler.triggers.cron import CronTrigger
    scheduler.add_job(_tick, CronTrigger(hour=cfg['hour'], minute=cfg['minute']), id=_job_id, replace_existing=True, max_instances=1, misfire_grace_time=3600)
    log.info('数据保留清理已调度: 每天 %02d:%02d', cfg['hour'], cfg['minute'])

def reschedule(scheduler):
    """配置变更后重排调度"""
    try:
        scheduler.remove_job(_job_id)
    except Exception:
        pass
    cfg = _load()
    if cfg['enabled']:
        register_jobs(scheduler)

def _tick():
    try:
        from .models import AuditLog
        r = run_retention(dry_run=False)
        if r['total_deleted']:
            db = SessionLocal()
            try:
                db.add(AuditLog(action='retention.run', actor_type='ai', target='data', detail=f"自动清理 {r['total_deleted']} 行过期数据，涉及 {len(r['items'])} 张表"))
                db.commit()
            finally:
                db.close()
        log.info('保留清理完成: 删除 %s 行', r['total_deleted'])
    except Exception as e:
        log.error('保留清理失败: %s', e, exc_info=True)
