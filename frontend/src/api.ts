/* API 封装 */
// embed 构建（WorkBuddy 资源包）时由 vite define 注入生产后端地址；普通构建为空串=同域
declare const __API_BASE__: string
export const API_BASE: string = typeof __API_BASE__ !== 'undefined' ? __API_BASE__ : ''
const BASE = API_BASE

async function req(method: string, path: string, body?: any) {
  if(import.meta.env.MODE==='demo' && method!=='GET' && !['/api/login','/api/logout','/api/community/enroll','/api/community/withdraw'].includes(path))
    throw new Error('公开体验站仅供浏览，请在自己的部署中操作')
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  const tok = localStorage.getItem('aibotops_token')
  if (tok) headers['Authorization'] = 'Bearer ' + tok
  const r = await fetch(BASE + path, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  const data = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(data.detail || `HTTP ${r.status}`)
  return data
}

export const api = {
  get: (p: string) => req('GET', p),
  post: (p: string, b?: any) => req('POST', p, b),
  put: (p: string, b?: any) => req('PUT', p, b),
  del: (p: string) => req('DELETE', p),
}

export interface Host {
  id: number; name: string; ip: string; port: number; os_name: string
  group_name: string; tags: string; auth_type: string; auth_user: string
  status: string; last_check: string | null; created_at: string | null
}

export interface Job {
  rollout?:{batches:{ids:number[],status:string}[],cursor:number,revision:number,auto:boolean,halt:boolean,reason:string,parent?:number,child?:number,child_status:string,undo:string,eligible:number[][],pilot_failed:boolean}
  user_id?:string; approved_at?:string; targets?:{id:number,name:string}[]
  completed?:number; total_hosts?:number; failed?:number; succeeded?:number; failure?:string
  id: number; script: string; host_ids: string; risk_level: string
  status: string; ai_session_id: number | null; approval_note: string
  approver: string; created_at: string; finished_at: string | null
  source?: string
  approval_source?: string   // 审批来源渠道 web|cli|wechat|api
  external_ref?: string      // 外部渠道引用（如微信消息ID）
}

export interface JobDetail {
  job: Job
  results: { started_at?:string; finished_at?:string; host_id: number; host_name: string; host_ip: string; rc: number | null; stdout: string; stderr: string }[]
}

export interface ChatResp {
  session_id: number; reply: string
  trace: { tool: string; args: any; result: any }[]
  job_ids: number[]
}
