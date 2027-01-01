"""License 管理路由（企业模块）

- GET  /api/license        状态+品牌（登录用户可看，前端启动时拉品牌）
- POST /api/license        激活 license（管理员，body: {license}）
- DELETE /api/license      停用回社区版（管理员）
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from ...deps import get_current_user, require_admin
from ...models import AuditLog
from ...db import get_db
from sqlalchemy.orm import Session
from . import core
from ...routers.orgs import require_platform_admin
from ...models import Host
from sqlalchemy import text
import os, threading, tempfile
_lock = threading.RLock()
router = APIRouter(prefix='/api/license', tags=['enterprise-license'])

@router.get('/brand')
def brand_public():
    """公开品牌接口（登录页也要用，无需鉴权）"""
    return core.get_brand()
from pathlib import Path as _File
import json as _json
EDITIONS_INFO = _json.loads(_File(__file__).with_name('plans.json').read_text('utf-8'))

@router.get('/editions')
def editions_public():
    """公开版本对比数据（登录前可访问，引流页用）。付费矩阵来自 FEATURES 单一数据源。"""
    from . import core as _c
    feats = []
    for k, v in _c.FEATURES.items():
        feats.append({'key': k, 'label': v['label'], 'community': v['community'], 'pro': v['pro'], 'enterprise': v['enterprise']})
    return {**EDITIONS_INFO, 'features': feats}

@router.get('/features', dependencies=[Depends(get_current_user)])
def features_matrix():
    """版本功能矩阵：前端据此过滤导航/显示PRO角标"""
    from ...enterprise import get_features
    return get_features()

@router.get('', dependencies=[Depends(get_current_user)])
def status():
    st = core.get_state()
    return core.get_brand() | {'max_hosts': core.get_constraints()['max_hosts'], 'whitelabelName': (st.get('whitelabel') or {}).get('name', '')}
