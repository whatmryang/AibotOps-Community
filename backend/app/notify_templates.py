"""通知模板引擎：各类告警/通知消息的标题+正文模板，可在界面自定义

模板变量用 {name} 占位，渲染时 format_map 兜底（缺变量显示 {name} 原样，不崩）。
配置存 data/notify_templates.json（gitignore 已挡），未自定义的 kind 用内置默认。

支持的 kind 与可用变量见 DEFAULT_TEMPLATES 与 SAMPLE_CONTEXT。
"""
import json
import threading
from datetime import datetime
from pathlib import Path
from .config import DATA_DIR
_TPL_FILE = DATA_DIR / 'notify_templates.json'
_lock = threading.Lock()
DEFAULT_TEMPLATES = {'alert': {'label': '监控告警', 'title': '🔴 {rule_name} · {host_name}', 'body': '主机：{host_name}({host_ip})\n告警：{message}\n触发时间：{time}\n{on_duty}\n{diagnosis}'}, 'escalation': {'label': '告警升级提醒', 'title': '🔺 告警升级（第{count}次提醒）：{minutes} 分钟仍未确认', 'body': '告警：{message}\n主机：{host_label}\n触发时间：{fired_at}\n{on_duty}\n请尽快到 AibotOps 确认处理，或检查是否通知渠道遗漏。'}, 'service_down': {'label': '服务异常', 'title': '🔴 服务异常：{service_name}', 'body': '目标：{target}\n详情：{detail}\n时间：{time}'}, 'service_up': {'label': '服务恢复', 'title': '🟢 服务恢复：{service_name}', 'body': '目标：{target}\n详情：{detail}\n时间：{time}'}, 'logwatch': {'label': '日志命中告警', 'title': '{sev_icon} 日志告警：{rule_name} · {host_name}', 'body': '主机：{host_name}({host_ip})\n日志：{log_path}\n命中 {hit_count} 行，样本：\n{sample}\n{ai_text}\n时间：{time}'}, 'baseline': {'label': '智能基线异常', 'title': '🧠 智能基线异常 · {host_name}', 'body': '{message}\n说明：该指标显著偏离主机自身历史习惯（分时基线），未触发固定阈值也值得关注。\n时间：{time}'}, 'config_change': {'label': '配置变更', 'title': '📝 配置变更：{host_name}', 'body': '策略：{policy_name}\n{diff_summary}\n{ai_review}\n时间：{time}'}, 'biz_alert': {'label': '业务指标告警', 'title': '📊 业务告警：{rule_name}', 'body': '{message}\n时间：{time}'}, 'duty_reminder': {'label': '值班交接提醒', 'title': '📅 今日值班提醒 · {date}', 'body': '今日值班：{member_name}{member_phone}\n轮值表：{roster}\n{overridden}{yesterday_summary}\n请及时关注告警群与平台待办。'}, 'sec_event': {'label': '安全中心事件', 'title': '🛡️ [{level}]安全事件 {rule} · {host_name}', 'body': '主机：{host_name}({host_ip})\n规则：{rule}\n对象：{obj}\n详情：{detail}\n触发时间：{time}\n{on_duty}\n{diagnosis}\n请到 AibotOps「安全中心」认领处置（白名单IP永不告警/封禁）。'}, 'incident': {'label': '告警事件根因分析', 'title': '🧨 告警风暴事件：{count} 条告警聚合（{window}分钟）', 'body': '涉及主机：{hosts}\n概要：{summary}\n\n【根因分析】\n{root_cause}\n\n【处置建议】\n{suggestion}'}}
SAMPLE_CONTEXT = {'alert': {'rule_name': 'CPU过高', 'host_name': 'web-01', 'host_ip': '192.168.1.10', 'message': 'cpu_percent=95.2 > 85', 'time': '2026-10-29 10:00:00', 'on_duty': '值班人：张三 13800000001', 'diagnosis': '【AI 初诊】nginx 进程占满 CPU，建议排查慢请求'}, 'escalation': {'count': '1', 'minutes': '30', 'message': '[CPU过高] web-01 cpu=95', 'host_label': 'web-01(192.168.1.10)', 'fired_at': '10-29 09:30', 'on_duty': '值班人：张三 13800000001'}, 'service_down': {'service_name': '官网', 'target': 'https://example.com', 'detail': 'HTTP 502', 'time': '2026-10-29 10:00:00'}, 'service_up': {'service_name': '官网', 'target': 'https://example.com', 'detail': 'HTTP 200', 'time': '2026-10-29 10:05:00'}, 'logwatch': {'sev_icon': '🟠', 'rule_name': 'SSH爆破', 'host_name': 'web-01', 'host_ip': '192.168.1.10', 'log_path': '/var/log/secure', 'hit_count': '12', 'sample': 'Failed password for root from 1.2.3.4', 'ai_text': '【AI 简析】持续爆破，建议装 fail2ban', 'time': '2026-10-29 10:00:00'}, 'baseline': {'host_name': 'web-01', 'message': '[智能基线] web-01 CPU%=42.0 习惯范围 5.0±1.2（偏离 8.1σ）', 'time': '2026-10-29 10:00:00'}, 'config_change': {'host_name': 'web-01', 'policy_name': 'SSH配置备份', 'diff_summary': '修改 1: etc/ssh/sshd_config', 'ai_review': '【AI 审查】PermitRootLogin 被改为 yes，存在风险', 'time': '2026-10-29 10:00:00'}, 'biz_alert': {'rule_name': '订单量跌零', 'message': 'order_count 近10分钟 sum=0.00 < 1', 'time': '2026-10-29 10:00:00'}, 'duty_reminder': {'date': '2026-10-29', 'member_name': '张三', 'member_phone': ' 13800000001', 'roster': '运维一组值班', 'overridden': '', 'yesterday_summary': '昨日告警：3 条（已恢复 2 / 未处理 1）'}, 'sec_event': {'level': '红', 'rule': 'H6', 'host_name': 'win-01', 'host_ip': '192.168.1.20', 'obj': '203.0.113.9', 'detail': '5分钟内登录失败 137 次（4625），疑似RDP爆破', 'time': '2026-12-16 10:00:00', 'on_duty': '值班人：张三 13800000001', 'diagnosis': '【AI 初诊】境外IP集中爆破administrator，建议核查IPSec封禁台账并改RDP端口'}, 'incident': {'count': '5', 'hosts': 'web-01,db-01', 'window': '10', 'summary': 'web-01 CPU 打满引发连锁告警', 'root_cause': 'web-01 nginx 进程占满 CPU（先导），db-01 慢查询为派生症状', 'suggestion': '1. 重启 web-01 nginx\n2. 排查 db-01 慢查询日志\n3. 检查最近发布'}}

class _SafeDict(dict):

    def __missing__(self, key):
        return '{' + key + '}'

def _load_custom() -> dict:
    if not _TPL_FILE.exists():
        return {}
    try:
        with _lock:
            return json.loads(_TPL_FILE.read_text(encoding='utf-8'))
    except Exception:
        return {}

def _save_custom(custom: dict):
    with _lock:
        _TPL_FILE.parent.mkdir(parents=True, exist_ok=True)
        _TPL_FILE.write_text(json.dumps(custom, ensure_ascii=False, indent=2), encoding='utf-8')
        try:
            import os
            os.chmod(_TPL_FILE, 384)
        except OSError:
            pass

def get_templates() -> dict:
    """全部模板（默认与自定义合并），kind -> {label,title,body,customized}"""
    custom = _load_custom()
    out = {}
    for kind, tpl in DEFAULT_TEMPLATES.items():
        c = custom.get(kind) or {}
        out[kind] = {'label': tpl['label'], 'title': c.get('title') or tpl['title'], 'body': c.get('body') or tpl['body'], 'customized': bool(c.get('title') or c.get('body')), 'variables': sorted(set(_vars_of(tpl['title']) + _vars_of(tpl['body'])))}
    return out

def _vars_of(s: str) -> list:
    import re
    return re.findall('\\{(\\w+)\\}', s or '')

def set_template(kind: str, title: str='', body: str='') -> dict:
    """保存自定义模板（空串=恢复该项默认）"""
    if kind not in DEFAULT_TEMPLATES:
        raise KeyError(f'未知模板类型: {kind}')
    custom = _load_custom()
    entry = custom.get(kind) or {}
    if title:
        entry['title'] = title[:300]
    else:
        entry.pop('title', None)
    if body:
        entry['body'] = body[:5000]
    else:
        entry.pop('body', None)
    if entry:
        custom[kind] = entry
    else:
        custom.pop(kind, None)
    _save_custom(custom)
    return get_templates()[kind]

def reset_template(kind: str):
    custom = _load_custom()
    custom.pop(kind, None)
    _save_custom(custom)

def render(kind: str, ctx: dict | None) -> tuple:
    """渲染 (title, text)。kind 未知或异常时回退到 str(ctx) 不崩。"""
    tpl = get_templates().get(kind)
    if not tpl:
        return ('AibotOps 通知', json.dumps(ctx, ensure_ascii=False, default=str)[:500])
    safe = _SafeDict({k: '' if v is None else str(v) for k, v in (ctx or {}).items()})
    safe.setdefault('time', datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    try:
        title = tpl['title'].format_map(safe)[:200]
        body = tpl['body'].format_map(safe)[:4000]
    except Exception:
        title = tpl['title']
        body = str(ctx)[:500]
    body = '\n'.join((l for l in body.splitlines() if l.strip() or True))
    return (title, body)

def render_preview(kind: str, title: str='', body: str='', ctx: dict | None=None) -> dict:
    """用示例数据预览模板效果（保存前所见即所得）"""
    sample = dict(SAMPLE_CONTEXT.get(kind) or {})
    sample.update(ctx or {})
    tpl_title = title or DEFAULT_TEMPLATES.get(kind, {}).get('title', '')
    tpl_body = body or DEFAULT_TEMPLATES.get(kind, {}).get('body', '')
    safe = _SafeDict({k: '' if v is None else str(v) for k, v in sample.items()})
    safe.setdefault('time', datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    try:
        return {'title': tpl_title.format_map(safe), 'body': tpl_body.format_map(safe), 'sample': sample}
    except Exception as e:
        return {'error': f'模板语法错误: {str(e)[:150]}'}
