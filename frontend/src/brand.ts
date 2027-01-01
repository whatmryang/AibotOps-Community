// 品牌/License 状态：启动时拉 /api/license/brand（公开接口），白标 license 生效时全站换品牌
import { reactive } from 'vue'
import { api } from './api'

export const brand = reactive({
  name: 'AibotOps',
  tagline: 'AI 原生运维平台 · 对话即运维',
  icon: '◈',
  edition: 'community',
  license_status: 'none',
  licensee: '',
  expires_at: '',
  expiring_days: null as number | null,
  max_hosts: null as number | null,
  loading: true,
})

// 品牌名拆分为前缀+高亮尾段（AibotOps → Aibot + Ops）
export function brandSplit(name: string): [string, string] {
  const m = name.match(/^(.*?)(Ops|ops|OPS)$/)
  return m ? [m[1], m[2]] : [name, '']
}

export async function fetchBrand(detail = false) {
  try {
    const b = await api.get('/api/license/brand')
    Object.assign(brand, b)
    if (detail) {
      const s = await api.get('/api/license')
      Object.assign(brand, s)
    }
  } catch { /* 社区版无 license 路由时用默认值 */ }
  brand.loading = false
}
