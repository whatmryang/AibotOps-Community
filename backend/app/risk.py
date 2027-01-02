"""命令风险分级引擎（安全模型核心）

三级：
  read   只读级 —— 可配置自动放行
  change 变更级 —— 默认人工审批
  danger 危险级 —— 强制审批+二次确认，且命中硬黑名单直接拒绝（任何人/任何AI不可绕过）

原则：宁可误报升级，不可漏报放行。匹配不上任何规则 → 按 change 处理。
"""
import re
HARD_BLOCK = ['\\brm\\s+(?:(?:-[a-z]*[rf][a-z]*|--(?:recursive|force|no-preserve-root))\\s+)+/(?:\\*|(?=\\s|$|[;|&])|(?:etc|usr|bin|boot|dev|home|lib|opt|proc|root|sbin|sys|var)(?:/|\\*|\\s|$|[;|&]))', '\\brm\\s+(-[a-z]*[rf][a-z]*\\s+)+~', '\\bmkfs(\\.|\\s)', '\\bdd\\s+.*of=/dev/[sh]d', '>\\s*/dev/[sh]d[a-z]', '\\bshutdown\\b|\\breboot\\b|\\bhalt\\b|\\bpoweroff\\b', '\\binit\\s+0\\b|\\binit\\s+6\\b', ':\\(\\)\\s*\\{', '\\bchmod\\s+(-R\\s+)?0?777\\s+/', '\\bchown\\s+(-R\\s+)?.*\\s+/\\s*$', '\\bdrop\\s+(database|table)\\b', '\\btruncate\\s+table\\b', '\\biptables\\s+-F\\b|\\bfirewall-cmd\\s+--remove-service=ssh\\b', '\\buserdel\\b|\\bgroupdel\\b', '\\bsystemctl\\s+(stop|disable)\\s+(sshd|ssh)\\b', '\\bcrontab\\s+-r\\b', '\\bkill\\s+-9\\s+1\\b|\\bkillall\\b.*\\bsystemd\\b', '\\bwipefs\\b|\\bfdisk\\b|\\bparted\\b.*\\brm\\b', '\\bcurl\\b[^|]*\\|\\s*(sudo\\s+)?(ba)?sh', '\\bwget\\b[^|]*\\|\\s*(sudo\\s+)?(ba)?sh', '\\bmv\\s+/\\S+\\s+/dev/null', '\\bhistory\\s+-c\\b.*\\brm\\b.*\\.bash_history', '>\\s*/etc/passwd|>\\s*/etc/shadow']
READ_PREFIXES = ['ls', 'll', 'cat', 'head', 'tail', 'less', 'more', 'file', 'stat', 'wc', 'pwd', 'whoami', 'id', 'hostname', 'uname', 'uptime', 'date', 'df', 'du', 'free', 'top -b', 'htop', 'ps', 'pgrep', 'netstat', 'ss ', 'ip a', 'ip r', 'ping', 'traceroute', 'curl -s', 'wget -q', 'dig', 'nslookup', 'host ', 'systemctl status', 'systemctl list', 'systemctl is-active', 'journalctl', 'dmesg', 'lscpu', 'lsmem', 'lsblk', 'lsof', 'vmstat', 'iostat', 'sar', 'docker ps', 'docker images', 'docker logs', 'docker inspect', 'docker stats', 'kubectl get', 'kubectl describe', 'kubectl logs', 'rpm -q', 'dpkg -l', 'yum list', 'apt list', 'pip list', 'nginx -t', 'nginx -V', 'openssl version', 'ssh -V', 'java -version', 'node -v', 'python -V', 'python3 -V', 'mysql --version', 'grep', 'egrep', 'awk', 'sed -n', 'find', 'locate', 'which', 'whereis', 'env', 'printenv', 'echo', 'test ', '[', 'true', 'false', 'md5sum', 'sha256sum', 'sha1sum', 'cksum', 'getenforce', 'sestatus', 'getfacl', 'crontab -l', 'timedatectl']
CHANGE_PATTERNS = ['\\b(rm|rmdir|unlink)\\b', '\\bmv\\b', '\\bcp\\b', '\\bmkdir\\b', '\\btouch\\b', '\\byum\\b', '\\bdnf\\b', '\\bapt(-get)?\\b', '\\bpip3?\\b', '\\bnpm\\b', '\\bsystemctl\\s+(start|stop|restart|reload|enable|disable)\\b', '\\bservice\\s+\\w+\\s+(start|stop|restart|reload)\\b', '\\bkill\\b', '\\bpkill\\b', '\\bsed\\s+-i\\b', '\\btee\\b', '\\bchmod\\b', '\\bchown\\b', '\\bchgrp\\b', '\\bdocker\\s+(run|rm|rmi|stop|start|restart|pull|build|compose)\\b', '\\bkubectl\\s+(apply|delete|scale|rollout|edit|patch)\\b', '\\bcrontab\\b', '\\buseradd\\b', '\\busermod\\b', '\\bpasswd\\b', '>\\s*/etc/', '>\\s*/var/', '>\\s*/opt/', '>\\s*/home/', '>\\s*/root/', '(?<![0-9&>])>{1,2}\\s*\\S', '\\btee\\b.*\\S', '\\bnginx\\s+-s\\b', '\\bfirewall-cmd\\b', '\\bufw\\b', '\\biptables\\b', '\\bgit\\s+(pull|push|clone|checkout|reset|merge)\\b', '\\btar\\b', '\\bunzip\\b', '\\bgzip\\b']
_block_re = [re.compile(p, re.I) for p in HARD_BLOCK]
_change_re = [re.compile(p, re.I) for p in CHANGE_PATTERNS]

def classify(script: str) -> dict:
    """返回 {risk: read|change|danger, blocked: bool, reason: str, matched: [..]}"""
    script = script.strip()
    if not script:
        return {'risk': 'read', 'blocked': False, 'reason': '', 'matched': []}
    for rx in _block_re:
        m = rx.search(script)
        if m:
            return {'risk': 'danger', 'blocked': True, 'reason': f'命中安全硬拦截规则: {m.group(0)!r}，该命令禁止通过平台执行', 'matched': [m.group(0)]}
    danger_soft = [('\\brm\\s+-[a-z]*r', '递归删除'), ('\\bmysql\\b.*-e', '直接执行 SQL'), ('\\bredis-cli\\b.*flush', 'Redis 清库'), ('\\bkill\\s+-9', '强杀进程'), ('\\bdrop\\s+table\\b|\\bdelete\\s+from\\b.*\\bwhere\\b\\s*1\\s*=\\s*1', '批量删数据'), ('\\bsystemctl\\s+mask\\b', '屏蔽服务')]
    for pat, label in danger_soft:
        m = re.search(pat, script, re.I)
        if m:
            return {'risk': 'danger', 'blocked': False, 'reason': f'危险操作（{label}），需审批+二次确认', 'matched': [m.group(0)]}
    hits = []
    for rx in _change_re:
        m = rx.search(script)
        if m:
            hits.append(m.group(0))
    if hits:
        return {'risk': 'change', 'blocked': False, 'reason': '变更类命令，需人工审批', 'matched': hits[:5]}
    probe = re.sub('\\d*>&\\d+', ' ', script)
    segments = re.split('[|;&]+', probe)
    all_read = True
    for seg in segments:
        seg = seg.strip()
        if not seg:
            continue
        if not any((seg.startswith(p) for p in READ_PREFIXES)):
            all_read = False
            break
    if all_read:
        return {'risk': 'read', 'blocked': False, 'reason': '只读命令', 'matched': []}
    return {'risk': 'change', 'blocked': False, 'reason': '未识别命令，保守按变更级处理', 'matched': []}
