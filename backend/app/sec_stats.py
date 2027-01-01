"""安全中心 P3 收尾：防护统计 + 溯源（纯只读聚合，零新采集）。

设计 v1.1 §P3：防护统计大盘三口径分开（monitoring-dashboard-design 技能定式）：
- 攻击命中（被打多少次）：攻击类规则事件计数；磁盘/服务/杀软等健康类单列，不混进攻击数。
- 处置动作（防了多少次）：真实执行成功的封禁/解封数，单位=主机+IP+动作（台账幂等
  保证同主机同IP active 不重复执行；ALREADY 补录非真实动作不计；skipped/失败不计）。
- 存量在封（现在封着多少）：台账 state=active 快照去重（主机+IP），与窗口内新增分开。
攻击源TOP过滤内网/环回/保留/云元数据段（与 sec_response._BUILTIN_NETS 同源）。

溯源 trace：IP/账号 → 事件时间线 + 封禁台账 + 登录史（H8/L8 成功登录事件）+
攻击链五阶段映射（recon/brute/access/persist/impact，映射表在本模块单一事实源）+
ip2region 离线归属地。登录史来自平台已采集的安全事件，不额外登录被管机取证。

全部查询 org 隔离由路由层 _scoped/get_host_scoped 完成，本模块只做聚合。
"""
import ipaddress
from collections import Counter
from datetime import datetime, timedelta
from sqlalchemy import func
from sqlalchemy.orm import Session
from .models import Host
from .sec_models import SecEvent, SecBanLedger
from .sec_response import _BUILTIN_NETS, _valid_ipv4
ATTACK_RULES = {'H6', 'H7', 'H8', 'H4', 'H5', 'H10', 'H11', 'H13', 'H14', 'L3', 'L4', 'L5', 'L6', 'L7', 'L8', 'L9'}
HEALTH_RULES = {'L1', 'L2', 'H12'}
CHAIN_STAGES = [('recon', '侦察探测', {'H10'}), ('brute', '暴力破解', {'H6', 'L6', 'H7', 'L7'}), ('access', '访问获取', {'H8', 'L8', 'H4', 'L4'}), ('persist', '持久化', {'H5', 'H13', 'L9', 'L5'}), ('impact', '破坏灭迹', {'H11', 'H14', 'L3'})]
RULE_STAGE = {r: sid for sid, _, rules in CHAIN_STAGES for r in rules}

def _public_ip(ip: str) -> bool:
    """攻击源TOP过滤：内网/环回/保留/云元数据段剔除（口径与永不封网段同源）。"""
    if not _valid_ipv4(ip):
        return False
    a = ipaddress.ip_address(ip)
    for n in _BUILTIN_NETS:
        if a in ipaddress.ip_network(n):
            return False
    if a.is_multicast or a.is_reserved or a.is_unspecified:
        return False
    return True

def _since(hours: int) -> datetime:
    return datetime.utcnow() - timedelta(hours=hours)

def protection_stats(db: Session, evq, ledgerq, hours: int=24, top_n: int=10) -> dict:
    """防护统计三口径。evq/ledgerq 已由路由层做 org 过滤（传 query 而非 db.query）。

    hours 窗口作用于：攻击命中、处置动作、时间线、TOP；存量在封是全量快照（不受窗口）。
    """
    hours = max(1, min(24 * 30, hours))
    since = _since(hours)
    wq = evq.filter(SecEvent.created_at >= since)
    rows = wq.with_entities(SecEvent.rule, SecEvent.level, SecEvent.fire_count).all()
    atk_events = atk_hits = 0
    atk_red = 0
    health_events = health_hits = 0
    by_rule: Counter = Counter()
    for rule, level, fc in rows:
        fc = fc or 1
        if rule in ATTACK_RULES:
            atk_events += 1
            atk_hits += fc
            if level == 'red':
                atk_red += 1
            by_rule[rule] += fc
        elif rule in HEALTH_RULES:
            health_events += 1
            health_hits += fc
    lw = ledgerq.filter(SecBanLedger.ts >= since)
    ban_new = lw.filter(SecBanLedger.state == 'active', SecBanLedger.source.in_(['auto', 'manual'])).count()
    backfill = lw.filter(SecBanLedger.state == 'active', SecBanLedger.source == 'reconcile').count()
    ban_fail = lw.filter(SecBanLedger.state == 'skipped', SecBanLedger.action != 'whitelist_skip').count()
    wl_skip = lw.filter(SecBanLedger.action == 'whitelist_skip').count()
    lifted = ledgerq.filter(SecBanLedger.state == 'lifted', SecBanLedger.lifted_at >= since).count()
    act_rows = ledgerq.filter(SecBanLedger.state == 'active').with_entities(SecBanLedger.host_id, SecBanLedger.ip).all()
    active_pairs = {(h, ip) for h, ip in act_rows}
    active_ips = {ip for _, ip in act_rows}
    src: Counter = Counter()
    for obj, fc in wq.filter(SecEvent.rule.in_(sorted(ATTACK_RULES))).with_entities(SecEvent.obj, SecEvent.fire_count).all():
        if _public_ip(obj or ''):
            src[obj] += fc or 1
    from . import sec_geo
    top_sources = [{'ip': ip, 'hits': n, 'geo': sec_geo.geo_short(ip), 'active_ban': ip in active_ips} for ip, n in src.most_common(top_n)]
    rule_dist = [{'rule': r, 'hits': n} for r, n in by_rule.most_common()]
    tl = ledgerq.order_by(SecBanLedger.id.desc()).limit(50).all()
    hids = {b.host_id for b in tl}
    hmap = {h.id: h.name for h in db.query(Host).filter(Host.id.in_(hids))} if hids else {}
    timeline = [{'id': b.id, 'host_id': b.host_id, 'host_name': hmap.get(b.host_id, f'host#{b.host_id}'), 'ip': b.ip, 'action': b.action, 'state': b.state, 'source': b.source, 'ts': b.ts.isoformat() if b.ts else None, 'lifted_at': b.lifted_at.isoformat() if b.lifted_at else None} for b in tl]
    return {'window_hours': hours, 'attack': {'events': atk_events, 'hits': atk_hits, 'red_events': atk_red}, 'health': {'events': health_events, 'hits': health_hits}, 'actions': {'ban_new': ban_new, 'backfill': backfill, 'ban_fail': ban_fail, 'whitelist_skip': wl_skip, 'lifted': lifted}, 'active': {'pairs': len(active_pairs), 'ips': len(active_ips)}, 'top_sources': top_sources, 'rule_dist': rule_dist, 'timeline': timeline, 'chain': [{'id': sid, 'name': name, 'rules': sorted(rules), 'hits': sum((by_rule.get(r, 0) for r in rules))} for sid, name, rules in CHAIN_STAGES]}

def trace_target(db: Session, evq, ledgerq, target: str, hours: int=24 * 30, limit: int=100) -> dict:
    """IP/账号档案：事件时间线 + 封禁台账 + 登录史 + 攻击链阶段覆盖 + 归属地。

    匹配口径：事件 obj 全等，或 obj/detail 包含目标串（账号在 detail 里，如 L8/H8）。
    IP 目标额外匹配台账 ip 全等。全部只读。
    """
    target = (target or '').strip()
    if not target or len(target) > 120:
        raise ValueError('溯源目标需为 1~120 字符的 IP/账号/关键词')
    is_ip = _valid_ipv4(target)
    since = _since(max(1, min(24 * 90, hours)))
    like = '%' + target.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
    evs = evq.filter(SecEvent.created_at >= since, (SecEvent.obj == target) | SecEvent.obj.like(like, escape='\\') | SecEvent.detail.like(like, escape='\\')).order_by(SecEvent.id.desc()).limit(min(200, max(1, limit))).all()
    hids = {e.host_id for e in evs}
    hmap = {h.id: h for h in db.query(Host).filter(Host.id.in_(hids))} if hids else {}

    def evrow(e):
        h = hmap.get(e.host_id)
        return {'id': e.id, 'rule': e.rule, 'level': e.level, 'obj': e.obj, 'detail': e.detail[:300], 'status': e.status, 'fire_count': e.fire_count or 1, 'geo': e.geo or '', 'host_id': e.host_id, 'host_name': h.name if h else f'host#{e.host_id}', 'created_at': e.created_at.isoformat() if e.created_at else None, 'last_fire_at': e.last_fire_at.isoformat() if e.last_fire_at else None, 'stage': RULE_STAGE.get(e.rule, '')}
    events = [evrow(e) for e in evs]
    logins = [evrow(e) for e in evs if e.rule in ('H8', 'L8')]
    lq = ledgerq
    if is_ip:
        lq = lq.filter(SecBanLedger.ip == target)
    else:
        eids = [e.id for e in evs]
        lq = lq.filter(SecBanLedger.event_id.in_(eids)) if eids else lq.filter(False)
    bans = lq.order_by(SecBanLedger.id.desc()).limit(200).all()
    bhids = {b.host_id for b in bans}
    if bhids - set(hmap):
        for h in db.query(Host).filter(Host.id.in_(bhids - set(hmap))):
            hmap[h.id] = h
    ban_rows = [{'id': b.id, 'host_id': b.host_id, 'host_name': hmap[b.host_id].name if b.host_id in hmap else f'host#{b.host_id}', 'ip': b.ip, 'action': b.action, 'state': b.state, 'source': b.source, 'event_id': b.event_id, 'note': b.note, 'ts': b.ts.isoformat() if b.ts else None, 'lifted_at': b.lifted_at.isoformat() if b.lifted_at else None, 'lifted_by': b.lifted_by or ''} for b in bans]
    stages_hit = {RULE_STAGE.get(e.rule) for e in evs} - {None, ''}
    involved = hids | bhids
    from . import sec_geo
    return {'target': target, 'is_ip': is_ip, 'geo': sec_geo.geo_short(target) if is_ip else '', 'geo_raw': sec_geo.lookup(target) if is_ip else '', 'window_hours': hours, 'events': events, 'logins': logins, 'bans': ban_rows, 'hosts': [{'id': hid, 'name': hmap[hid].name, 'ip': hmap[hid].ip} for hid in sorted(involved) if hid in hmap], 'chain': [{'id': sid, 'name': name, 'hit': sid in stages_hit, 'rules': sorted(rules)} for sid, name, rules in CHAIN_STAGES], 'active_ban': any((b['state'] == 'active' for b in ban_rows))}
