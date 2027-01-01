"""WAF 检测引擎：请求检测（评分制）+ IP 黑白名单 + CC 限流 + 事件记录

被 ASGI 代理网关（waf_proxy.py）调用；规则从数据库加载，内存缓存 30 秒。
"""
import ipaddress
import re
import threading
import time
from collections import defaultdict, deque
from datetime import datetime
from .db import SessionLocal
from .waf_models import WafSite, WafRule, WafEvent
from .waf_rules_builtin import BLOCK_SCORE_THRESHOLD
_cache = {'rules': [], 'sites': {}, 'loaded_at': 0}
_CACHE_TTL = 5
_lock = threading.Lock()
_cc_hits = defaultdict(deque)
_cc_bans = {}
_ddos_hits = defaultdict(deque)

def _reload_cache(force=False):
    now = time.time()
    if not force and now - _cache['loaded_at'] < _CACHE_TTL:
        return
    with _lock:
        if not force and now - _cache['loaded_at'] < _CACHE_TTL:
            return
        db = SessionLocal()
        try:
            rules = []
            for r in db.query(WafRule).filter(WafRule.enabled == True).all():
                try:
                    rx = re.compile(r.pattern, re.I) if r.rule_type == 'regex' else None
                except re.error:
                    continue
                rules.append({'id': r.id, 'site_id': r.site_id, 'name': r.name, 'type': r.rule_type, 'target': r.target, 'rx': rx, 'pattern': r.pattern, 'action': r.action, 'score': r.score, 'severity': r.severity, 'category': getattr(r, 'category', 'advanced') or 'advanced'})
            sites = {}
            for s in db.query(WafSite).filter(WafSite.enabled == True).all():
                sites[s.domain.lower()] = {'id': s.id, 'upstream': s.upstream, 'mode': s.mode, 'cc_enabled': s.cc_enabled, 'cc_limit': s.cc_limit, 'cc_ban_seconds': s.cc_ban_seconds, 'ddos_enabled': s.ddos_enabled, 'ddos_rps': s.ddos_rps, 'ddos_ban_seconds': s.ddos_ban_seconds}
            _cache['rules'] = rules
            _cache['sites'] = sites
            _cache['loaded_at'] = now
        finally:
            db.close()

def invalidate_cache():
    _cache['loaded_at'] = 0
    _reload_cache(force=True)

def get_site(host_header: str):
    """按 Host 头找站点配置（含端口剥离）；命中后把端口写进 site 副本供名单匹配"""
    _reload_cache()
    h = (host_header or '').lower().split(',')[0].strip()
    site = _cache['sites'].get(h)
    port = h.split(':')[-1] if ':' in h else ''
    if not site:
        site = _cache['sites'].get(h.split(':')[0])
    if site:
        site = dict(site)
        site['port'] = port
    return site

def _ip_in(pattern: str, ip: str, port: str='') -> bool:
    """IP 名单匹配，支持 端口限定 语法：
    - "1.2.3.4" / "10.0.0.0/8"        → 匹配任意端口
    - "1.2.3.4:80" / "10.0.0.0/8:443" → 仅当请求端口一致才命中
    """
    pat = (pattern or '').strip()
    if not pat:
        return False
    pat_port = ''
    if ':' in pat and (not pat.startswith('[')):
        pat, _, pat_port = pat.rpartition(':')
    try:
        if '/' in pat:
            hit = ipaddress.ip_address(ip) in ipaddress.ip_network(pat, strict=False)
        else:
            hit = ip == pat.strip()
    except ValueError:
        return False
    if hit and pat_port and port and (pat_port != port):
        return False
    return hit

def check_request(site_id: int, client_ip: str, method: str, uri: str, query: str, headers: dict, body: bytes, port: str='') -> dict:
    """检测一个请求。返回 {verdict: pass|log|block, score, hits:[...], cc_banned: bool}"""
    _reload_cache()
    result = {'verdict': 'pass', 'score': 0, 'hits': [], 'cc_banned': False}
    ban_until = _cc_bans.get(client_ip, 0)
    if ban_until > time.time():
        result.update(verdict='block', cc_banned=True, hits=[{'rule': {'id': 0, 'name': 'CC-ban', 'type': 'cc', 'category': 'cc'}, 'matched': f'banned {int(ban_until - time.time())}s'}])
        return result
    ua = headers.get('user-agent', '')
    import urllib.parse
    uri_d = urllib.parse.unquote(uri)
    query_d = urllib.parse.unquote(query)
    body_raw = (body or b'')[:65536].decode('utf-8', 'replace')
    body_d = urllib.parse.unquote(body_raw)
    haystack = {'uri': uri_d, 'args': query_d, 'body': body_d, 'ua': ua, 'headers': '\n'.join((f'{k}: {v}' for k, v in headers.items())), 'auto': f'{uri_d}\n{query_d}\n{ua}\n{body_d}'}
    for rule in _cache['rules']:
        if rule['site_id'] not in (0, site_id):
            continue
        if rule['type'] == 'ip_white' and _ip_in(rule['pattern'], client_ip, port):
            return {'verdict': 'pass', 'score': 0, 'hits': [], 'cc_banned': False, 'whitelisted': True}
        if rule['type'] == 'ip_black' and _ip_in(rule['pattern'], client_ip, port):
            result.update(verdict='block', score=100, hits=[{'rule': rule, 'matched': client_ip}])
            return result
        if rule['type'] == 'ua_block' and rule['pattern'].lower() in ua.lower():
            result['score'] += rule['score']
            result['hits'].append({'rule': rule, 'matched': ua[:100]})
            continue
        if rule['type'] == 'regex' and rule['rx']:
            text = haystack.get(rule['target'], haystack['auto'])
            m = rule['rx'].search(text)
            if m:
                result['score'] += rule['score']
                result['hits'].append({'rule': rule, 'matched': m.group(0)[:120]})
    if result['score'] >= BLOCK_SCORE_THRESHOLD:
        result['verdict'] = 'block'
    elif result['hits']:
        result['verdict'] = 'log'
    return result

def cc_check(site_cfg: dict, client_ip: str) -> str:
    """CC 限流（每分钟窗口）+ DDOS 洪水（每秒窗口）
    返回 ""=未超限，"cc"=CC超限已封禁，"ddos"=DDOS超限已封禁"""
    now = time.time()
    if site_cfg.get('ddos_enabled'):
        rps = site_cfg.get('ddos_rps', 15)
        dq = _ddos_hits[client_ip]
        while dq and now - dq[0] > 1:
            dq.popleft()
        dq.append(now)
        if len(dq) > rps:
            _cc_bans[client_ip] = now + site_cfg.get('ddos_ban_seconds', 300)
            return 'ddos'
    if not site_cfg.get('cc_enabled'):
        return ''
    dq = _cc_hits[client_ip]
    while dq and now - dq[0] > 60:
        dq.popleft()
    dq.append(now)
    if len(dq) > site_cfg.get('cc_limit', 120):
        _cc_bans[client_ip] = now + site_cfg.get('cc_ban_seconds', 600)
        return 'cc'
    return ''

def clear_rate_state(ip: str=''):
    """清空限流/封禁内存状态（测试或手动解封用）。ip 空=全清"""
    if ip:
        _cc_hits.pop(ip, None)
        _ddos_hits.pop(ip, None)
        _cc_bans.pop(ip, None)
    else:
        _cc_hits.clear()
        _ddos_hits.clear()
        _cc_bans.clear()

def record_event(site_id: int, client_ip: str, method: str, uri: str, ua: str, verdict: dict, mode: str):
    """把检测命中写入事件表（异步性由调用方保证轻量）"""
    if not verdict['hits']:
        return
    db = SessionLocal()
    try:
        from .waf_models import WafSite
        site = db.get(WafSite, site_id) if site_id else None
        for h in verdict['hits'][:3]:
            r = h['rule']
            db.add(WafEvent(org_id=site.org_id if site else 1, site_id=site_id, ts=datetime.utcnow(), client_ip=client_ip[:45], method=method[:8], uri=uri[:500], ua=ua[:250], rule_id=r.get('id', 0), rule_name=r.get('name', '')[:120], rule_type=r.get('type', '')[:16], rule_category=(r.get('category', '') or '')[:16], matched=h['matched'][:500], action='cc_banned' if verdict.get('cc_banned') else 'blocked' if mode == 'block' and verdict['verdict'] == 'block' else 'logged', score=verdict['score']))
        db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()
