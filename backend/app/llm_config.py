"""LLM 模型配置管理 v2：多端点 + 分级路由

data/llm.json 结构：
{
  "endpoints": [                       # 可自定义添加多个模型端点（云端/内网混用）
    {"id": 1, "name": "阿里云百炼", "base_url": "https://...", "api_key": "***", "model": "qwen3.7-plus"},
    {"id": 2, "name": "Ollama本地", "base_url": "http://127.0.0.1:11434/v1", "api_key": "", "model": "qwen3:8b"}
  ],
  "routing": {
    "planner_ep": 1, "planner_model": "qwen3.7-plus",   # 复杂规划/工具调用
    "worker_ep": 1, "worker_model": "qwen3.6-flash",    # 摘要/初诊等轻任务
    "temperature": 0.2, "max_tokens": 4096
  }
}
旧版单端点配置自动迁移（_migrate）。
"""
import json
import os
import re
import threading
import httpx
from .config import DATA_DIR
_CFG_FILE = DATA_DIR / 'llm.json'
_lock = threading.RLock()
OFFICIAL_API_BASE = os.getenv('AIBOTOPS_OFFICIAL_API', '')
OFFICIAL_SITE = os.getenv('AIBOTOPS_OFFICIAL_SITE', '')

def _default_cfg() -> dict:
    if not OFFICIAL_API_BASE:
        return {'endpoints': [], 'routing': {'planner_ep': 0, 'worker_ep': 0, 'planner_model': '', 'worker_model': '', 'temperature': 0.2, 'max_tokens': 4096}}
    return {'endpoints': [{'id': 1, 'name': '晋元网络 · CNAIbot', 'base_url': OFFICIAL_API_BASE, 'api_key': '', 'model': ''}], 'routing': {'planner_ep': 1, 'planner_model': '', 'worker_ep': 1, 'worker_model': '', 'temperature': 0.2, 'max_tokens': 4096}}

def _migrate(saved: dict) -> dict:
    """旧格式（单 base_url + models 档位）→ 新格式（endpoints + routing）"""
    if 'endpoints' in saved:
        cfg = _default_cfg()
        cfg['endpoints'] = saved.get('endpoints') or []
        cfg['routing'].update(saved.get('routing') or {})
        return cfg
    models = saved.get('models') or {}
    base_url = saved.get('base_url', '')
    ep = {'id': 1, 'name': saved.get('provider') or '默认端点', 'base_url': base_url, 'api_key': saved.get('api_key', ''), 'model': models.get('default', '')}
    return {'endpoints': [ep] if base_url else [], 'routing': {'planner_ep': 1 if base_url else 0, 'planner_model': models.get('planner') or ep['model'], 'worker_ep': 1 if base_url else 0, 'worker_model': models.get('worker') or ep['model'], 'temperature': saved.get('temperature', 0.2), 'max_tokens': saved.get('max_tokens', 4096)}}

def _load() -> dict:
    if _CFG_FILE.exists():
        try:
            return _migrate(json.loads(_CFG_FILE.read_text(encoding='utf-8')))
        except Exception:
            pass
    return _default_cfg()

def _atomic_write(path, cfg):
    import tempfile
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix='.llm-', suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf8') as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2, allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

def _save(cfg: dict):
    with _lock:
        _atomic_write(_CFG_FILE, cfg)

def mask_key(k: str) -> str:
    if not k:
        return ''
    return k[:6] + '*' * 8 + k[-4:] if len(k) > 12 else '***'

def _now_bj_minutes() -> int:
    """当前北京时间 → 当日分钟数（0-1439）"""
    from datetime import datetime, timedelta
    bj = datetime.utcnow() + timedelta(hours=8)
    return bj.hour * 60 + bj.minute

def _parse_hhmm(s: str) -> int:
    """'22:00' → 1320；非法返回 -1"""
    import re as _re
    m = _re.fullmatch('([01]?\\d|2[0-3]):([0-5]\\d)', (s or '').strip())
    if not m:
        return -1
    return int(m.group(1)) * 60 + int(m.group(2))

def window_active(win: dict, now_min: int | None=None) -> bool:
    """时间窗命中判定（北京时间，支持跨天如 22:00→08:00）。
    win: {from:"22:00", to:"08:00"}；to==from 视为全天。"""
    f = _parse_hhmm(win.get('from', ''))
    t = _parse_hhmm(win.get('to', ''))
    if f < 0 or t < 0:
        return False
    now_min = _now_bj_minutes() if now_min is None else now_min
    if f == t:
        return True
    if f < t:
        return f <= now_min < t
    return now_min >= f or now_min < t

def pick_api_key(ep: dict, now_min: int | None=None) -> str:
    """按 key_schedule 时间窗选 key；无 schedule 或未命中任何窗口 → 默认 api_key。
    schedule 条目按顺序匹配，首个命中的生效（可配兜底全天窗口）。"""
    sched = ep.get('key_schedule') or []
    if isinstance(sched, list):
        for w in sched:
            if isinstance(w, dict) and w.get('api_key') and window_active(w, now_min):
                return w['api_key']
    return ep.get('api_key', '')

def describe_schedule(ep: dict) -> dict:
    """端点定时Key的脱敏视图 + 当前生效窗口（北京时间）。供前端展示。"""
    sched = ep.get('key_schedule') or []
    now = _now_bj_minutes()
    wins = []
    active_idx = None
    for i, w in enumerate(sched):
        if not isinstance(w, dict):
            continue
        hit = bool(w.get('api_key')) and window_active(w, now)
        if hit and active_idx is None:
            active_idx = len(wins)
        wins.append({'from': w.get('from', ''), 'to': w.get('to', ''), 'label': w.get('label', ''), 'api_key_masked': mask_key(w.get('api_key', ''))})
    active_label = ''
    if active_idx is not None:
        w = wins[active_idx]
        active_label = w['label'] or w['from'] + '-' + w['to']
    return {'scheduled': bool(sched), 'windows': wins, 'active_index': active_idx, 'active_label': active_label, 'now_bj': '%02d:%02d' % (now // 60, now % 60)}

def get_endpoint(ep_id: int) -> dict:
    for ep in _load()['endpoints']:
        if ep['id'] == ep_id:
            return ep
    return {}

def is_local_endpoint(base_url: str) -> bool:
    """内网/本机端点（Ollama/vLLM/Xinference 等本地部署）无需 API Key"""
    m = re.match('https?://([^/:]+)', base_url or '')
    if not m:
        return False
    host = m.group(1).lower()
    return bool(host in ('localhost', '127.0.0.1', '0.0.0.0', '::1', '[::1]') or host.startswith('192.168.') or host.startswith('10.') or re.match('^172\\.(1[6-9]|2\\d|3[01])\\.', host))

def resolve(tier: str='planner') -> dict:
    """按档位解析出 {base_url, api_key, model, ...}。环境变量可整体覆盖（容器化部署用）。
    api_key 按端点 key_schedule 时间窗自动选择（北京时间），未配置时用默认 key。"""
    cfg = _load()
    rt = cfg['routing']
    if tier not in ('planner', 'worker'):
        tier = 'planner'
    ep = get_endpoint(rt.get(f'{tier}_ep') or 0)
    out = {'base_url': ep.get('base_url', ''), 'api_key': pick_api_key(ep), 'model': rt.get(f'{tier}_model') or ep.get('model', ''), 'temperature': rt.get('temperature', 0.2), 'max_tokens': rt.get('max_tokens', 4096), 'ep_name': ep.get('name', '')}
    if os.getenv('AIBOTOPS_LLM_BASE_URL'):
        out['base_url'] = os.environ['AIBOTOPS_LLM_BASE_URL']
    if os.getenv('AIBOTOPS_LLM_API_KEY'):
        out['api_key'] = os.environ['AIBOTOPS_LLM_API_KEY']
    if os.getenv('AIBOTOPS_LLM_MODEL'):
        out['model'] = os.environ['AIBOTOPS_LLM_MODEL']
    return out

def add_endpoint(name: str, base_url: str, api_key: str='', model: str='') -> dict:
    cfg = _load()
    eps = cfg['endpoints']
    new_id = max([e['id'] for e in eps], default=0) + 1
    ep = {'id': new_id, 'name': (name or '').strip()[:64] or f'端点{new_id}', 'base_url': (base_url or '').strip().rstrip('/'), 'api_key': (api_key or '').strip(), 'model': (model or '').strip()}
    eps.append(ep)
    if len(eps) == 1:
        cfg['routing'].update({'planner_ep': new_id, 'planner_model': ep['model'], 'worker_ep': new_id, 'worker_model': ep['model']})
    _save(cfg)
    return ep

def _valid_schedule(sched) -> list:
    """校验并规整 key_schedule：[{from:"HH:MM", to:"HH:MM", api_key:"***", label:""}]"""
    if sched in (None, '', []):
        return []
    if not isinstance(sched, list):
        raise ValueError('key_schedule 必须是数组')
    out = []
    for w in sched:
        if not isinstance(w, dict):
            raise ValueError('时间窗必须是对象 {from,to,api_key}')
        f, t = (str(w.get('from', '')).strip(), str(w.get('to', '')).strip())
        if _parse_hhmm(f) < 0 or _parse_hhmm(t) < 0:
            raise ValueError(f'时间格式错误（需 HH:MM）: {f}→{t}')
        key = str(w.get('api_key', '')).strip()
        if not key:
            raise ValueError('时间窗缺少 api_key')
        out.append({'from': f, 'to': t, 'api_key': key, 'label': str(w.get('label', '')).strip()[:32]})
    return out

def update_endpoint(ep_id: int, patch: dict) -> dict:
    cfg = _load()
    for ep in cfg['endpoints']:
        if ep['id'] == ep_id:
            if patch.get('name'):
                ep['name'] = patch['name'].strip()[:64]
            if patch.get('base_url'):
                ep['base_url'] = patch['base_url'].strip().rstrip('/')
            if patch.get('api_key'):
                ep['api_key'] = patch['api_key'].strip()
            if patch.get('model') is not None:
                ep['model'] = str(patch['model']).strip()
            if 'key_schedule' in patch:
                raw = patch['key_schedule']
                if isinstance(raw, list):
                    old_sched = ep.get('key_schedule') or []
                    for i, w in enumerate(raw):
                        if isinstance(w, dict):
                            k = str(w.get('api_key', '')).strip()
                            if not k or '****' in k:
                                src = w.get('original_index', i)
                                if type(src) != int or not 0 <= src < len(old_sched):
                                    raise ValueError('请填写时间窗密钥')
                                if 'original_index' not in w and len(raw) != len(old_sched):
                                    raise ValueError('时间窗已变更，请刷新后重新编辑')
                                w['api_key'] = old_sched[src].get('api_key', '')
                ep['key_schedule'] = _valid_schedule(raw)
            _save(cfg)
            return ep
    return {}

def delete_endpoint(ep_id: int) -> tuple:
    """使用中的端点需先显式改路由。"""
    cfg = _load()
    eps = cfg['endpoints']
    if not any((e['id'] == ep_id for e in eps)):
        return (False, '端点不存在')
    if len(eps) == 1:
        return (False, '至少保留一个端点（可先添加新端点再删除）')
    if any((cfg['routing'].get(k) == ep_id for k in ('planner_ep', 'worker_ep'))):
        return (False, '端点正在使用，请先调整并保存路由')
    cfg['endpoints'] = [e for e in eps if e['id'] != ep_id]
    _save(cfg)
    return (True, '')

def set_routing(patch: dict) -> dict:
    cfg = _load()
    rt = cfg['routing']
    for k in ('planner_ep', 'worker_ep'):
        if patch.get(k):
            ep_id = int(patch[k])
            if not get_endpoint(ep_id):
                raise ValueError(f'端点 {ep_id} 不存在')
            rt[k] = ep_id
    for k in ('planner_model', 'worker_model'):
        if patch.get(k):
            rt[k] = str(patch[k]).strip()
    if patch.get('temperature') is not None:
        rt['temperature'] = float(patch['temperature'])
    if patch.get('max_tokens') is not None:
        rt['max_tokens'] = int(patch['max_tokens'])
    _save(cfg)
    return rt

def test_connection(endpoint_id: int=0, base_url: str='', api_key: str='', model: str='', timeout: int=30) -> dict:
    """测试端点连通性：给 endpoint_id 测已存端点；否则测表单值（未存盘）。"""
    if endpoint_id:
        ep = get_endpoint(endpoint_id)
        if not ep:
            return {'ok': False, 'error': '端点不存在'}
        base_url, api_key = (ep['base_url'], pick_api_key(ep))
        model = model or ep['model']
    if not base_url:
        return {'ok': False, 'error': 'base_url 必填'}
    if not model:
        return {'ok': False, 'error': 'model 必填（可先拉取模型列表选择）'}
    if not api_key and (not is_local_endpoint(base_url)):
        return {'ok': False, 'error': '未配置 API Key（内网本地模型可不填）'}
    try:
        headers = {'Authorization': 'Bear' + 'er ' + api_key} if api_key else {}
        with httpx.Client(timeout=timeout) as client:
            r = client.post(base_url.rstrip('/') + '/chat/completions', headers=headers, json={'model': model, 'messages': [{'role': 'user', 'content': 'hi'}], 'max_tokens': 8})
        if r.status_code == 200:
            data = r.json()
            return {'ok': True, 'model': data.get('model', model), 'usage': data.get('usage', {})}
        return {'ok': False, 'error': f'HTTP {r.status_code}: {r.text[:200]}'}
    except Exception as e:
        return {'ok': False, 'error': str(e)[:200]}

def list_endpoint_models(endpoint_id: int=0, timeout: int=20) -> list:
    """拉取指定端点的模型列表（OpenAI 兼容 /models；本地端点无 Key 也可查）"""
    ep = get_endpoint(endpoint_id)
    if not ep:
        return []
    if not ep['api_key'] and (not is_local_endpoint(ep['base_url'])):
        return []
    try:
        headers = {'Authorization': 'Bear' + 'er ' + ep['api_key']} if ep['api_key'] else {}
        with httpx.Client(timeout=timeout) as client:
            r = client.get(ep['base_url'].rstrip('/') + '/models', headers=headers)
        if r.status_code == 200:
            return sorted((m['id'] for m in r.json().get('data', [])))
    except Exception:
        pass
    return []
