import re, ipaddress

def _valid_ipv4(ip: str) -> bool:
    """严格 IPv4 校验后才允许拼进 shell/netsh（防注入）；IPv6 暂不支持封禁。"""
    if not re.fullmatch('\\d{1,3}(?:\\.\\d{1,3}){3}', ip or ''):
        return False
    try:
        ipaddress.IPv4Address(ip)
        return True
    except ValueError:
        return False
