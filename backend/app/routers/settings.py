"""系统设置路由：LLM 多端点配置管理（端点 CRUD + 分级路由 + 连通测试）"""
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from ..llm_config import add_endpoint, update_endpoint, delete_endpoint, set_routing, test_connection, list_endpoint_models, mask_key, _load, is_local_endpoint, resolve, describe_schedule
from ..deps import require_admin, get_current_user
from ..db import get_db
from ..models import AuditLog
from .. import llm_config as _llm
from .orgs import is_platform_admin, user_org_id
from pathlib import Path
from sqlalchemy import text
import json

def _platform(me=Depends(get_current_user)):
    if not is_platform_admin(me):
        raise HTTPException(403, '仅平台管理员可访问全局配置')
    return me

def _version(path):
    try:
        s = Path(path).stat()
    except FileNotFoundError:
        return 'initial'
    return f'{s.st_mtime_ns}.{s.st_size}.{s.st_ino}'

def _check_disk():
    try:
        p = _llm._CFG_FILE
        if not p.exists():
            return
        data = json.loads(p.read_text(encoding='utf8'))
        if not isinstance(data, dict) or ('endpoints' not in data and 'base_url' not in data):
            raise ValueError()
        if 'endpoints' in data and (not isinstance(data['endpoints'], list)):
            raise ValueError()
        _llm._migrate(data)
    except Exception:
        raise HTTPException(409, '模型配置异常，已停止写入，请核对原文件')

def _change(db, me, expected, verb, subject, callback):
    with _llm._lock:
        if db.get_bind().dialect.name == 'postgresql':
            db.execute(text('SELECT pg_advisory_xact_lock(87461281)'))
        _check_disk()
        if expected and _version(_llm._CFG_FILE) != expected:
            raise HTTPException(409, '配置已更新，请重新加载后核对')
        db.add(AuditLog(org_id=user_org_id(me), action='settings.' + verb, actor_type='human', user_id=me.username[:64], target=subject, detail='模型配置变更'))
        try:
            db.flush()
            result = callback()
        except ValueError as exc:
            db.rollback()
            raise HTTPException(400, str(exc))
        except OSError:
            db.rollback()
            raise HTTPException(503, '配置文件写入失败，未替换原文件')
        except Exception:
            db.rollback()
            raise
        try:
            db.commit()
        except Exception:
            db.rollback()
            raise HTTPException(503, '配置已写入，审计未确认，请刷新核对')
        return result

def _url(value):
    from urllib.parse import urlsplit
    try:
        p = urlsplit(value.strip())
        if not p.hostname or p.scheme not in ('http', 'https') or p.username is not None or (p.password is not None) or p.query or p.fragment or (not (p.port or p.port is None)):
            raise ValueError()
    except ValueError:
        raise HTTPException(400, '请填写完整 HTTP(S) 端点地址，不含凭据、查询参数或片段')
router = APIRouter(prefix='/api/settings', tags=['settings'], dependencies=[Depends(_platform)])

class EndpointIn(BaseModel):
    name: str = ''
    base_url: str
    api_key: str = ''
    model: str = ''

class EndpointPatch(BaseModel):
    name: Optional[str] = None
    base_url: Optional[str] = None
    api_key: str = ''
    model: Optional[str] = None
    key_schedule: Optional[list] = None

class RoutingIn(BaseModel):
    planner_ep: Optional[int] = None
    planner_model: Optional[str] = None
    worker_ep: Optional[int] = None
    worker_model: Optional[str] = None
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None

class TestIn(BaseModel):
    endpoint_id: int = 0
    base_url: str = ''
    api_key: str = ''
    model: str = ''

def _ep_view(ep: dict) -> dict:
    """端点脱敏视图"""
    return {'id': ep['id'], 'name': ep['name'], 'base_url': ep['base_url'], 'model': ep['model'], 'api_key_masked': mask_key(ep.get('api_key', '')), 'has_key': bool(ep.get('api_key')), 'is_local': is_local_endpoint(ep['base_url']), 'key_schedule': describe_schedule(ep)}

@router.get('/llm')
def get_llm():
    with _llm._lock:
        _check_disk()
        version = _version(_llm._CFG_FILE)
        result = _snapshot()
        if _version(_llm._CFG_FILE) != version:
            raise HTTPException(409, '配置正在更新，请重试')
        return dict(result, version=version)

def _snapshot():
    cfg = _load()
    planner = resolve('planner')
    worker = resolve('worker')
    return {'endpoints': [_ep_view(e) for e in cfg['endpoints']], 'routing': dict(cfg['routing']), 'resolved': {'planner': {'ep_name': planner['ep_name'], 'model': planner['model'], 'base_url': planner['base_url'], 'ready': bool(planner['base_url'] and planner['model'])}, 'worker': {'ep_name': worker['ep_name'], 'model': worker['model'], 'base_url': worker['base_url'], 'ready': bool(worker['base_url'] and worker['model'])}}}

@router.post('/llm/endpoints')
def add_ep(body: EndpointIn, expected: str='', me=Depends(_platform), db: Session=Depends(get_db)):
    _url(body.base_url)
    if not body.base_url.strip():
        raise HTTPException(400, 'base_url 必填')
    if not body.base_url.strip().startswith(('http://', 'https://')):
        raise HTTPException(400, 'base_url 需以 http:// 或 https:// 开头')
    if not body.api_key.strip() and (not is_local_endpoint(body.base_url)):
        from ..llm_config import OFFICIAL_API_BASE
        if OFFICIAL_API_BASE.rstrip('/') != body.base_url.strip().rstrip('/'):
            raise HTTPException(400, '公网端点必须填 API Key（内网本地模型可留空）')
    return _change(db, me, expected, 'endpoint.create', 'endpoint', lambda: _ep_view(add_endpoint(body.name, body.base_url, body.api_key, body.model)))

@router.put('/llm/endpoints/{ep_id}')
def update_ep(ep_id: int, body: EndpointPatch, expected: str='', me=Depends(_platform), db: Session=Depends(get_db)):

    def apply():
        old = _llm.get_endpoint(ep_id)
        if not old:
            raise HTTPException(404, '端点不存在')
        if body.base_url is not None:
            _url(body.base_url)
            if old['base_url'].strip().rstrip('/') != body.base_url.strip().rstrip('/') and (old.get('api_key') or old.get('key_schedule')):
                raise HTTPException(409, '已配置密钥的端点不能直接改地址，请新增端点再切换路由')
        if body.api_key and (not body.api_key.strip()):
            raise HTTPException(400, '密钥不能只包含空格')
        return _ep_view(update_endpoint(ep_id, body.model_dump(exclude_unset=True)))
    return _change(db, me, expected, 'endpoint.update', f'endpoint#{ep_id}', apply)

@router.delete('/llm/endpoints/{ep_id}')
def delete_ep(ep_id: int, expected: str='', me=Depends(_platform), db: Session=Depends(get_db)):

    def apply():
        ok, err = delete_endpoint(ep_id)
        if not ok:
            raise HTTPException(400, err)
        return {'ok': True}
    return _change(db, me, expected, 'endpoint.delete', f'endpoint#{ep_id}', apply)

@router.put('/llm/routing')
def put_routing(body: RoutingIn, expected: str='', me=Depends(_platform), db: Session=Depends(get_db)):
    patch = body.model_dump(exclude_none=True)
    if not patch or any((patch.get(k, 1) <= 0 for k in ('planner_ep', 'worker_ep'))):
        raise HTTPException(400, '请选择有效端点')
    if not 0 <= patch.get('temperature', 1) <= 2 or patch.get('max_tokens', 256) < 256:
        raise HTTPException(400, '温度范围 0 到 2，最大输出至少为 256')
    if any((k in patch and (not patch[k].strip()) for k in ('planner_model', 'worker_model'))):
        raise HTTPException(400, '请填写两个档位使用的模型')
    return _change(db, me, expected, 'routing', 'routing', lambda: set_routing(patch))

@router.post('/llm/test')
def post_test(body: TestIn):
    """连通性测试：endpoint_id 测已存端点；否则测表单值"""
    r = test_connection(endpoint_id=body.endpoint_id, base_url=body.base_url, api_key=body.api_key, model=body.model)
    if not r['ok']:
        raise HTTPException(502, r['error'])
    return r

@router.get('/llm/endpoints/{ep_id}/models')
def ep_models(ep_id: int):
    """拉取指定端点的模型列表（下拉选择用）"""
    models = list_endpoint_models(ep_id)
    if not models:
        raise HTTPException(502, '无法获取模型列表（检查端点配置，或上游不支持 /models 接口——可手动输入模型名）')
    return {'models': models}

@router.get('/llm/usage')
def llm_usage(days: int=7):
    """token 用量统计：按调用场景/档位聚合（成本评估用）"""
    from datetime import datetime, timedelta
    from sqlalchemy import func
    from ..db import SessionLocal
    from ..llm_usage_models import LlmUsage
    since = datetime.utcnow() - timedelta(days=min(days, 90))
    db = SessionLocal()
    try:
        rows = db.query(LlmUsage.caller, LlmUsage.tier, LlmUsage.model, func.count(LlmUsage.id), func.sum(LlmUsage.prompt_tokens), func.sum(LlmUsage.completion_tokens), func.sum(LlmUsage.total_tokens)).filter(LlmUsage.ts >= since, LlmUsage.ok == 1).group_by(LlmUsage.caller, LlmUsage.tier, LlmUsage.model).all()
        by_day = db.query(func.date(LlmUsage.ts), func.sum(LlmUsage.total_tokens), func.count(LlmUsage.id)).filter(LlmUsage.ts >= since, LlmUsage.ok == 1).group_by(func.date(LlmUsage.ts)).order_by(func.date(LlmUsage.ts)).all()
        fails = db.query(func.count(LlmUsage.id)).filter(LlmUsage.ts >= since, LlmUsage.ok == 0).scalar()
    finally:
        db.close()
    return {'days': days, 'by_caller': [{'caller': c, 'tier': t, 'model': m, 'calls': n, 'prompt_tokens': int(pt or 0), 'completion_tokens': int(ct or 0), 'total_tokens': int(tt or 0)} for c, t, m, n, pt, ct, tt in rows], 'by_day': [{'date': str(d), 'total_tokens': int(tt or 0), 'calls': n} for d, tt, n in by_day], 'failed_calls': int(fails or 0)}

@router.get('/enterprise')
def enterprise_meta():
    """企业版模块元数据（菜单/品牌）。社区版返回空。"""
    from ..enterprise import register_frontend
    meta = register_frontend()
    meta.setdefault('menus', [])
    meta['enabled'] = bool(meta['menus'])
    return meta

class ExecWebhookIn(BaseModel):
    keep_url: bool = False
    disable: bool = False
    expected: str = ''
    url: str = ''
    secret: str = ''

@router.get('/exec-webhook')
def get_exec_webhook():
    from ..exec_webhook import load_conf, CONF_PATH
    import os as _os
    version = _version(CONF_PATH)
    conf = load_conf()
    if version != _version(CONF_PATH):
        raise HTTPException(409, '配置正在更新，请重试')
    return {'enabled': bool(conf['url']), 'version': version, 'has_secret': bool(conf['secret']), 'config_source': 'settings' if _os.path.exists(CONF_PATH) else 'env', 'env_keys': ['AIBOTOPS_EXEC_WEBHOOK_URL', 'AIBOTOPS_EXEC_WEBHOOK_SECRET']}

@router.put('/exec-webhook')
def set_exec_webhook(body: ExecWebhookIn, me=Depends(get_current_user), db: Session=Depends(get_db)):
    from ..exec_webhook import load_conf, save_conf, CONF_PATH
    from urllib.parse import urlsplit
    if db.get_bind().dialect.name == 'postgresql':
        db.execute(text('SELECT pg_advisory_xact_lock(87461282)'))
    if body.expected and body.expected != _version(CONF_PATH):
        raise HTTPException(409, '通知设置已变化，请刷新确认')
    conf = load_conf()
    url = conf['url'] if body.keep_url else body.url.strip()
    if body.disable and (url or body.keep_url or (not body.expected)):
        raise HTTPException(400, '请刷新配置并确认关闭')
    if not url and (not body.disable):
        raise HTTPException(400, '接收地址为空，请明确选择是否关闭通知')
    if url and url != conf['url'] and conf['secret'] and (not body.secret.strip()):
        raise HTTPException(400, '更换通知地址时请重新填写共享密钥')
    if url:
        try:
            p = urlsplit(url)
            port = p.port
        except ValueError:
            raise HTTPException(400, '地址不正确')
        if p.scheme not in ('http', 'https') or not p.hostname or p.username is not None or (port == 0):
            raise HTTPException(400, 'webhook url 必须是 http(s):// 完整地址')
    secret = '' if body.disable else body.secret.strip() or conf['secret']
    try:
        save_conf(url, secret)
    except OSError:
        raise HTTPException(503, '通知配置写入失败')
    db.add(AuditLog(action='settings.exec_webhook', actor_type='human', user_id=getattr(me, 'username', '') or 'admin', target='exec_webhook', detail='enabled' if url else 'disabled'))
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(503, '通知配置已写入，审计未确认，请重新读取')
    return {'ok': True, 'enabled': bool(url), 'has_secret': bool(secret)}

@router.post('/exec-webhook/test')
def test_exec_webhook(me=Depends(get_current_user), db: Session=Depends(get_db)):
    """向已配置地址发测试事件（webhook.test），验证连通性与密钥头；同步返回结果"""
    from datetime import datetime
    from ..exec_webhook import load_conf, post_with_retry, mask_url, EVENT_TEST
    conf = load_conf()
    if not conf['url']:
        raise HTTPException(400, '未配置 webhook url（默认关闭）')
    payload = {'event': EVENT_TEST, 'job_id': 0, 'host_ids': [], 'host_names': [], 'risk': 'read', 'script': '', 'created_at': datetime.utcnow().isoformat(), 'approval_note': '连通性测试（AibotOps 设置页发起）'}
    ok, err, attempts = post_with_retry(conf['url'], conf['secret'], payload)
    db.add(AuditLog(action='settings.exec_webhook_test', actor_type='human', user_id=getattr(me, 'username', '') or 'admin', target='exec_webhook', detail=f'success={ok} attempts={attempts}'))
    db.commit()
    return {'ok': ok, 'error': '' if ok else '通知投递失败，请检查接收端', 'attempts': attempts}
