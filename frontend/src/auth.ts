/* 全局认证状态：JWT 存 localStorage，请求自动带 Authorization */
import { reactive } from 'vue'
import { api } from './api'

export interface AuthUser {
  demo_owner?: boolean; id: number; username: string; email: string; is_admin: boolean
  email_verified: boolean; permissions: string[]; balance: number
  source: string; api_key_masked?: string
  role: string; perms: string[]; is_active?: boolean
  org_id?: number; is_platform_admin?: boolean
}

export const auth = reactive({
  token: localStorage.getItem('aibotops_token') || '',
  user: null as AuthUser | null,
  loading: true,
})

/* RBAC 前端权限判断：admin 恒 true；页面/按钮按 perms 显隐（后端仍强校验） */
export function can(perm: string): boolean {
  if (!auth.user) return false
  if (auth.user.is_admin || auth.user.role === 'admin') return true
  return (auth.user.perms || []).includes(perm)
}

/* 平台管理员（默认租户 admin）：跨租户管理入口显隐。老 user 对象缺字段时按 is_admin 兼容 */
export function isPlatformAdmin(): boolean {
  if (!auth.user) return false
  if (auth.user.is_platform_admin !== undefined) return !!auth.user.is_platform_admin
  return !!auth.user.is_admin
}

export function setToken(t: string) {
  auth.token = t
  if (t) localStorage.setItem('aibotops_token', t)
  else localStorage.removeItem('aibotops_token')
}

export function logout() {
  if (import.meta.env.MODE==='demo' && auth.token) void api.post('/api/logout',{}).catch(()=>{})
  setToken('')
  auth.user = null
}

export async function fetchMe(): Promise<boolean> {
  if (!auth.token) { auth.user = null; auth.loading = false; return false }
  try {
    auth.user = await api.get('/api/auth/me')
    return true
  } catch {
    logout()
    return false
  } finally {
    auth.loading = false
  }
}

export async function login(email: string, password: string) {
  if(import.meta.env.MODE==='demo'){
    const r=await api.post('/api/login',{account:email.trim(),secret:password})
    setToken(r.access)
    try{auth.user=await api.get('/api/auth/me')}catch(e){logout();throw e}
    return auth.user
  }
  const r = await api.post('/api/auth/login', { email, password })
  setToken(r.access_token)
  auth.user = r.user
  return r.user
}

export async function register(username: string, email: string, password: string, confirm_password: string) {
  return api.post('/api/auth/register', { username, email, password, confirm_password })
}
