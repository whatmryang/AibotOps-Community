// 只描述商业模块入口。每次渲染按当前权限和版本重新计算，具体操作仍由后端校验。
import {can,isPlatformAdmin} from './auth'
import {featEnabled} from './features'
type Module = {section:string;icon:string;allowed:()=>boolean}
export const commercial:Record<string,Module>={
  topology:{section:'impact',icon:'biz',allowed:()=>featEnabled('biz')},
  relay:{section:'relay',icon:'hosts',allowed:()=>featEnabled('relay_ops')},
  tickets:{section:'service',icon:'jobs',allowed:()=>featEnabled('work_orders')},
  autonomy:{section:'autonomy',icon:'inspection',allowed:()=>featEnabled('inspection')&&featEnabled('remediation')},
  recovery:{section:'recovery',icon:'backup',allowed:()=>isPlatformAdmin()&&can('settings_manage')&&featEnabled('dr_ops')},
  billing:{section:'billing',icon:'orgs',allowed:()=>featEnabled('work_orders')&&isPlatformAdmin()},
  cluster:{section:'cluster',icon:'hosts',allowed:()=>isPlatformAdmin()&&can('settings_manage')&&featEnabled('dr_ops')},
  delivery:{section:'delivery',icon:'report',allowed:()=>featEnabled('work_orders')&&isPlatformAdmin()&&can('settings_manage')},
  net_config:{section:'net_config',icon:'backup',allowed:()=>featEnabled('inspection')},
  incident_ops:{section:'incident_ops',icon:'duty',allowed:()=>featEnabled('inspection')},
  cert_slo:{section:'cert_slo',icon:'service',allowed:()=>featEnabled('service_checks')},
  change_ops:{section:'change_ops',icon:'jobs',allowed:()=>featEnabled('team_jobs')},
  capacity_ops:{section:'capacity_ops',icon:'hosts',allowed:()=>featEnabled('batch_assets')},
  site_ops:{section:'site_ops',icon:'files',allowed:()=>featEnabled('multi_waf')},
  db_backup:{section:'db_backup',icon:'backup',allowed:()=>featEnabled('inspection')},
  container_ops:{section:'container_ops',icon:'hosts',allowed:()=>featEnabled('batch_assets')},
  compliance_ops:{section:'compliance_ops',icon:'vuln',allowed:()=>featEnabled('vuln_fix')},
  runbook_ops:{section:'runbook_ops',icon:'scripts',allowed:()=>featEnabled('team_jobs')},
  db_perf:{section:'db_perf',icon:'inspection',allowed:()=>featEnabled('inspection')},
  middleware_ops:{section:'middleware_ops',icon:'service',allowed:()=>featEnabled('service_checks')},
  access_gov:{section:'access_gov',icon:'vuln',allowed:()=>featEnabled('vuln_fix')},
  log_analytics:{section:'log_analytics',icon:'logwatch',allowed:()=>featEnabled('baseline')},
  sla_accept:{section:'sla_accept',icon:'report',allowed:()=>featEnabled('reports')},
  batch_ops:{section:'batch_ops',icon:'cron',allowed:()=>featEnabled('team_jobs')},
  k8s_ops:{section:'k8s_ops',icon:'hosts',allowed:()=>featEnabled('batch_assets')},
  postmortem_ops:{section:'postmortem_ops',icon:'kb',allowed:()=>featEnabled('inspection')},
  sbom_ops:{section:'sbom_ops',icon:'vuln',allowed:()=>featEnabled('vuln_fix')},
  finops_ops:{section:'finops_ops',icon:'report',allowed:()=>featEnabled('reports')},
  dr_drill_ops:{section:'dr_drill_ops',icon:'backup',allowed:()=>featEnabled('inspection')},
  fim_ops:{section:'fim_ops',icon:'files',allowed:()=>featEnabled('multi_waf')},
  alert_noise_ops:{section:'alert_noise_ops',icon:'duty',allowed:()=>featEnabled('inspection')},
  jit_ops:{section:'jit_ops',icon:'jobs',allowed:()=>featEnabled('team_jobs')},
  config_drift_ops:{section:'config_drift_ops',icon:'scripts',allowed:()=>featEnabled('baseline')},
  audit_chain_ops:{section:'audit_chain_ops',icon:'logwatch',allowed:()=>featEnabled('baseline')},
  cred_rotation_ops:{section:'cred_rotation_ops',icon:'vuln',allowed:()=>featEnabled('vuln_fix')},
}
export function sectionEnabled(key:string){
 return !['community','demo'].includes(import.meta.env.MODE) && !!commercial[key]?.allowed()
}
