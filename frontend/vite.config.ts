import {localize} from './localize'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 构建时刻注入：版本号与构建日期（左下角"更新于"显示）
const buildDate = new Date().toLocaleDateString('zh-CN', {
  year: 'numeric', month: '2-digit', day: '2-digit',
}).replace(/\//g, '-')

export default defineConfig(({ mode }) => ({
  plugins: [
    ...(mode === 'community' || mode === 'demo' ? [{
      name: 'edition-boundary',
      enforce: 'pre' as const,
      transform(code: string, id: string) {
        if (mode !== 'community') return
        if (id.endsWith('/pages/SettingsPage.vue')) {
          const clean = code
            .replace(/<!-- License -->[\s\S]*?(?=<!-- 待审任务出站 webhook)/, '')
            .replace(/^\s*<p class="warn8".*?panel===3.*$/m, '')
            .replace(/^\s*<PricingModal v-if="showPricing".*$/m, '')
            .replace(/\/\/ License[\s\S]*?(?=\/\/ Token 用量)/, '')
            .replace('if(!freePackage){loadLic(); loadShop()}','')
          if (clean.includes('/api/license/preview') || clean.includes('/api/token-shop')) throw Error('CE settings boundary')
          return clean
        }
        if (id.endsWith('/pages/ChatPage.vue')) return code.replace(/async function loadShop\(\)[\s\S]*?(?=const mode=ref)/, '').replace('loadQuota();loadShop();loadSessions()','loadQuota();loadSessions()')
      },
      resolveId(source: string) {
        if (/\/(ServicePage|BizPage|DiscoveryPage|InspectionPage|AnomalyPage|VulnPage|DeployPage|JobsPage|ReportPage|OrgsPage|SelfCheckPage|CommercialPage|AdvancedOps|ImpactOps|CustomerOps|RelayOps|ClusterPage|DeliveryPage|NetConfigPage|IncidentOpsPage|CertSloPage|ChangeWindowPage|CapacityLifecyclePage|SiteOpsPage|DbBackupPage|ContainerOpsPage|ComplianceOpsPage|RunbookOpsPage|DbPerfOpsPage|MiddlewareOpsPage|AccessGovernancePage|LogAnalyticsPage|SlaAcceptPage|BatchJobOpsPage|K8sOpsPage|PostmortemOpsPage|SbomOpsPage|FinopsOpsPage|DrDrillOpsPage|WebIntegrityPage|AlertNoiseOpsPage|JitPrivilegePage|ConfigDriftOpsPage|AuditChainOpsPage|CredRotationOpsPage|RecoveryOps|RemediationPanel|PairPanel|TimelinePanel|ArchivePanel)\.vue$/.test(source)) return '\0edition-unavailable'
      },
      load(id: string) { if (id === '\0edition-unavailable') return 'export default {render:()=>null}' }
    }] : []), localize(), vue()
  ],
  // embed 模式：WorkBuddy 网页资源包构建，相对路径资源 + 注入生产 API 地址
  base: mode === 'embed' ? './' : '/',
  // xterm.js 6.0.0 已预压缩，esbuild 二次压缩+降级(||=)会损坏 requestMode 闭包
  // (vim 启动发 DECRQM 查询即抛 ReferenceError，终端输入全丢, xtermjs#5800)。
  // target≥es2022 保留原生 ||= 语法即可修复；勿降回默认 modules/es2020。
  build: {
    target: 'es2022',
    outDir: mode === 'embed' ? 'dist-embed' : 'dist',
  },
  define: {
    __APP_VERSION__: JSON.stringify('V1.9.0 · R65'),
    __BUILD_DATE__: JSON.stringify('2027-01-02'),
    __API_BASE__: JSON.stringify(mode === 'embed' ? 'https://yw.jyops.cn' : ''),
  },
  server: {
    port: 5173,
    host: '127.0.0.1',
    proxy: {
      '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true },
    },
  },
}))
