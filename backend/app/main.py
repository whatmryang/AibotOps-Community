"""AibotOps API 入口

启动：venv\\Scripts\\python.exe -m uvicorn app.main:app --port 8000 --reload
文档：http://127.0.0.1:8000/docs
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from .config import APP_NAME, VERSION
from .db import Base, engine
import logging
logger = logging.getLogger('aibotops.main')
from .routers import ai, audit, auth, backup, dashboard, duty, exec, fileman, gateway_account, hosts, incidents, kb, logwatch, monitor, orgs, phase4, retention, scripts, sec, settings, term, users, waf
from .ai_models import AISession, AIMessage
from .auth_models import User
from .monitor_models import Metric, AlertRule, Alert, NotifyChannel, MaintenanceWindow, AlertMute
from .waf_models import WafSite, WafRule, WafEvent
from .phase4_models import CronTask, TaskRun
from .kb_models import KnowledgeItem, KbUsageLog
from .vuln_models import VulnScan, VulnFinding
from .inspection_models import Inspection, InspectionItem
from .llm_usage_models import LlmUsage
from .report_models import Report
from .service_models import ServiceCheck, ServiceResult
from .anomaly_models import AnomalyScan
from .hermes_models import HermesTask
from .remediation_models import RemediationPlan
from .logwatch_models import LogWatchRule, LogWatchCursor, LogHit
from .baseline_models import BaselineConfig, HostBaseline
from .biz_models import BizMetric, BizAlertRule
from .backup_models import BackupPolicy, ConfigSnapshot
from .duty_models import DutyRoster, DutyOverride
from .discovery_models import DiscoveryScan, DiscoveredAsset
from .script_models import ScriptItem, ScriptRunLog
from .term_models import TermSession
from .incident_models import Incident
from .org_models import Organization
from .notifylog_models import NotifyLog
from .sec_models import SecEvent, SecBaseline, SecBanLedger, SecHandle, SecProbeCfg
Base.metadata.create_all(bind=engine)

def _ensure_columns():
    from sqlalchemy import text, inspect as sa_inspect
    wanted = {'hosts': {'hw_info': "VARCHAR(255) DEFAULT ''"}, 'exec_jobs': {'source': "VARCHAR(16) DEFAULT 'manual'", 'approval_source': "VARCHAR(16) DEFAULT 'web'", 'external_ref': "VARCHAR(128) DEFAULT ''", 'webhook_sent_at': 'TIMESTAMP'}, 'notify_channels': {'secret': "VARCHAR(128) DEFAULT ''", 'extra': "TEXT DEFAULT ''"}, 'alert_rules': {'escalate_minutes': 'INTEGER DEFAULT 0', 'escalate_channels': "VARCHAR(255) DEFAULT ''", 'escalate_max': 'INTEGER DEFAULT 2'}, 'alerts': {'escalated_count': 'INTEGER DEFAULT 0', 'last_escalated_at': 'DATETIME', 'suppressed': 'BOOLEAN DEFAULT 0', 'fire_count': 'INTEGER DEFAULT 1', 'last_fire_at': 'DATETIME'}, 'discovery_scans': {'org_id': 'INTEGER DEFAULT 1'}, 'script_items': {'org_id': 'INTEGER DEFAULT 1'}, 'llm_usage': {'org_id': 'INTEGER DEFAULT 0'}, 'orgs': {'token_quota_month': 'INTEGER DEFAULT 0'}}
    insp = sa_inspect(engine)
    existing_tables = set(insp.get_table_names())
    with engine.begin() as conn:
        for table, cols in wanted.items():
            if table not in existing_tables:
                continue
            existing = {c['name'] for c in insp.get_columns(table)}
            for col, ddl in cols.items():
                if col not in existing:
                    try:
                        conn.execute(text(f'ALTER TABLE {table} ADD COLUMN {col} {ddl}'))
                    except Exception:
                        pass

def _sqlite_tuning():
    """已移至 db.py（PRAGMA 监听必须在引擎创建时注册，早于任何建表/查询）"""
    return
_ensure_columns()

def _ensure_column_widths():
    from sqlalchemy import text, inspect as sa_inspect
    widen = {'hosts': {'os_name': 128}}
    if engine.dialect.name != 'postgresql':
        return
    insp = sa_inspect(engine)
    for table, cols in widen.items():
        if not insp.has_table(table):
            continue
        for c in insp.get_columns(table):
            target = cols.get(c['name'])
            cur = getattr(c['type'], 'length', None)
            if target and cur is not None and (cur < target):
                try:
                    with engine.begin() as conn:
                        conn.execute(text(f"ALTER TABLE {table} ALTER COLUMN {c['name']} TYPE VARCHAR({target})"))
                except Exception as e:
                    logger.warning('列宽迁移失败 %s.%s: %s', table, c['name'], e)
_ensure_column_widths()
from .org_models import ensure_default_org as _ensure_org
from .db import SessionLocal as _SL0
_db0 = _SL0()
try:
    _ensure_org(_db0)
finally:
    _db0.close()
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, title=APP_NAME, version=VERSION, description='AI 原生运维平台：对话式运维 + 监控报警 + WAF')
app.add_middleware(CORSMiddleware, allow_origins=[], allow_credentials=False, allow_methods=['*'], allow_headers=['*'])
from .routers.gateway_account import router as _account
app.include_router(_account)
from .enterprise.license.editions import register as _mount
_mount(app, auth)
_mount(app, users)
_mount(app, hosts)
_mount(app, exec)
_mount(app, audit)
_mount(app, ai)
_mount(app, term)
_mount(app, settings)
_mount(app, monitor)
_mount(app, waf)
_mount(app, phase4)
_mount(app, kb)
_mount(app, fileman)
_mount(app, logwatch)
_mount(app, backup)
_mount(app, dashboard)
_mount(app, duty)
_mount(app, scripts)
_mount(app, retention)
_mount(app, incidents)
app.include_router(orgs.quota_router)
_mount(app, orgs)
_mount(app, sec)
from .enterprise import register_routers as _register_enterprise
for _r in _register_enterprise():
    app.include_router(_r)

@app.on_event('startup')
def _startup():
    from .monitor_engine import start_scheduler, get_scheduler
    start_scheduler()
    from .cron_engine import start as start_cron
    start_cron(get_scheduler())
    from .logwatch_engine import start as start_logwatch
    start_logwatch(get_scheduler())
    from .backup_engine import start as start_backup
    start_backup(get_scheduler())
    from .duty_engine import register_jobs as register_duty_jobs
    register_duty_jobs(get_scheduler())
    try:
        from .sec_engine import register_jobs as register_sec_jobs
        register_sec_jobs(get_scheduler())
    except Exception as e:
        logger.warning('安全探针调度注册失败: %s', e)
    try:
        from .retention import register_jobs as register_retention_jobs
        register_retention_jobs(get_scheduler())
    except Exception as e:
        logger.warning('保留清理调度注册失败: %s', e)
    try:
        from .notify_log import register_jobs as register_notifylog_jobs
        register_notifylog_jobs(get_scheduler())
    except Exception as e:
        logger.warning('通知重试调度注册失败: %s', e)

@app.on_event('shutdown')
def _shutdown():
    from .monitor_engine import stop_scheduler
    stop_scheduler()

@app.get('/api/health')
def health():
    from .db import db_dialect
    info = {'status': 'ok', 'app': APP_NAME, 'version': VERSION, 'db': db_dialect()}
    bf = Path(__file__).resolve().parent / 'BUILD_INFO'
    if bf.exists():
        try:
            import json as _json
            info['build'] = _json.loads(bf.read_text(encoding='utf-8'))
        except Exception:
            pass
    return info
from . import community_registration
from .config import DATA_DIR
from .routers.orgs import require_platform_admin
community_registration.register(app, require_platform_admin, DATA_DIR, lambda *args: None)
_DIST = Path(__file__).resolve().parent.parent.parent / 'frontend' / 'dist'
if _DIST.exists():
    app.mount('/', StaticFiles(directory=str(_DIST), html=True), name='web')
