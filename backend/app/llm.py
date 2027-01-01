"""LLM 客户端：OpenAI 兼容协议，多端点分级路由（planner/worker 各自独立选端点+模型）

配置优先级：环境变量 > data/llm.json（界面可改） > 默认值
  AIBOTOPS_LLM_BASE_URL / AIBOTOPS_LLM_API_KEY / AIBOTOPS_LLM_MODEL
配置管理见 llm_config.py（v2 多端点结构，旧配置自动迁移）。
chat(tier=...) 决定用哪档：
  planner —— 复杂规划/工具调用（默认）
  worker  —— 简单任务（摘要、告警初诊），成本更低
"""
from . import llm_config as cfgmod

def _is_local_endpoint(base_url: str) -> bool:
    """兼容旧调用点"""
    return cfgmod.is_local_endpoint(base_url)

def llm_config() -> dict:
    return cfgmod.resolve('planner')

def chat(messages: list, tools: list | None=None, timeout: int=120, tier: str='planner', caller: str='', org_id: int=0) -> dict:
    """调用 chat.completions，返回原始 message dict（含 tool_calls）。
    caller 标记调用场景（chat/alert_diag/vuln_report/...），用于 token 用量统计。
    org_id 标记归属租户（0=平台级后台任务），用于配额统计。"""
    import httpx
    cfg = cfgmod.resolve(tier)
    _official = bool(cfgmod.OFFICIAL_API_BASE) and cfgmod.OFFICIAL_API_BASE.rstrip('/') == cfg['base_url'].rstrip('/')
    if not cfg['base_url']:
        raise RuntimeError('未配置模型端点：请到「系统设置 → 模型与路由」添加端点并设置路由')
    if not cfg['api_key'] and (not cfgmod.is_local_endpoint(cfg['base_url'])):
        if _official:
            raise RuntimeError('官方 API 尚未配置 Key：请到 %s 注册获取 API Key，填入「系统设置 → 模型与路由」的官方端点即可使用 AI 功能' % cfgmod.OFFICIAL_SITE)
        raise RuntimeError('端点「%s」未配置 API Key（内网本地模型可不填）' % cfg['ep_name'])
    if not cfg['model']:
        raise RuntimeError('端点「%s」未选择模型：请到「系统设置 → 模型与路由」点『拉模型』后选定一个模型' % cfg['ep_name'])
    body = {'model': cfg['model'], 'messages': messages, 'temperature': cfg['temperature'], 'max_tokens': cfg['max_tokens']}
    if tools:
        body['tools'] = tools
        body['tool_choice'] = 'auto'
    headers = {}
    if cfg['api_key']:
        headers['Authorization'] = 'Bear' + 'er ' + cfg['api_key']
    with httpx.Client(timeout=timeout) as client:
        r = client.post(cfg['base_url'].rstrip('/') + '/chat/completions', headers=headers, json=body)
        if r.status_code != 200:
            _log_usage(tier, caller, cfg, ok=0, org_id=org_id)
            if r.status_code == 402:
                if cfg['base_url'].rstrip('/') == 'https://www.cnaibot.com/api/v1':
                    raise RuntimeError('晋元网关余额不足，请联系平台管理员在系统设置的「AI 服务」中核对余额并兑换充值。')
                raise RuntimeError('当前模型服务商拒绝计费，请联系管理员核对该接口的余额。')
            raise RuntimeError(f'模型服务请求失败（HTTP {r.status_code}），请核对模型、密钥或服务状态。')
        data = r.json()
    _log_usage(tier, caller, cfg, ok=1, usage=data.get('usage') or {}, org_id=org_id)
    return data['choices'][0]['message']

def _log_usage(tier: str, caller: str, cfg: dict, ok: int, usage: dict | None=None, org_id: int=0):
    """token 用量落库（失败不影响主流程）"""
    try:
        from .db import SessionLocal
        from .llm_usage_models import LlmUsage
        u = usage or {}
        db = SessionLocal()
        try:
            db.add(LlmUsage(tier=tier, caller=caller or 'unknown', model=cfg.get('model', ''), ep_name=cfg.get('ep_name', ''), prompt_tokens=int(u.get('prompt_tokens') or 0), completion_tokens=int(u.get('completion_tokens') or 0), total_tokens=int(u.get('total_tokens') or 0), ok=ok, org_id=int(org_id or 0)))
            db.commit()
        finally:
            db.close()
    except Exception:
        pass
