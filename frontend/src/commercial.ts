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
}
export function sectionEnabled(key:string){
 return !['community','demo'].includes(import.meta.env.MODE) && !!commercial[key]?.allowed()
}
