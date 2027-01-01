import { reactive } from 'vue'
import { api } from './api'

type Feature = { label:string; minimum:string; enabled:boolean; limit:number|null }
export const features = reactive({
  edition:'community', license_status:'none', unlocked_by_env:false,
  features:{} as Record<string,Feature>, navigation:{} as Record<string,string>,
  loaded:false, failed:false, max_hosts:null as number|null
})
let seq=0
export function clearFeatures(){
  ++seq
  Object.assign(features,{edition:'community',license_status:'none',features:{},navigation:{},
    unlocked_by_env:false,loaded:false,failed:false,max_hosts:null})
}
export function featEnabled(name:string):boolean {
  return features.loaded && (features.unlocked_by_env || features.features[name]?.enabled===true)
}
export function featLimit(name:string):number|null {
  return features.unlocked_by_env ? null : features.features[name]?.limit ?? null
}
export function requiredTier(page:string){
  if(!features.loaded)return ''
  const feature=features.navigation[page]
  if(!feature || featEnabled(feature))return ''
  return features.features[feature]?.minimum==='enterprise' ? '企业版' : '专业版'
}
export async function fetchFeatures(){
  const n=++seq
  try {
    const r=await api.get('/api/license/features')
    if(n!==seq)return
    if(!r.navigation || !r.features || !r.edition)throw Error('缺少版本能力表')
    Object.assign(features,{edition:r.edition, license_status:r.license_status,
      unlocked_by_env:r.unlocked_by_env===true,features:r.features,navigation:r.navigation,
      max_hosts:r.max_hosts,failed:false,loaded:true})
  } catch {
    if(n!==seq)return
    clearFeatures()
    features.failed=true
  }
}
