"""菜单和接口共用同一份分级。平台角色、租户和已签发的合同额度继续由原模块处理。"""
TIERS = {'community': ('社区版', 30), 'pro': ('专业版', 100), 'enterprise': ('企业版', 500), 'custom': ('定制版', None)}
RULES = (('community', 'security_center', '安全中心', 'sec', 'sec'), ('community', 'config_backup', '配置备份', 'backup', 'backup'), ('community', 'duty', '值班排班', 'duty', 'duty'), ('community', 'bigscreen', '监控大屏', 'screen', ''), ('community', 'logwatch', '日志监控', 'logwatch', 'logwatch'), ('pro', 'service_checks', '服务拨测', 'service', 'service cert_slo middleware_ops'), ('pro', 'biz', '业务打点', 'biz', 'biz impact_ops'), ('community', 'scripts', '脚本库', 'scripts', 'scripts'), ('community', 'files', '文件管理', 'files', 'fileman'), ('community', 'cron', '定时任务', 'cron', 'phase4'), ('pro', 'inspection', '一键巡检', 'inspection', 'inspection net_config incident_ops db_backup db_perf postmortem_ops dr_drill_ops alert_noise_ops'), ('pro', 'anomaly', '异常排查', 'anomaly', 'anomaly'), ('community', 'knowledge', '知识库', 'kb', 'kb'), ('pro', 'vuln_fix', '漏洞修复', 'vuln', 'vuln compliance_ops access_gov sbom_ops cred_rotation_ops'), ('pro', 'smart_deploy', '智能发布', 'deploy', 'deploy'), ('pro', 'team_jobs', '任务与审批', 'jobs', 'change_ops runbook_ops batch_ops jit_ops'), ('pro', 'reports', '运维报表', 'report', 'report sla_accept finops_ops'), ('community', 'team_users', '用户与权限', 'users', 'users'), ('pro', 'selfcheck', '平台自检', 'selfcheck', 'selfcheck'), ('pro', 'work_orders', '工单与交付', '', 'advanced_ops customer_ops agent_release commerce_ops delivery'), ('pro', 'dr_ops', '异地灾备', '', 'recovery_ops cluster_ops pair_ops archive_ops'), ('pro', 'relay_ops', '跨网络运维', '', 'relay_ops'), ('pro', 'ai_tools', 'AI 工具调用', '', ''), ('pro', 'multi_waf', '多站点 WAF', '', 'site_ops fim_ops'), ('pro', 'advanced_channels', '邮件与通用 Webhook', '', ''), ('pro', 'response', '主机入侵响应', '', ''), ('pro', 'batch_assets', '资产批量导入导出', '', 'capacity_ops container_ops k8s_ops'), ('pro', 'baseline', '智能基线', '', 'baseline log_analytics config_drift_ops audit_chain_ops'), ('pro', 'remediation', '自动化处置', '', 'remediation'), ('enterprise', 'asset_discovery', '资产发现', 'discovery', 'discovery'), ('enterprise', 'multitenant', '多租户隔离', 'orgs', 'orgs'))
PAGES = {page: feature for _, feature, _, page, _ in RULES if page}
ROUTERS = {mod: feature for _, feature, _, _, modules in RULES for mod in modules.split()}
MINIMUM = {key: tier for tier, key, *_ in RULES}

def apply(matrix):
    for tier, key, label, *_ in RULES:
        matrix[key] = dict(label=label, community=tier == 'community', pro=tier != 'enterprise', enterprise=True)
    return matrix

def register(app, module, router=None):
    from fastapi import Depends
    from ...deps import require_feature
    feature = ROUTERS.get(module.__name__.rsplit('.', 1)[-1])
    app.include_router(router if router is not None else module.router, dependencies=[Depends(require_feature(feature))] if feature else [])
