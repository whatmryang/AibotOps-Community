"""WAF 内置规则集（自研正则，参考 OWASP CRS 检测思路重写，不复制其规则文件）

规则分类：
- basic    基础规则：高置信度、误报少的核心攻击特征（SQLi/XSS/命令注入/LFI）
- advanced 高级规则：启发式/易误报的特征（扫描器UA、探测路径、编码绕过、反序列化、SSRF）

每条：(name, rule_type, target, pattern, score, severity, category)
target: uri | args | body | headers | ua | auto
"""
SQLI = [('SQLi-union-select', 'union\\s+(all\\s+)?select\\b', 12), ('SQLi-or-1eq1', '(\\bor\\b|\\band\\b)\\s+[\\w\'\\"]+\\s*(=|<>|!=)\\s*[\\w\'\\"]+', 8), ('SQLi-comment', '(/\\*|\\*/|--\\s|#\\s)', 3), ('SQLi-keyword', '\\b(select|insert|update|delete|drop|truncate|alter|create)\\b.+\\b(from|into|table|database)\\b', 10), ('SQLi-sleep', '\\b(sleep|benchmark|pg_sleep|waitfor\\s+delay)\\b\\s*\\(', 12), ('SQLi-info-schema', 'information_schema\\.\\w+', 12), ('SQLi-hex', '0x[0-9a-f]{8,}', 6), ('SQLi-concat', '\\bconcat(_ws)?\\s*\\(.+,\\s*0x', 8)]
XSS = [('XSS-script-tag', '<\\s*script\\b[^>]*>', 14), ('XSS-on-event', '\\bon(load|error|click|mouseover|focus|submit|error)\\s*=', 10), ('XSS-javascript-uri', 'javascript\\s*:', 12), ('XSS-iframe', '<\\s*(iframe|object|embed|svg|img)\\b[^>]*\\bon\\w+\\s*=', 12), ('XSS-data-uri', 'data\\s*:\\s*text/html', 10), ('XSS-alert', '\\b(alert|confirm|prompt)\\s*\\(\\s*[\'\\"]', 6)]
CMDI = [('CMD-pipe', '[;|`]\\s*(cat|ls|id|whoami|uname|pwd|wget|curl|nc|bash|sh|python|perl)\\b', 14), ('CMD-subst', '\\$\\(|`[^`]+`', 8), ('CMD-redirect', '[<>]\\s*/(etc|tmp|var|proc)/', 12), ('CMD-reverse-shell', '(bash\\s+-i|/dev/tcp/|nc\\s+-e|mkfifo)', 16), ('CMD-etc-passwd', '/etc/(passwd|shadow)', 14), ('CMD-php-eval', '<\\?php|\\bsystem\\s*\\(|\\bexec\\s*\\(|\\beval\\s*\\(', 10)]
LFI = [('LFI-dotdot', '(\\.\\./|\\.\\.\\\\){2,}', 12), ('LFI-php-wrapper', '(php|data|expect|zip|phar)://', 12), ('LFI-null-byte', '%00', 10), ('LFI-sensitive-file', '/(\\.env|\\.git/|wp-config\\.php|web\\.config|\\.htaccess)', 12)]
UA = [('UA-scanner', '(sqlmap|nikto|nmap|masscan|acunetix|nessus|dirbuster|gobuster|wfuzz|zgrab)', 10), ('UA-empty-or-bot', '^(python-requests|curl/|wget/|go-http-client|libwww)', 3)]
PATH = [('Path-admin-probe', '/(phpmyadmin|adminer|wp-admin|wp-login\\.php|\\.aws/|actuator/|solr/admin)', 8), ('Path-shell-upload', '/(shell|cmd|c99|r57|webshell)\\.php', 16)]
ADV = [('Adv-b64-decode', '(atob|base64_decode|from_base64)\\s*\\(', 8, 'auto'), ('Adv-java-deser', '(aced0005|rO0AB)', 14, 'auto'), ('Adv-php-deser', 'O:\\d+:\\"[a-zA-Z_][a-zA-Z0-9_]*\\":\\d+:\\{', 12, 'body'), ('Adv-ssrf-meta', '(169\\.254\\.169\\.254|metadata\\.google|100\\.100\\.100\\.200)', 14, 'auto'), ('Adv-ssrf-internal', '=\\s*(https?|gopher|dict|file)://(127\\.|10\\.|172\\.(1[6-9]|2\\d|3[01])\\.|192\\.168\\.)', 10, 'auto'), ('Adv-upload-ext', '\\.(jsp|jspx|php[3457]?|phtml|asp|aspx|war|cer|asa)\\b', 8, 'auto'), ('Adv-log4shell', '\\$\\{(jndi|lower|upper|env|sys):', 16, 'auto'), ('Adv-ssti', '\\{\\{.*(self|config|request|__class__|subclasses).*\\}\\}', 12, 'auto'), ('Adv-crlf', '(%0d%0a|\\\\r\\\\n)\\s*(set-cookie|location|http/)', 10, 'auto'), ('Adv-xxe', '<!ENTITY\\s+\\w+\\s+SYSTEM', 14, 'body'), ('Adv-sql-blind', '(\\bcast\\s*\\(\\s*chr|\\bconvert\\s*\\(\\s*int|\\bhaving\\b\\s+1\\s*=\\s*1)', 8, 'auto')]

def builtin_rules():
    """返回 (name, rule_type, target, pattern, score, severity, category)"""
    rules = []
    for name, pat, score in SQLI:
        rules.append((name, 'regex', 'auto', pat, score, 'high', 'basic'))
    for name, pat, score in XSS:
        rules.append((name, 'regex', 'auto', pat, score, 'high', 'basic'))
    for name, pat, score in CMDI:
        rules.append((name, 'regex', 'auto', pat, score, 'high', 'basic'))
    for name, pat, score in LFI:
        rules.append((name, 'regex', 'auto', pat, score, 'high', 'basic'))
    for name, pat, score in UA:
        rules.append((name, 'regex', 'ua', pat, score, 'medium', 'advanced'))
    for name, pat, score in PATH:
        rules.append((name, 'regex', 'uri', pat, score, 'medium', 'advanced'))
    for name, pat, score, target in ADV:
        rules.append((name, 'regex', target, pat, score, 'high', 'advanced'))
    return rules
BLOCK_SCORE_THRESHOLD = 10
