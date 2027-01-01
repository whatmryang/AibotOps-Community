"""邮件工具：SMTP 验证码/验证邮件（复用 cnaibot 的腾讯企业邮配置）

SMTP 配置存 data/smtp.json，首次可用导入脚本从 cnaibot 拉取，或界面/环境变量配置。
"""
import json
import os
import smtplib
from email.mime.text import MIMEText
from email.header import Header
from email.utils import formataddr
from .config import DATA_DIR
_SMTP_FILE = DATA_DIR / 'smtp.json'
SITE_NAME = os.getenv('AIBOTOPS_SITE_NAME', 'AibotOps')
VERIFY_BASE = os.getenv('AIBOTOPS_VERIFY_BASE', 'http://127.0.0.1:8000')

def smtp_config() -> dict:
    cfg = {'smtp_host': os.getenv('AIBOTOPS_SMTP_HOST', ''), 'smtp_port': int(os.getenv('AIBOTOPS_SMTP_PORT', '465')), 'smtp_user': os.getenv('AIBOTOPS_SMTP_USER', ''), 'smtp_pass': os.getenv('AIBOTOPS_SMTP_PASS', ''), 'smtp_from_name': os.getenv('AIBOTOPS_SMTP_FROM', SITE_NAME)}
    if _SMTP_FILE.exists():
        try:
            saved = json.loads(_SMTP_FILE.read_text(encoding='utf-8'))
            for k in cfg:
                if not cfg[k] and saved.get(k):
                    cfg[k] = saved[k]
        except Exception:
            pass
    return cfg

def save_smtp_config(patch: dict):
    cfg = smtp_config()
    for k in ('smtp_host', 'smtp_port', 'smtp_user', 'smtp_pass', 'smtp_from_name'):
        if k in patch and patch[k] not in (None, ''):
            cfg[k] = patch[k]
    _SMTP_FILE.parent.mkdir(exist_ok=True)
    _SMTP_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding='utf-8')
    return cfg

def _verify_html(username: str, token: str) -> str:
    link = VERIFY_BASE + '/#/verify?token=' + token
    tmpl = '<div style="font-family:-apple-system,\'Microsoft YaHei\',sans-serif;max-width:600px;margin:0 auto;padding:24px;">\n<h2 style="color:#22d3ee;">欢迎使用 __SITE__</h2>\n<p style="font-size:14px;color:#24292f;line-height:1.8;">__USER__，您好！</p>\n<p style="font-size:14px;color:#24292f;line-height:1.8;">您正在注册 __SITE__ AI 运维平台账号。请点击下方按钮验证邮箱：</p>\n<p style="text-align:center;margin:32px 0;">\n<a href="__LINK__" style="background:#0e7490;color:#fff;padding:14px 36px;border-radius:8px;text-decoration:none;font-size:16px;font-weight:600;">验证邮箱</a></p>\n<p style="font-size:12px;color:#8b949e;">验证令牌（如按钮无效）：<b>__TOKEN__</b></p>\n<p style="font-size:12px;color:#8b949e;">链接 24 小时内有效。若非本人操作请忽略此邮件。</p>\n</div>'
    return tmpl.replace('__SITE__', SITE_NAME).replace('__USER__', username).replace('__LINK__', link).replace('__TOKEN__', token)

def send_verify_email(username: str, email: str, token: str) -> tuple:
    """返回 (ok, error_msg)"""
    cfg = smtp_config()
    if not (cfg['smtp_host'] and cfg['smtp_user'] and cfg['smtp_pass']):
        return (False, 'SMTP 未配置（请在 data/smtp.json 或系统设置中填写）')
    try:
        subject = f'【{SITE_NAME}】邮箱验证 / Verify your email'
        msg = MIMEText(_verify_html(username, token), 'html', 'utf-8')
        msg['Subject'] = Header(subject, 'utf-8')
        msg['From'] = formataddr((str(Header(cfg['smtp_from_name'] or SITE_NAME, 'utf-8')), cfg['smtp_user']))
        msg['To'] = email
        port = int(cfg['smtp_port'] or 465)
        if port == 465:
            server = smtplib.SMTP_SSL(cfg['smtp_host'], port, timeout=15)
        else:
            server = smtplib.SMTP(cfg['smtp_host'], port, timeout=15)
            server.starttls()
        server.login(cfg['smtp_user'], cfg['smtp_pass'])
        server.sendmail(cfg['smtp_user'], [email], msg.as_string())
        server.quit()
        return (True, '')
    except Exception as e:
        return (False, str(e)[:200])

def smtp_ok() -> bool:
    cfg = smtp_config()
    return bool(cfg['smtp_host'] and cfg['smtp_user'] and cfg['smtp_pass'])
