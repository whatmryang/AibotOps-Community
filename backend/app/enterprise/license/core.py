from .editions import TIERS, apply, MINIMUM, PAGES
COMMUNITY = {'edition': 'community', 'licensee': '', 'max_hosts': TIERS['community'][1], 'expires_at': '', 'support_until': '', 'whitelabel': None, 'license_status': 'none'}

def get_state(force=False):
    return dict(COMMUNITY)

def get_constraints():
    state = get_state()
    return {'max_hosts': state['max_hosts'], 'edition': state['edition']}
FEATURES = apply({'escalation': {'label': '告警升级（超时未确认重复提醒）', 'community': False, 'pro': True, 'enterprise': True}, 'sms_alert': {'label': '短信告警（阿里云/腾讯云）', 'community': False, 'pro': True, 'enterprise': True}, 'report_pdf': {'label': '运维报表 PDF 导出', 'community': False, 'pro': True, 'enterprise': True}, 'term_record': {'label': 'Web终端会话录制与回放', 'community': False, 'pro': True, 'enterprise': True}, 'waf_dataplane': {'label': 'WAF OpenResty 数据面（真实接管流量）', 'community': False, 'pro': True, 'enterprise': True}})

def _features_unlocked_by_env():
    return False

def _edition_for_features() -> str:
    s = get_state()
    return s['edition'] if s.get('license_status') == 'valid' else 'community'

def feature_state(name: str) -> dict:
    """返回 {"enabled": bool, "limit": int|None}；未知功能名不授予权限"""
    f = FEATURES.get(name)
    if not f:
        return {'enabled': False, 'limit': None}
    if _features_unlocked_by_env():
        return {'enabled': True, 'limit': None}
    tier = _edition_for_features()
    v = f.get('enterprise' if tier == 'custom' else tier, False)
    if isinstance(v, bool):
        return {'enabled': v, 'limit': None}
    if isinstance(v, int):
        return {'enabled': True, 'limit': v}
    return {'enabled': bool(v), 'limit': None}

def feature_enabled(name: str) -> bool:
    return feature_state(name)['enabled']

def feature_limit(name: str):
    return feature_state(name)['limit']

def get_features() -> dict:
    """前端消费：当前版本 + 各功能可用性（导航过滤/PRO角标/升级提示）"""
    unlocked = _features_unlocked_by_env()
    return {'edition': _edition_for_features(), 'license_status': get_state().get('license_status', 'none'), 'unlocked_by_env': unlocked, 'navigation': PAGES, 'max_hosts': get_constraints()['max_hosts'], 'features': {k: {'minimum': MINIMUM.get(k, 'pro'), 'label': v['label'], **feature_state(k)} for k, v in FEATURES.items()}}

def get_brand() -> dict:
    """品牌信息：有效白标 license 用自定义，否则默认 AibotOps"""
    s = get_state()
    wl = s.get('whitelabel') if s['license_status'] == 'valid' else None
    return {'name': (wl or {}).get('name') or 'AibotOps', 'tagline': (wl or {}).get('tagline') or 'AI 原生运维平台 · 对话即运维', 'icon': (wl or {}).get('icon') or '◈', 'edition': s['edition'], 'license_status': s['license_status'], 'licensee': s.get('licensee', ''), 'expires_at': s.get('expires_at', ''), 'expiring_days': s.get('expiring_days'), 'support_until': s.get('support_until', ''), 'support_days_left': s.get('support_days_left'), 'support_expired': s.get('support_expired', False)}
