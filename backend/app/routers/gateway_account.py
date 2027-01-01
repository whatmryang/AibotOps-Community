"""Explicit operator-initiated requests only. The gateway owns the account and ledger."""
import re
from decimal import Decimal
from datetime import datetime
import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session
from .. import llm_config
from ..models import AuditLog
from ..db import get_db
from .settings import _platform, _check_disk, _version
from .orgs import user_org_id
BASE = 'https://www.cnaibot.com/api/v1'
CONTRACT = 'jyops-wallet-v1'
router = APIRouter(prefix='/api/settings/gateway', tags=['gateway'], dependencies=[Depends(_platform)])

def _endpoint(ep_id, version):
    with llm_config._lock:
        _check_disk()
        if not version or version != _version(llm_config._CFG_FILE):
            raise HTTPException(409, '模型配置已变更，请重新加载。')
        ep = llm_config.get_endpoint(ep_id)
        if not ep or ep.get('base_url', '').rstrip('/') != BASE:
            raise HTTPException(400, '请选择晋元网络官方端点。')
        if ep.get('key_schedule'):
            raise HTTPException(409, '分时密钥对应多个账户，请使用独立的固定密钥端点办理充值。')
        key = (ep.get('api_key') or '').strip()
        if not key or not re.fullmatch('[\\x21-\\x7e]{1,512}', key):
            raise HTTPException(400, '请先保存有效的网关 API Key。')
        return key

def _request(action, key, payload=None):
    try:
        with httpx.Client(timeout=10, follow_redirects=False, trust_env=False) as c:
            with c.stream('GET' if payload is None else 'POST', BASE + '/aibotops/' + action, headers={'Authorization': 'Bearer ' + key, 'Accept': 'application/json'}, json=payload) as r:
                if r.status_code == 401:
                    raise HTTPException(403, '网关未认可此密钥，请检查账户和授权。')
                if r.status_code == 429:
                    raise HTTPException(429, '操作过于频繁，请稍后再试。')
                if r.status_code in (404, 405, 410, 501):
                    raise HTTPException(503, '网关暂未开放账户服务，余额未知。已有模型设置未改变。')
                if r.status_code == 403:
                    raise HTTPException(403, '该账户暂未开放此功能。')
                if r.status_code in (400, 409):
                    raise HTTPException(409, '请刷新账户并核对兑换码，勿重复付款。')
                if r.status_code != 200 or 'application/json' not in r.headers.get('content-type', '').lower():
                    raise ValueError()
                raw = bytearray()
                for chunk in r.iter_bytes():
                    raw.extend(chunk)
                    if len(raw) > 262144:
                        raise ValueError()
                import json
                obj = json.loads(raw)
                if not isinstance(obj, dict) or obj.get('revision') != CONTRACT or obj.get('currency') != 'CNY':
                    raise ValueError()
                if not re.fullmatch('GW-[1-9][0-9]{0,18}', str(obj.get('account', ''))):
                    raise ValueError()
                return obj
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(502, '充值结果未确认，请先刷新流水核对，勿重复付款。' if payload is not None else '无法读取网关账户，余额未知。请稍后重试。') from None

def _cash(value):
    if not isinstance(value, str) or not re.fullmatch('-?\\d{1,14}(?:\\.\\d{1,6})?', value):
        raise ValueError()
    return value

def _seq(value):
    if type(value) != int or value < 1:
        raise ValueError()
    return str(value)

@router.get('/{ep_id}/wallet')
def wallet(ep_id: int, version: str, response: Response):
    response.headers['Cache-Control'] = 'private, no-store'
    data = _request('wallet', _endpoint(ep_id, version))
    try:
        result = dict(account=data['account'], balance=_cash(data['balance']), currency='CNY', unlimited=data.get('unlimited') is True, redeem_enabled=data.get('redeem_enabled') is True and (not data.get('unlimited')), entries=[], rates=[])
        for row in data['entries'][:10]:
            kind = row['kind']
            if kind not in ('register', 'recharge', 'consume', 'refund', 'adjust'):
                kind = 'other'
            ts = datetime.fromisoformat(row['at']).strftime('%Y-%m-%d %H:%M') if row.get('at') else ''
            result['entries'].append(dict(seq=_seq(row['seq']), kind=kind, delta=_cash(row['delta']), balance=_cash(row['balance']), at=ts))
        for row in data['rates'][:300]:
            if not isinstance(row['name'], str) or not 0 < len(row['name']) <= 128:
                raise ValueError()
            vals = {k: _cash(row[k]) for k in ('input', 'output', 'cached', 'minimum')}
            if any((Decimal(v) < 0 for v in vals.values())):
                raise ValueError()
            result['rates'].append(dict(name=row['name'], **vals))
        return result
    except Exception:
        raise HTTPException(502, '账单格式异常，余额未知。') from None

@router.post('/{ep_id}/redeem')
async def redeem(ep_id: int, request: Request, response: Response, me=Depends(_platform), db: Session=Depends(get_db)):
    response.headers['Cache-Control'] = 'private, no-store'
    if request.headers.get('content-type', '').split(';')[0] != 'application/json':
        raise HTTPException(400, '提交格式无效')
    try:
        if int(request.headers.get('content-length', '0')) > 1024:
            raise ValueError()
        body = await request.json()
        if set(body) != set(('account', 'code', 'version', 'confirmed')) or body['confirmed'] is not True:
            raise ValueError()
        if not re.fullmatch('GW-[1-9]\\d{0,18}', body['account']):
            raise ValueError()
        code = body['code'].strip().upper()
        if not re.fullmatch('[A-Z0-9-]{8,32}', code):
            raise ValueError()
    except Exception:
        raise HTTPException(400, '请核对账户和兑换码并确认充值。') from None
    key = _endpoint(ep_id, body['version'])
    from starlette.concurrency import run_in_threadpool
    result = await run_in_threadpool(_request, 'redeem', key, dict(account=body['account'], code=code))
    try:
        if result.get('account') != body['account'] or type(result.get('replayed')) != bool:
            raise ValueError()
        out = dict(account=body['account'], receipt=_seq(result['receipt']), replayed=result['replayed'], amount=_cash(result['amount']))
        if Decimal(out['amount']) <= 0:
            raise ValueError()
    except Exception:
        raise HTTPException(502, '返回的充值凭证异常，请先核对流水。') from None
    db.add(AuditLog(org_id=user_org_id(me), action='gateway.redeem', actor_type='human', user_id=me.username[:64], target='gateway#' + str(ep_id), detail='receipt=' + out['receipt'] + ' replayed=' + str(out['replayed'])))
    try:
        db.commit()
    except Exception:
        db.rollback()
        out['warning'] = '网关已确认，平台审计写入失败，请保留回执并核对流水。'
    return out
