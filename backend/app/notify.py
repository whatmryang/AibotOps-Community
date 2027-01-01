"""渠道返回的成功只表示服务商已受理，不代表终端已读。错误不携带响应正文或请求地址。"""
import base64
import hashlib
import hmac
import time
import urllib.parse
from contextlib import suppress
import httpx
from .email_util import smtp_config

def _sign_dingtalk(url: str, secret: str) -> str:
    """钉钉机器人加签：timestamp + '
' + secret HMAC-SHA256 后 Base64+URLEncode，拼到 URL"""
    ts = str(round(time.time() * 1000))
    string_to_sign = f'{ts}\n{secret}'
    h = hmac.new(secret.encode('utf-8'), string_to_sign.encode('utf-8'), digestmod=hashlib.sha256).digest()
    sign = urllib.parse.quote_plus(base64.b64encode(h))
    sep = '&' if '?' in url else '?'
    return f'{url}{sep}timestamp={ts}&sign={sign}'

def _sign_feishu(secret: str, ts: int) -> str:
    """飞书自定义机器人加签：HMAC-SHA256(key=timestamp+'
'+secret, data='')"""
    string_to_sign = f'{ts}\n{secret}'
    h = hmac.new(string_to_sign.encode('utf-8'), digestmod=hashlib.sha256).digest()
    return base64.b64encode(h).decode('utf-8')

def _webhook_receipt(kind: str, response) -> tuple:
    if response.status_code != 200:
        return (False, f'Webhook HTTP {response.status_code}')
    try:
        data = response.json()
    except ValueError:
        data = None
    if kind == 'raw':
        if isinstance(data, dict) and data.get('errcode', data.get('code')) not in (0, None, '0'):
            return (False, '通用 Webhook 返回业务错误')
        return (True, '')
    name = {'feishu': '飞书', 'wecom': '企业微信', 'dingtalk': '钉钉'}[kind]
    expected = ('code', 'StatusCode') if kind == 'feishu' else ('errcode',)
    if not isinstance(data, dict) or not any((k in data for k in expected)):
        return (False, f'{name}回执缺少业务状态码')
    for key in ('errcode', 'code', 'StatusCode'):
        if key in data:
            code = data[key]
            if not (type(code) is int and code == 0 or code == '0'):
                return (False, f'{name}未确认受理，请检查机器人权限、签名及限流')
    return (True, '')

def send_webhook(kind_msg_type: str, url: str, title: str, text: str, secret: str='') -> tuple:
    """返回 (ok, err)。msg_type: wecom|dingtalk|feishu|raw；secret: 加签密钥（钉钉/飞书可选）"""
    try:
        if kind_msg_type == 'wecom':
            body = {'msgtype': 'markdown', 'markdown': {'content': f'**{title}**\n{text}'}}
        elif kind_msg_type == 'dingtalk':
            if secret:
                url = _sign_dingtalk(url, secret)
            body = {'msgtype': 'markdown', 'markdown': {'title': title, 'text': f'### {title}\n{text}'}}
        elif kind_msg_type == 'feishu':
            body = {'msg_type': 'text', 'content': {'text': f'{title}\n{text}'}}
            if secret:
                ts = int(time.time())
                body['timestamp'] = str(ts)
                body['sign'] = _sign_feishu(secret, ts)
        elif kind_msg_type == 'raw':
            body = {'title': title, 'text': text}
        else:
            return (False, '未知 Webhook 类型')
        r = httpx.post(url, json=body, timeout=10)
        return _webhook_receipt(kind_msg_type, r)
    except httpx.TimeoutException:
        return (False, 'Webhook 请求超时，受理状态未知')
    except Exception:
        return (False, 'Webhook 请求异常，请检查地址、网络和证书')

def send_email_alert(to_addr: str, title: str, text: str) -> tuple:
    import smtplib
    from email.mime.text import MIMEText
    from email.header import Header
    from email.utils import formataddr
    server = None
    try:
        cfg = smtp_config()
        if not (cfg['smtp_host'] and cfg['smtp_user'] and cfg['smtp_pass']):
            return (False, 'SMTP 未配置')
        html = text.replace('\n', '<br/>')
        msg = MIMEText(f'<div style="font-family:sans-serif;font-size:14px;line-height:1.8;">{html}</div>', 'html', 'utf-8')
        msg['Subject'] = Header(f'【AibotOps 告警】{title}', 'utf-8')
        msg['From'] = formataddr((str(Header('AibotOps', 'utf-8')), cfg['smtp_user']))
        msg['To'] = to_addr
        port = int(cfg['smtp_port'] or 465)
        if port == 465:
            server = smtplib.SMTP_SSL(cfg['smtp_host'], port, timeout=15)
        else:
            server = smtplib.SMTP(cfg['smtp_host'], port, timeout=15)
            server.starttls()
        server.login(cfg['smtp_user'], cfg['smtp_pass'])
        refused = server.sendmail(cfg['smtp_user'], [to_addr], msg.as_string())
        if refused:
            return (False, 'SMTP 收件人被拒绝')
        return (True, '')
    except smtplib.SMTPAuthenticationError:
        return (False, 'SMTP 身份验证失败')
    except smtplib.SMTPRecipientsRefused:
        return (False, 'SMTP 收件人被拒绝')
    except Exception:
        return (False, '邮件发送异常，请检查 SMTP 配置和网络')
    finally:
        if server is not None:
            with suppress(Exception):
                server.quit()
            with suppress(Exception):
                server.close()

def send_sms(provider: str, phones: str, title: str, text: str, extra: dict) -> tuple:
    return (False, '当前版本未提供短信通道')
