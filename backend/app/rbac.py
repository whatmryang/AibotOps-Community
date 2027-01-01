"""RBAC 角色权限模型

四角色：admin（管理员）/ operator（运维）/ dev（开发）/ viewer（只读）
角色 → 权限点集合（内置映射，admin 恒有全部权限）。
User.role 列存角色名；is_admin 保留兼容（is_admin=True 等价 admin 角色）。
"""
ROLES = ('admin', 'operator', 'dev', 'viewer')
PERMS = ('asset_manage', 'exec_submit', 'exec_approve', 'file_write', 'term_open', 'monitor_manage', 'waf_manage', 'cron_manage', 'vuln_manage', 'report_manage', 'service_manage', 'kb_write', 'user_manage', 'settings_manage')
ROLE_PERMS = {'admin': set(PERMS), 'operator': {'asset_manage', 'exec_submit', 'exec_approve', 'file_write', 'term_open', 'monitor_manage', 'waf_manage', 'cron_manage', 'vuln_manage', 'report_manage', 'service_manage', 'kb_write'}, 'dev': {'exec_submit', 'file_write', 'term_open', 'kb_write'}, 'viewer': set()}
ROLE_LABELS = {'admin': '管理员', 'operator': '运维', 'dev': '开发', 'viewer': '只读'}

def effective_role(user) -> str:
    """用户有效角色（is_admin 兼容优先）"""
    if getattr(user, 'is_admin', False):
        return 'admin'
    r = getattr(user, 'role', '') or 'viewer'
    return r if r in ROLES else 'viewer'

def role_perms(user) -> set:
    return ROLE_PERMS.get(effective_role(user), set())

def has_perm(user, perm: str) -> bool:
    if effective_role(user) == 'admin':
        return True
    return perm in role_perms(user)
