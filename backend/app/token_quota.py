"""AI Token 配额（多租户商业化前置）。

口径与设计：
- 按**北京时间自然月**统计租户 token 用量（与报表/告警统计一致）
- 配额只约束"用户主动发起的 AI 使用"（对话 chat / ask）；平台级后台任务
  （告警初诊/巡检报告/事件根因等，org_id=0）不计入租户配额——避免租户因
  配额耗尽连基础监控诊断都停摆，商业上也合理（配额限主动用量）
- token_quota_month=0 表示不限额
- check_quota 在 AI 入口前置校验；超限抛 QuotaExceeded（路由转 403+升级引导）
"""
from __future__ import annotations
from datetime import datetime, timedelta
from sqlalchemy import func
from .db import SessionLocal
from .llm_usage_models import LlmUsage
from .org_models import Organization, DEFAULT_ORG_ID
USER_INITIATED_CALLERS = {'chat', 'term_ask'}

class QuotaExceeded(Exception):

    def __init__(self, used: int, quota: int, org_name: str=''):
        self.used = used
        self.quota = quota
        self.org_name = org_name
        super().__init__(f'本月 AI Token 配额已用尽（{used:,}/{quota:,}' + (f'，租户「{org_name}」' if org_name else '') + '）。请联系平台管理员提升配额或下月再试。')

def _month_start_utc(now: datetime | None=None) -> datetime:
    """当前北京时间自然月起点 → UTC（北京 1 号 00:00 = 上月末 16:00 UTC）"""
    now = now or datetime.utcnow()
    bj = now + timedelta(hours=8)
    first_bj = bj.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return first_bj - timedelta(hours=8)

def org_usage(db, org_id: int, since: datetime | None=None) -> int:
    """租户本月（或指定起点以来）用户主动发起的 token 总用量"""
    since = since or _month_start_utc()
    q = db.query(func.coalesce(func.sum(LlmUsage.total_tokens), 0)).filter(LlmUsage.org_id == org_id, LlmUsage.ts >= since, LlmUsage.caller.in_(USER_INITIATED_CALLERS))
    return int(q.scalar() or 0)

def get_quota(db, org_id: int) -> int:
    """租户配额（0=不限）；org_id=0 平台级不限额"""
    if not org_id or org_id == 0:
        return 0
    org = db.get(Organization, org_id)
    return int(org.token_quota_month or 0) if org else 0

def check_quota(db, org_id: int) -> dict:
    """校验配额；超限抛 QuotaExceeded。返回用量快照供 UI/日志。"""
    quota = get_quota(db, org_id)
    used = org_usage(db, org_id) if org_id else 0
    snap = {'org_id': org_id, 'quota': quota, 'used': used, 'remaining': quota - used if quota else None, 'unlimited': quota == 0}
    if quota and used >= quota:
        org = db.get(Organization, org_id)
        raise QuotaExceeded(used, quota, org.name if org else '')
    return snap

def quota_status(db, org_id: int) -> dict:
    """只读用量快照（不抛异常），供前端进度条展示"""
    quota = get_quota(db, org_id)
    used = org_usage(db, org_id) if org_id else 0
    pct = round(used * 100 / quota, 1) if quota else 0.0
    return {'org_id': org_id, 'quota': quota, 'used': used, 'remaining': quota - used if quota else None, 'percent': min(pct, 100.0) if quota else 0.0, 'unlimited': quota == 0, 'period_start': _month_start_utc().isoformat()}
