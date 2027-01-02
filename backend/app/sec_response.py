import re, ipaddress

_BUILTIN_NETS = ['127.0.0.0/8', '10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', '169.254.0.0/16', '100.64.0.0/10', '100.100.0.0/16']

def _valid_ipv4(ip: str) -> bool:
    """严格 IPv4 校验后才允许拼进 shell/netsh（防注入）；IPv6 暂不支持封禁。"""
    if not re.fullmatch('\\d{1,3}(?:\\.\\d{1,3}){3}', ip or ''):
        return False
    try:
        ipaddress.IPv4Address(ip)
        return True
    except ValueError:
        return False
