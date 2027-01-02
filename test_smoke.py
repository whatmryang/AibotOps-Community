"""Smoke test for AibotOps Community (R65 / V1.9.0).
Runs safely in an isolated temporary data directory on Windows, macOS, Linux, or Docker.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import os
import secrets
import socket
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def main():
    repo = Path(__file__).resolve().parent
    app_root = repo / 'backend' / 'app'
    if not app_root.is_dir():
        app_root = Path('/app/backend/app')
    sys.path.insert(0, str(app_root.parent))

    # 1. Verify commercial modules & signing keys are physically absent
    assert not list(app_root.rglob('*.key')), 'Found unexpected .key file'
    assert not list(app_root.rglob('*.pem')), 'Found unexpected .pem file'
    assert (app_root / 'routers' / 'users.py').is_file() or (app_root / 'routers' / 'users.pyc').is_file()
    commercial_only = (
        'routers/cluster_ops', 'routers/agent_release', 'routers/recovery_ops',
        'routers/relay_ops', 'routers/discovery', 'routers/deploy',
        'routers/waf_dataplane', 'routers/advanced_ops', 'vuln_scanner',
        'hermes_bridge', 'ai_tools', 'report_pdf', 'relay_exec',
        'routers/net_config', 'routers/incident_ops', 'routers/cert_slo',
        'routers/change_ops', 'routers/capacity_ops', 'routers/site_ops',
        'net_config_engine', 'incident_ops_engine', 'cert_slo_engine',
        'change_ops_engine', 'capacity_ops_engine', 'site_ops_engine',
        'routers/db_backup', 'routers/container_ops', 'routers/compliance_ops',
        'db_backup_engine', 'container_ops_engine', 'compliance_ops_engine',
        'routers/runbook_ops', 'routers/db_perf', 'routers/middleware_ops',
        'runbook_ops_engine', 'db_perf_engine', 'middleware_ops_engine',
        'routers/access_gov', 'routers/log_analytics', 'routers/sla_accept',
        'access_gov_engine', 'log_analytics_engine', 'sla_accept_engine',
        'routers/batch_ops', 'routers/k8s_ops', 'routers/postmortem_ops',
        'batch_ops_engine', 'k8s_ops_engine', 'postmortem_ops_engine',
        'routers/sbom_ops', 'routers/finops_ops', 'routers/dr_drill_ops',
        'sbom_ops_engine', 'finops_ops_engine', 'dr_drill_ops_engine',
        'routers/fim_ops', 'routers/alert_noise_ops', 'routers/jit_ops',
        'fim_ops_engine', 'alert_noise_ops_engine', 'jit_ops_engine',
        'routers/config_drift_ops', 'routers/audit_chain_ops', 'routers/cred_rotation_ops',
        'config_drift_ops_engine', 'audit_chain_ops_engine', 'cred_rotation_ops_engine',
    )
    for mod in commercial_only:
        assert not (app_root / f'{mod}.py').exists() and not (app_root / f'{mod}.pyc').exists(), mod

    with tempfile.TemporaryDirectory(prefix='aibotops-ce-smoke-') as td:
        os.environ['AIBOTOPS_DATA_DIR'] = td
        os.environ.pop('AIBOTOPS_DB', None)

        import uvicorn
        from app.main import app
        from app.db import SessionLocal, engine
        from app.enterprise.license import core
        from app.models import ExecJob, Host
        from app.script_models import ScriptRunLog
        from app.phase4_models import TaskRun
        from app.auth_models import User
        from app.security import create_token

        assert not core._features_unlocked_by_env()
        assert not core.feature_enabled('not_a_feature')

        port = _free_port()
        server = uvicorn.Server(
            uvicorn.Config(app, host='127.0.0.1', port=port, log_level='error', access_log=False)
        )
        t = threading.Thread(target=server.run, daemon=True)
        t.start()
        for _ in range(120):
            if server.started or not t.is_alive():
                break
            time.sleep(0.1)
        assert server.started, 'uvicorn failed to start'

        token = ''
        base_url = f'http://127.0.0.1:{port}'

        def call(url, data=None, expected=(200,), method=None):
            h = {'Content-Type': 'application/json'}
            if token:
                h['Authorization'] = 'Bearer ' + token
            req = urllib.request.Request(
                base_url + url,
                headers=h,
                method=method,
                data=json.dumps(data).encode() if data is not None else None,
            )
            try:
                r = urllib.request.urlopen(req, timeout=5)
            except urllib.error.HTTPError as e:
                r = e
            with r:
                assert r.status in expected, (url, r.status, expected)
                raw = r.read()
                if r.status == 200 and url.startswith('/api/'):
                    return json.loads(raw)
                return raw

        try:
            health = call('/api/health')
            assert health['status'] == 'ok'
            assert health['build']['channel'] == 'community'
            assert health['build']['release'] == 'R65'
            assert health['build']['product_version'] == '1.9.0'

            dist_idx = app_root.parent.parent / 'frontend' / 'dist' / 'index.html'
            if dist_idx.is_file():
                html = call('/').decode('utf-8')
                assert 'AibotOps' in html

            call('/api/hosts', expected=(401,))

            # First registration becomes admin; second registration is locked out (403)
            admin_creds = dict(
                username='smokecheck',
                email='smoke@example.org',
                password=secrets.token_urlsafe(18),
            )
            assert call('/api/auth/register', admin_creds)['is_first']
            call('/api/auth/register', admin_creds, expected=(403,))
            token = call('/api/auth/login', admin_creds)['access_token']
            admin_token = token

            # Feature matrix: community edition, 30-asset cap, 11 commercial entries locked
            ft = call('/api/license/features')
            assert ft['edition'] == 'community' and ft['max_hosts'] == 30 and not ft['unlocked_by_env']
            for feat in 'files duty bigscreen logwatch scripts cron knowledge team_users'.split():
                assert ft['features'][feat]['enabled'], feat
            assert sum(not ft['features'][v]['enabled'] for v in ft['navigation'].values()) == 11

            # Core community GET routes
            for k in (
                'dashboard/overview', 'auth/me', 'license/brand', 'license', 'hosts',
                'monitor/overview', 'duty/rosters', 'logwatch/rules', 'scripts',
                'phase4/cron-tasks', 'kb/items', 'backup/policies', 'orgs/my/quota',
                'waf/stats', 'sec/overview', 'audit/stats',
            ):
                call('/api/' + k)

            call('/api/exec/classify', dict(host_ids=[], script='df -h /'))
            call('/api/exec/jobs', expected=(404, 405))
            call('/api/license/overview', expected=(404, 405))

            # 4-role RBAC users CRUD + optimistic locking + self-disable guard
            assert len(call('/api/users/roles')['roles']) == 4
            user_payload = dict(
                username='opertest',
                email='member@example.invalid',
                role='viewer',
                send_verify=False,
                password=secrets.token_urlsafe(18),
            )
            member = call('/api/users', user_payload)
            uid = member['id']
            assert not any(k in member for k in ('password', 'password_hash', 'api_key', 'verification_token'))

            def actor():
                return next(x for x in call('/api/users?page=1')['items'] if x['id'] == uid)

            account = f'/api/users/{uid}'
            ver = actor()['version']
            call(account, {'role': 'dev', 'expected': ver}, method='PUT')
            assert actor()['role'] == 'dev'
            call(account, {'is_active': False, 'expected': ver}, expected=(409,), method='PUT')
            call(account, {'is_active': False, 'expected': actor()['version']}, method='PUT')
            assert not actor()['is_active']
            call(account, {'is_active': True, 'expected': actor()['version']}, method='PUT')
            assert actor()['is_active']
            mine = call('/api/auth/me')['id']
            call(f'/api/users/{mine}', {'is_active': False}, expected=(400,), method='PUT')

            # Notification channel secret redaction & rule binding optimistic lock
            channel = dict(
                kind='webhook', msg_type='feishu', name='test group',
                target='https://example.invalid/fake',
                extra={'recipient': {'name': 'ops', 'phone': '123456789', 'email': 'person@example.invalid'}},
            )
            cid = call('/api/monitor/channels', channel)['id']
            channels = call('/api/monitor/channels')
            assert any(c['id'] == cid and c['recipient']['name'] == 'ops' for c in channels)
            assert 'example.invalid/fake' not in str(channels)
            channel['target'] = ''
            channel['extra']['recipient']['name'] = 'ops2'
            saved = call(f'/api/monitor/channels/{cid}', channel, method='PUT')
            assert saved['recipient']['name'] == 'ops2'
            rid = call('/api/monitor/rules', dict(name='test threshold', threshold=87.5, ai_diagnose=False))['id']
            binding = f'/api/monitor/rules/{rid}/recipients'
            selection = {'expected': '', 'channel_ids': [cid]}
            changed = call(binding, selection, method='PUT')
            assert changed['channels'] == str(cid) and changed['threshold'] == 87.5
            call(binding, selection, expected=(409,), method='PUT')
            call(f'/api/monitor/channels/{cid}', expected=(409,), method='DELETE')

            # Viewer isolation & script/cron job scoping
            with SessionLocal() as db:
                viewer = User(
                    username='observer', role='viewer', is_admin=False,
                    email='observer@example.org', password_hash='unused',
                    is_active=True, org_id=1,
                )
                db.add(viewer)
                for idx in range(1, 4):
                    db.add(ExecJob(
                        id=idx, org_id=1, script='df -h /', host_ids='1',
                        risk_level='read', user_id='smokecheck', status='pending',
                    ))
                db.add(ScriptRunLog(job_id=1, script_id=7, host_count=1))
                db.add(TaskRun(job_id=2, task_id=8, status='pending_approval'))
                db.commit()
                token = create_token(viewer)['access_token']

            call('/api/exec/jobs/1/approve', {'decision': 'reject'}, expected=(403,))
            call('/api/files/1/mkdir', {}, expected=(403,))
            call('/api/users', expected=(403,))
            call('/api/users', user_payload, expected=(403,))
            call('/api/monitor/rules', dict(name='bad', threshold=2), expected=(403,))
            call(binding, selection, expected=(403,), method='PUT')
            assert 'person@example.invalid' not in str(call('/api/monitor/channels'))
            call('/api/monitor/channels', channel, expected=(403,))

            token = admin_token
            call(binding, dict(expected=str(cid), channel_ids=[]), method='PUT')
            call(f'/api/monitor/channels/{cid}', method='DELETE')
            call(account, dict(expected=actor()['version'], is_active=False), method='PUT')
            call(account + '?expected=' + actor()['version'], method='DELETE')
            for job in ('1', '2'):
                call(f'/api/exec/jobs/{job}')
                call(f'/api/exec/jobs/{job}/approve', {'decision': 'reject'})
            call('/api/exec/jobs/3', expected=(403,))
            call('/api/exec/jobs/3/approve', {'decision': 'reject'}, expected=(403,))

            # 29 existing + 2 concurrent creates must cap strictly at 30 assets
            with SessionLocal() as db:
                assert db.get(ExecJob, 3).status == 'pending'
                for i in range(1, 30):
                    db.add(Host(
                        name=f'qa{i}', ip=f'192.0.2.{i}',
                        auth_user='test', auth_secret_enc='unused', org_id=1,
                    ))
                db.commit()

            barrier = threading.Barrier(2)

            def create_host(idx):
                barrier.wait(timeout=4)
                payload = dict(
                    name=f'qa{idx}', ip=f'192.0.2.{idx}', port=22,
                    asset_type='linux', auth_user='qa', auth_secret=secrets.token_hex(12),
                )
                return isinstance(call('/api/hosts', payload, expected=(200, 403)), dict)

            with ThreadPoolExecutor(max_workers=2) as pool:
                assert sum(pool.map(create_host, (30, 31))) == 1
            with SessionLocal() as db:
                assert db.query(Host).count() == 30

            print('OK community R65 smoke: boundary, auth, 4-role RBAC, notifications, approvals, 30-asset cap')
        finally:
            server.should_exit = True
            t.join(5)
            engine.dispose()


if __name__ == '__main__':
    main()
