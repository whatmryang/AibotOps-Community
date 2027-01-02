<template>
  <div v-if="auth.loading" class="boot">正在加载工作台…</div>
  <LoginPage v-else-if="!auth.user" @done="onLoggedIn" />
  <div v-else class="layout" :class="{ collapsed, drawer }">
    <button v-if="drawer" class="curtain" aria-label="关闭菜单" @click="drawer = false"></button>
    <aside class="sidebar" aria-label="功能导航">
      <div class="logo">
        <img v-if="brand.name === 'AibotOps'" class="logo-img" src="./logo-light.png" alt="">
        <span v-else class="logo-icon">{{ brand.icon }}</span>
        <span class="logo-text">{{ brandPre }}<em v-if="brandEm">{{ brandEm }}</em></span>
        <button class="mobile-icon" aria-label="收起菜单" @click="drawer=false"><UiIcon name="x"/></button>
      </div>
      <div class="finder">
        <UiIcon name="search" :size="16"/>
        <input type="search" v-model="query" ref="search" placeholder="搜索功能" aria-label="搜索功能" @keydown.enter="firstMatch" @keydown.esc.stop="clearSearch"/>
        <kbd v-if="!query" @click="search?.focus()">/</kbd>
      </div>
      <nav aria-label="运维模块">
        <div v-for="g in matches" :key="g.title" class="nav-group">
          <div v-if="g.title" class="nav-title" :role="query.trim() ? undefined : 'button'" :tabindex="query.trim() ? -1 : 0"
            :aria-expanded="!isFolded(g.title)" @click="!query.trim() && setFold(g.title,!isFolded(g.title))"
            @keydown.enter.prevent="$event.currentTarget.click()" @keydown.space.prevent="$event.currentTarget.click()">
            {{ g.title }}<UiIcon v-if="!query.trim()" name="down" :size="13"/>
          </div>
          <button v-for="n in g.items" :hidden="isFolded(g.title)" :key="n.key" :class="{ active: page === n.key }" :title="n.label" :aria-label="n.label" :aria-current="page === n.key ? 'page' : undefined" @click="navTo(n)">
            <UiIcon :name="n.icon || commercial[n.key]?.icon || n.key"/><span class="nav-label">{{ n.label }}</span>
            <span v-if="n.key === 'jobs' && pendingJobs && !requiredTier(n.key)" class="badge">{{ pendingLabel }}</span>
          </button>
        </div>
        <p class="no-match" v-if="!matches.length">没有匹配的功能</p>
      </nav>
      <div class="ver">
        <div>{{ editionName }} <span>{{ appVersion }}</span></div>
        <small>更新于 {{ buildDate }}</small>
        <span v-if="brand.expiring_days != null" class="exp-warn">License {{ brand.expiring_days }}天后到期</span>
      </div>
    </aside>
    <main>
      <div v-if="demo" class="demo-note"><span>社区版体验 R65 · 样例数据只读</span><button @click="goSettings('edition')">版本与授权 ↗</button></div>
      <div class="topbar">
        <button class="icon-btn desktop-icon" :title="collapsed?'展开导航':'折叠导航'" @click="collapsed=!collapsed"><UiIcon :name="collapsed?'expand':'fold'" :size="18"/></button>
        <button class="icon-btn mobile-icon" aria-label="打开菜单" @click="drawer=true"><UiIcon name="menu" :size="20"/></button>
        <div class="tabs" ref="tabs">
          <div v-for="t in openTabs" :key="t.key" :class="['tab', { on: t.key === page }]" @auxclick.middle.prevent="closeTab(t.key)">
            <button @click="page = t.key" :aria-pressed="t.key === page">
              <UiIcon :name="t.icon || commercial[t.key]?.icon || t.key" :size="15"/>{{ t.label }}
            </button>
            <button v-if="t.key !== 'dashboard'" class="tab-x" @click="closeTab(t.key)" :aria-label="'关闭'+t.label"><UiIcon name="x" :size="13"/></button>
          </div>
        </div>
        <button v-if="features.loaded && !requiredTier('jobs')" class="icon-btn tasks" :title="'任务与审批'+(pendingJobs?' · '+pendingLabel+' 待审批':'')" @click="focusQueue('jobs')">
          <UiIcon name="jobs" :size="20"/><span class="badge" v-if="pendingJobs">{{ pendingLabel }}</span>
        </button>
        <button v-if="canOpenSettings" class="icon-btn settings-shortcut" aria-label="打开系统设置" title="系统设置" :aria-pressed="page==='settings'" @click="openByKey('settings')">
          <UiIcon name="settings" :size="19"/>
        </button>
        <LanguageToggle/>
        <div class="tb-user">
          <button class="account" @click.stop="userMenu = !userMenu" :aria-expanded="userMenu">
            <span class="tb-avatar">{{ (auth.user.username || 'U')[0].toUpperCase() }}</span>
            <span class="tb-name">{{ auth.user.username }}</span>
            <UiIcon name="down" :size="14"/>
          </button>
          <div class="tb-menu" v-if="userMenu" @click.stop>
            <div>{{ auth.user.username }} · {{ roleLabel }}</div>
            <button v-if="!demo" @click="openPwdDlg"><UiIcon name="key"/>修改密码</button>
            <button class="exit" @click="doLogout"><UiIcon name="logout"/>退出系统</button>
          </div>
        </div>
      </div>
      <div class="main-content" :data-page="page">
        <div v-if="features.failed" class="boot"><button @click="fetchFeatures()">版本信息加载失败，点击重试</button></div>
        <div v-else-if="!features.loaded" class="boot">正在核对版本权限…</div>
        <div v-else-if="activeHubTabs.length > 1" class="ws-hub">
          <div class="ws-hub-bar">
            <div class="ws-tabs" role="tablist" aria-label="子模块切换">
              <button v-for="t in activeHubTabs" :key="t.key" type="button" role="tab"
                :class="{ on: activeSubTab === t.key }" :aria-selected="activeSubTab === t.key"
                @click="selectSubTab(page, t.key)">
                {{ t.label }}
              </button>
            </div>
          </div>
          <div class="ws-hub-body">
            <div v-if="activeSubMeta?.wrap" class="ws-pad">
              <component :is="activeSubComponent" :key="activeSubKey" v-bind="activeSubProps"
                @navigate="openByKey" @settings="goSettings" @jobs="openByKey('jobs')" @refresh="onSubRefresh" />
            </div>
            <component v-else ref="activeView" :is="activeSubComponent" :key="activeSubKey" v-bind="activeSubProps"
              @exit="exitScreen" @navigate="openByKey" @settings="goSettings" @jobs="openByKey('jobs')" @refresh="onSubRefresh" />
          </div>
        </div>
        <keep-alive v-else>
          <component v-if="canRenderPage(page)" v-bind="commercial[page]?{moduleKey:page}:{}" ref="activeView" :is="PAGES[page]" :key="page" @exit="exitScreen" @navigate="openByKey" @settings="goSettings" />
        </keep-alive>
      </div>
      <div v-if="pwdToast" role="status" class="pwd-toast">{{ pwdToast }}</div>
      <!-- 修改密码弹窗 -->
      <div class="pwd-mask" v-if="showPwd" @click.self="showPwd = false">
        <div class="pwd-dlg">
          <h3>修改密码</h3>
          <label>原密码<input type="password" v-model="pwdForm.old_password" autocomplete="current-password" /></label>
          <label>新密码（至少6位）<input type="password" v-model="pwdForm.new_password" autocomplete="new-password" /></label>
          <label>确认新密码<input type="password" v-model="pwdForm.confirm" autocomplete="new-password" @keyup.enter="submitPwd" /></label>
          <div class="pwd-err" v-if="pwdErr">{{ pwdErr }}</div>
          <div class="pwd-act">
            <button class="btn" @click="showPwd = false">取消</button>
            <button class="btn primary" :disabled="pwdBusy" @click="submitPwd">{{ pwdBusy ? '提交中…' : '确认修改' }}</button>
          </div>
        </div>
      </div>
    </main>
  </div>
</template>

<script setup lang="ts">
import LanguageToggle from './components/LanguageToggle.vue'
import { englishText } from './language'
import UiIcon from './components/UiIcon.vue'
import { watch, nextTick, ref, reactive, onMounted, onUnmounted, onBeforeUnmount, computed } from 'vue'
import ChatPage from './pages/ChatPage.vue'
import HostsPage from './pages/HostsPage.vue'
import JobsPage from './pages/JobsPage.vue'
import ReportPage from './pages/ReportPage.vue'
import CronPage from './pages/CronPage.vue'
import KbPage from './pages/KbPage.vue'
import VulnPage from './pages/VulnPage.vue'
import InspectionPage from './pages/InspectionPage.vue'
import AnomalyPage from './pages/AnomalyPage.vue'
import LogWatchPage from './pages/LogWatchPage.vue'
import SecurityPage from './pages/SecurityPage.vue'
import BigScreenPage from './pages/BigScreenPage.vue'
import BizPage from './pages/BizPage.vue'
import BackupPage from './pages/BackupPage.vue'
import NetConfigPage from './pages/NetConfigPage.vue'
import DutyPage from './pages/DutyPage.vue'
import IncidentOpsPage from './pages/IncidentOpsPage.vue'
import CertSloPage from './pages/CertSloPage.vue'
import ChangeWindowPage from './pages/ChangeWindowPage.vue'
import CapacityLifecyclePage from './pages/CapacityLifecyclePage.vue'
import SiteOpsPage from './pages/SiteOpsPage.vue'
import DbBackupPage from './pages/DbBackupPage.vue'
import ContainerOpsPage from './pages/ContainerOpsPage.vue'
import ComplianceOpsPage from './pages/ComplianceOpsPage.vue'
import RunbookOpsPage from './pages/RunbookOpsPage.vue'
import DbPerfOpsPage from './pages/DbPerfOpsPage.vue'
import MiddlewareOpsPage from './pages/MiddlewareOpsPage.vue'
import AccessGovernancePage from './pages/AccessGovernancePage.vue'
import LogAnalyticsPage from './pages/LogAnalyticsPage.vue'
import SlaAcceptPage from './pages/SlaAcceptPage.vue'
import BatchJobOpsPage from './pages/BatchJobOpsPage.vue'
import K8sOpsPage from './pages/K8sOpsPage.vue'
import PostmortemOpsPage from './pages/PostmortemOpsPage.vue'
import SbomOpsPage from './pages/SbomOpsPage.vue'
import FinopsOpsPage from './pages/FinopsOpsPage.vue'
import DrDrillOpsPage from './pages/DrDrillOpsPage.vue'
import WebIntegrityPage from './pages/WebIntegrityPage.vue'
import AlertNoiseOpsPage from './pages/AlertNoiseOpsPage.vue'
import JitPrivilegePage from './pages/JitPrivilegePage.vue'
import ConfigDriftOpsPage from './pages/ConfigDriftOpsPage.vue'
import AuditChainOpsPage from './pages/AuditChainOpsPage.vue'
import CredRotationOpsPage from './pages/CredRotationOpsPage.vue'
import DiscoveryPage from './pages/DiscoveryPage.vue'
import ScriptsPage from './pages/ScriptsPage.vue'
import CommercialPage from './pages/CommercialPage.vue'
import AdvancedOps from './pages/AdvancedOps.vue'
import ImpactOps from './pages/ImpactOps.vue'
import RelayOps from './pages/RelayOps.vue'
import CustomerOps from './pages/CustomerOps.vue'
import { commercial, sectionEnabled } from './commercial'
import DashboardPage from './pages/DashboardPage.vue'
import AuditPage from './pages/AuditPage.vue'
import TerminalPage from './pages/TerminalPage.vue'
import FilesPage from './pages/FilesPage.vue'
import SettingsPage from './pages/SettingsPage.vue'
import MonitorPage from './pages/MonitorPage.vue'
import ServicePage from './pages/ServicePage.vue'
import WafPage from './pages/WafPage.vue'
import LoginPage from './pages/LoginPage.vue'
import UsersPage from './pages/UsersPage.vue'
import { auth, fetchMe, logout, can, isPlatformAdmin } from './auth'
import { api } from './api'
import { brand, fetchBrand, brandSplit } from './brand'
import { features, fetchFeatures, requiredTier, clearFeatures } from './features'

// ---- 顶栏用户菜单 + 修改密码 ----
const demo = import.meta.env.MODE === 'demo'
const userMenu = ref(false)
const showPwd = ref(false)
const pwdBusy = ref(false)
const pwdErr = ref('')
const pwdToast = ref('')
let pwdToastTimer: any = null
const pwdForm = ref({ old_password: '', new_password: '', confirm: '' })

function openPwdDlg() {
  userMenu.value = false
  pwdForm.value = { old_password: '', new_password: '', confirm: '' }
  pwdErr.value = ''
  showPwd.value = true
}
function closeUserMenu() { userMenu.value = false }
async function submitPwd() {
  pwdErr.value = ''
  const f = pwdForm.value
  if (!f.old_password) { pwdErr.value = '请输入原密码'; return }
  if (f.new_password.length < 6) { pwdErr.value = '新密码至少 6 位'; return }
  if (f.new_password !== f.confirm) { pwdErr.value = '两次输入的新密码不一致'; return }
  pwdBusy.value = true
  try {
    await api.post('/api/auth/change-password', {
      token: auth.token, old_password: f.old_password, new_password: f.new_password })
    showPwd.value = false
    pwdToast.value = '密码已修改，请牢记新密码'
    clearTimeout(pwdToastTimer)
    pwdToastTimer = setTimeout(() => { pwdToast.value = '' }, 3500)
  } catch (e: any) {
    pwdErr.value = e?.message || '修改失败'
  } finally {
    pwdBusy.value = false
  }
}
onMounted(() => document.addEventListener('click', closeUserMenu))
onBeforeUnmount(() => document.removeEventListener('click', closeUserMenu))

const brandPre = computed(() => brandSplit(brand.name)[0])
const brandEm = computed(() => brandSplit(brand.name)[1])

const appVersion = __APP_VERSION__
const buildDate = __BUILD_DATE__
const EDITION_NAMES: Record<string, string> = {
  community: '社区版', pro: '专业版', enterprise: '企业版', custom: '定制版',
}
const editionName = computed(() =>
  EDITION_NAMES[brand.edition] || (brand.license_status === 'valid' ? brand.edition : '社区版'))
const ROLE_LABELS: Record<string, string> = { admin: '管理员', operator: '运维', dev: '开发', viewer: '只读' }
const roleLabel = computed(() => ROLE_LABELS[auth.user?.role || ''] || (auth.user?.is_admin ? '管理员' : '只读'))

const activeView = ref<{ focusQueue?: () => void }>()
const page = ref('dashboard')

const pendingJobs = ref(0)
const pendingLabel = computed(() => String(pendingJobs.value))

// ---- 多页签：打开的页面驻留顶栏 ----
const PAGES: Record<string, any> = {
  dashboard: DashboardPage,
  hosts: HostsPage,
  term: TerminalPage,
  files: FilesPage,
  backup: BackupPage,
  monitor: MonitorPage,
  logwatch: LogWatchPage,
  service: ServicePage,
  duty: DutyPage,
  screen: BigScreenPage,
  scripts: ScriptsPage,
  cron: CronPage,
  jobs: JobsPage,
  sec: SecurityPage,
  waf: WafPage,
  vuln: VulnPage,
  audit: AuditPage,
  chat: ChatPage,
  inspection: InspectionPage,
  kb: KbPage,
  cluster: CommercialPage,
  tickets: CommercialPage,
  report: ReportPage,
  users: UsersPage,
  settings: SettingsPage,
}

type SubTabDef = {
  key: string
  label: string
  comp: any
  props?: Record<string, any>
  wrap?: boolean
  allowed: () => boolean
}

const subTabState = reactive<Record<string, string>>({
  hosts: 'hosts',
  files: 'files',
  backup: 'backup',
  duty: 'duty',
  vuln: 'vuln',
  service: 'service',
  jobs: 'jobs',
  scripts: 'scripts',
  cron: 'cron',
  kb: 'kb',
  logwatch: 'logwatch',
  report: 'report',
  inspection: 'inspection',
  tickets: 'tickets',
})
const subRefreshTick = ref(0)
function onSubRefresh() { subRefreshTick.value++ }

const WORKSPACES: Record<string, SubTabDef[]> = {
  hosts: [
    { key: 'hosts', label: '资产台账', comp: HostsPage, allowed: () => true },
    { key: 'capacity_ops', label: '容量与维保台账', comp: CapacityLifecyclePage, wrap: true, allowed: () => !demo && sectionEnabled('capacity_ops') },
    { key: 'container_ops', label: '容器与服务编排', comp: ContainerOpsPage, wrap: true, allowed: () => !demo && sectionEnabled('container_ops') },
    { key: 'k8s_ops', label: 'K8s 与云原生巡检', comp: K8sOpsPage, wrap: true, allowed: () => !demo && sectionEnabled('k8s_ops') },
    { key: 'discovery', label: '网段发现', comp: DiscoveryPage, allowed: () => !demo && !requiredTier('discovery') },
    { key: 'relay', label: '跨网中转', comp: RelayOps, wrap: true, allowed: () => !demo && sectionEnabled('relay') },
    { key: 'relay_agent', label: 'Agent 升级', comp: AdvancedOps, wrap: true, props: { section: 'relay', flat: true }, allowed: () => !demo && sectionEnabled('relay') && can('asset_manage') && can('exec_submit') },
  ],
  files: [
    { key: 'files', label: '文件资源管理', comp: FilesPage, allowed: () => true },
    { key: 'site_ops', label: '站点与反代编排', comp: SiteOpsPage, wrap: true, allowed: () => !demo && sectionEnabled('site_ops') },
    { key: 'fim_ops', label: '网页防篡改与暗链取证', comp: WebIntegrityPage, wrap: true, allowed: () => !demo && sectionEnabled('fim_ops') },
  ],
  backup: [
    { key: 'backup', label: '主机文件快照', comp: BackupPage, allowed: () => true },
    { key: 'db_backup', label: '数据库备份与演练', comp: DbBackupPage, wrap: true, allowed: () => !demo && sectionEnabled('db_backup') },
    { key: 'dr_drill_ops', label: '容灾切换与韧性演练', comp: DrDrillOpsPage, wrap: true, allowed: () => !demo && sectionEnabled('dr_drill_ops') },
    { key: 'net_config', label: '网络设备配置', comp: NetConfigPage, wrap: true, allowed: () => !demo && sectionEnabled('net_config') },
  ],
  duty: [
    { key: 'duty', label: '值班排班', comp: DutyPage, allowed: () => true },
    { key: 'incident_ops', label: '事件闭环与交接', comp: IncidentOpsPage, wrap: true, allowed: () => !demo && sectionEnabled('incident_ops') },
    { key: 'alert_noise_ops', label: '告警降噪与升级路由', comp: AlertNoiseOpsPage, wrap: true, allowed: () => !demo && sectionEnabled('alert_noise_ops') },
  ],
  service: [
    { key: 'service', label: '服务拨测', comp: ServicePage, allowed: () => !demo && !requiredTier('service') },
    { key: 'cert_slo', label: '证书与 SLO 预算', comp: CertSloPage, wrap: true, allowed: () => !demo && sectionEnabled('cert_slo') },
    { key: 'middleware_ops', label: '中间件与消息队列', comp: MiddlewareOpsPage, wrap: true, allowed: () => !demo && sectionEnabled('middleware_ops') },
    { key: 'biz', label: '业务打点', comp: BizPage, allowed: () => !demo && !requiredTier('biz') },
    { key: 'topology', label: '拓扑与影响', comp: ImpactOps, wrap: true, props: { section: 'impact' }, allowed: () => !demo && sectionEnabled('topology') },
    { key: 'topology_discover', label: '连接依赖发现', comp: AdvancedOps, wrap: true, props: { section: 'impact', flat: true }, allowed: () => !demo && sectionEnabled('topology') && can('monitor_manage') },
  ],
  scripts: [
    { key: 'scripts', label: '单步脚本库', comp: ScriptsPage, allowed: () => true },
    { key: 'runbook_ops', label: 'SOP 运维剧本', comp: RunbookOpsPage, wrap: true, allowed: () => !demo && sectionEnabled('runbook_ops') },
    { key: 'config_drift_ops', label: '配置模板与漂移治理', comp: ConfigDriftOpsPage, wrap: true, allowed: () => !demo && sectionEnabled('config_drift_ops') },
  ],
  cron: [
    { key: 'cron', label: '平台定时任务', comp: CronPage, allowed: () => true },
    { key: 'batch_ops', label: '批处理与错峰治理', comp: BatchJobOpsPage, wrap: true, allowed: () => !demo && sectionEnabled('batch_ops') },
  ],
  kb: [
    { key: 'kb', label: '运维经验卡片', comp: KbPage, allowed: () => true },
    { key: 'postmortem_ops', label: '故障复盘与整改跟踪', comp: PostmortemOpsPage, wrap: true, allowed: () => !demo && sectionEnabled('postmortem_ops') },
  ],
  jobs: [
    { key: 'jobs', label: '任务审批队列', comp: JobsPage, allowed: () => !demo && !requiredTier('jobs') },
    { key: 'change_ops', label: '变更单与封网窗口', comp: ChangeWindowPage, wrap: true, allowed: () => !demo && sectionEnabled('change_ops') },
    { key: 'jit_ops', label: 'JIT 临时提权与审计', comp: JitPrivilegePage, wrap: true, allowed: () => !demo && sectionEnabled('jit_ops') },
  ],
  logwatch: [
    { key: 'logwatch', label: '实时关键词盯防', comp: LogWatchPage, allowed: () => true },
    { key: 'log_analytics', label: '日志聚类与隐私巡检', comp: LogAnalyticsPage, wrap: true, allowed: () => !demo && sectionEnabled('log_analytics') },
    { key: 'audit_chain_ops', label: '日志存证与断流治理', comp: AuditChainOpsPage, wrap: true, allowed: () => !demo && sectionEnabled('audit_chain_ops') },
  ],
  vuln: [
    { key: 'vuln', label: '漏洞扫描与修复', comp: VulnPage, allowed: () => !demo && !requiredTier('vuln') },
    { key: 'compliance_ops', label: '等保与基线合规', comp: ComplianceOpsPage, wrap: true, allowed: () => !demo && sectionEnabled('compliance_ops') },
    { key: 'access_gov', label: '特权账号与端口基线', comp: AccessGovernancePage, wrap: true, allowed: () => !demo && sectionEnabled('access_gov') },
    { key: 'sbom_ops', label: '供应链与组件台账', comp: SbomOpsPage, wrap: true, allowed: () => !demo && sectionEnabled('sbom_ops') },
    { key: 'cred_rotation_ops', label: '凭据轮换与到期治理', comp: CredRotationOpsPage, wrap: true, allowed: () => !demo && sectionEnabled('cred_rotation_ops') },
  ],
  report: [
    { key: 'report', label: '日常与月度报表', comp: ReportPage, allowed: () => !demo && !requiredTier('report') },
    { key: 'sla_accept', label: 'SLA 履约与交付验收', comp: SlaAcceptPage, wrap: true, allowed: () => !demo && sectionEnabled('sla_accept') },
    { key: 'finops_ops', label: 'FinOps 成本与降本治理', comp: FinopsOpsPage, wrap: true, allowed: () => !demo && sectionEnabled('finops_ops') },
  ],
  inspection: [
    { key: 'inspection', label: '全量巡检', comp: InspectionPage, allowed: () => !demo && !requiredTier('inspection') },
    { key: 'anomaly', label: '单机深排', comp: AnomalyPage, allowed: () => !demo && !requiredTier('anomaly') },
    { key: 'db_perf', label: '数据库深度诊断', comp: DbPerfOpsPage, wrap: true, allowed: () => !demo && sectionEnabled('db_perf') },
    { key: 'autonomy', label: '处置复盘', comp: ImpactOps, wrap: true, props: { section: 'autonomy' }, allowed: () => !demo && sectionEnabled('autonomy') },
    { key: 'autonomy_policy', label: '自动处置策略', comp: AdvancedOps, wrap: true, props: { section: 'autonomy', flat: true }, allowed: () => !demo && sectionEnabled('autonomy') && can('vuln_manage') && can('monitor_manage') },
  ],
  tickets: [
    { key: 'tickets', label: '服务工单', comp: CustomerOps, wrap: true, props: { section: 'service' }, allowed: () => !demo && sectionEnabled('tickets') },
    { key: 'billing', label: '客户与续费', comp: CustomerOps, wrap: true, props: { section: 'billing' }, allowed: () => !demo && sectionEnabled('billing') },
    { key: 'orders', label: '授权订单', comp: AdvancedOps, wrap: true, props: { section: 'billing', flat: true }, allowed: () => !demo && sectionEnabled('billing') && can('settings_manage') },
  ],
}

// 吸收的子模块路由映射：支持 `/` 搜索、站内跳转、`aibotops-nav` 深链兼容
const SUB_ROUTE_MAP: Record<string, { parent: string; sub?: string; settings?: string; clusterTab?: number; usersTab?: string }> = {
  discovery: { parent: 'hosts', sub: 'discovery' },
  capacity_ops: { parent: 'hosts', sub: 'capacity_ops' },
  container_ops: { parent: 'hosts', sub: 'container_ops' },
  site_ops: { parent: 'files', sub: 'site_ops' },
  db_backup: { parent: 'backup', sub: 'db_backup' },
  net_config: { parent: 'backup', sub: 'net_config' },
  compliance_ops: { parent: 'vuln', sub: 'compliance_ops' },
  runbook_ops: { parent: 'scripts', sub: 'runbook_ops' },
  db_perf: { parent: 'inspection', sub: 'db_perf' },
  middleware_ops: { parent: 'service', sub: 'middleware_ops' },
  access_gov: { parent: 'vuln', sub: 'access_gov' },
  log_analytics: { parent: 'logwatch', sub: 'log_analytics' },
  sla_accept: { parent: 'report', sub: 'sla_accept' },
  batch_ops: { parent: 'cron', sub: 'batch_ops' },
  k8s_ops: { parent: 'hosts', sub: 'k8s_ops' },
  postmortem_ops: { parent: 'kb', sub: 'postmortem_ops' },
  sbom_ops: { parent: 'vuln', sub: 'sbom_ops' },
  finops_ops: { parent: 'report', sub: 'finops_ops' },
  dr_drill_ops: { parent: 'backup', sub: 'dr_drill_ops' },
  fim_ops: { parent: 'files', sub: 'fim_ops' },
  alert_noise_ops: { parent: 'duty', sub: 'alert_noise_ops' },
  jit_ops: { parent: 'jobs', sub: 'jit_ops' },
  config_drift_ops: { parent: 'scripts', sub: 'config_drift_ops' },
  audit_chain_ops: { parent: 'logwatch', sub: 'audit_chain_ops' },
  cred_rotation_ops: { parent: 'vuln', sub: 'cred_rotation_ops' },
  incident_ops: { parent: 'duty', sub: 'incident_ops' },
  cert_slo: { parent: 'service', sub: 'cert_slo' },
  change_ops: { parent: 'jobs', sub: 'change_ops' },
  relay: { parent: 'hosts', sub: 'relay' },
  relay_agent: { parent: 'hosts', sub: 'relay_agent' },
  biz: { parent: 'service', sub: 'biz' },
  topology: { parent: 'service', sub: 'topology' },
  topology_discover: { parent: 'service', sub: 'topology_discover' },
  anomaly: { parent: 'inspection', sub: 'anomaly' },
  autonomy: { parent: 'inspection', sub: 'autonomy' },
  autonomy_policy: { parent: 'inspection', sub: 'autonomy_policy' },
  recovery: { parent: 'cluster', clusterTab: 4 },
  billing: { parent: 'tickets', sub: 'billing' },
  orders: { parent: 'tickets', sub: 'orders' },
  orgs: { parent: 'users', usersTab: 'orgs' },
  roles: { parent: 'users', usersTab: 'matrix' },
  selfcheck: { parent: 'settings', settings: 'selfcheck' },
  deploy: { parent: 'settings', settings: 'deploy' },
  delivery: { parent: 'settings', settings: 'delivery' },
}

const activeHubTabs = computed(() => {
  if (!features.loaded) return []
  return (WORKSPACES[page.value] || []).filter(t => t.allowed())
})
const activeSubTab = computed(() => {
  const list = activeHubTabs.value
  if (!list.length) return ''
  const cur = subTabState[page.value]
  return list.some(t => t.key === cur) ? cur : list[0].key
})
const activeSubMeta = computed(() => activeHubTabs.value.find(t => t.key === activeSubTab.value))
const activeSubComponent = computed(() => activeSubMeta.value?.comp)
const activeSubProps = computed(() => activeSubMeta.value?.props || {})
const activeSubKey = computed(() => `${activeSubTab.value}-${subRefreshTick.value}`)
function selectSubTab(parentKey: string, subKey: string) {
  subTabState[parentKey] = subKey
}

function canRenderPage(key: string) {
  if (requiredTier(key)) return false
  if (commercial[key] && !sectionEnabled(key)) return false
  return true
}

const openTabs = ref<any[]>([{ key: 'dashboard', label: '运维总览', icon: 'dashboard' }])
const MAX_TABS = 7

function openTab(n: any) {
  const exist = openTabs.value.find(t => t.key === n.key)
  if (!exist) {
    if (openTabs.value.length >= MAX_TABS) {
      const idx = openTabs.value.findIndex(t => t.key !== 'dashboard' && t.key !== 'term' && t.key !== page.value)
      if (idx > -1) openTabs.value.splice(idx, 1)
    }
    openTabs.value.push({ key: n.key, label: n.label, icon: n.icon })
  }
}
function closeTab(key: string) {
  if (key === 'dashboard') return
  const i = openTabs.value.findIndex(t => t.key === key)
  if (i < 0) return
  openTabs.value.splice(i, 1)
  if (page.value === key) {
    const nb = openTabs.value[i] || openTabs.value[i - 1]
    page.value = nb ? nb.key : 'dashboard'
  }
}
function exitScreen() { closeTab('screen'); openByKey('monitor') }

// R35 领域聚合导航：社区版 18 项（7 组）；企业版平台管理员 25 项（7 组）
const navGroups = [
  { title: '', items: [
    { key: 'dashboard', label: '运维总览' },
  ]},
  { title: '资产与访问', items: [
    { key: 'hosts', label: '资产管理' },
    { key: 'term', label: 'Web 终端', perm: 'term_open' },
    { key: 'files', label: '文件管理' },
    { key: 'backup', label: '配置备份' },
  ]},
  { title: '监控与值班', items: [
    { key: 'monitor', label: '监控中心' },
    { key: 'logwatch', label: '日志监控' },
    { key: 'service', label: '业务可观测', icon: 'observability' },
    { key: 'duty', label: '值班排班' },
    { key: 'screen', label: '监控大屏' },
  ]},
  { title: '作业与自动化', items: [
    { key: 'scripts', label: '脚本库' },
    { key: 'cron', label: '定时任务', perm: 'cron_manage' },
    { key: 'jobs', label: '任务与审批' },
  ]},
  { title: '安全与合规', items: [
    { key: 'sec', label: '安全中心' },
    { key: 'waf', label: 'WAF 防火墙' },
    { key: 'vuln', label: '漏洞巡检' },
    { key: 'audit', label: '审计日志' },
  ]},
  { title: '智能运维', items: [
    { key: 'chat', label: 'AI 控制台' },
    { key: 'inspection', label: '巡检与诊断', icon: 'diagnose' },
    { key: 'kb', label: '知识库' },
  ]},
  { title: '运营与系统', items: [
    { key: 'cluster', label: '高可用与灾备', icon: 'cluster' },
    { key: 'tickets', label: '客户与运营', icon: 'customer' },
    { key: 'report', label: '运维报表' },
    { key: 'users', label: '用户管理', perm: 'user_manage' },
    { key: 'settings', label: '系统设置', perm: 'settings_manage', platformAdmin: true },
  ]},
]

const folded = ref<string[]>([])
try {
  const prefs = JSON.parse(localStorage.getItem('ops.menu.folded') || '[]')
  if (Array.isArray(prefs)) folded.value = navGroups.filter(g => g.title && prefs.includes(g.title)).map(g => g.title)
} catch {}
function setFold(title: string, fold: boolean) {
  folded.value = fold ? [...new Set([...folded.value, title])] : folded.value.filter(t => t !== title)
  try { localStorage.setItem('ops.menu.folded', JSON.stringify(folded.value)) } catch {}
}
function isFolded(title: string) {
  return !!title && !query.value.trim() && !(collapsed.value && !drawer.value) && folded.value.includes(title)
}
function exposePage(key: string) {
  const g = navGroups.find(group => group.items.some(item => item.key === key))
  if (g && folded.value.includes(g.title)) setFold(g.title, false)
}
watch(page, key => exposePage(key), { immediate: true })
watch(() => auth.user?.id, id => {
  clearFeatures()
  if (id != null) { void fetchFeatures().then(refreshBadge); void fetchBrand(true) }
}, { immediate: true })
function onLoggedIn() {
  userMenu.value = false
  openTabs.value = [{ key: 'dashboard', label: '运维总览', icon: 'dashboard' }]
  page.value = 'dashboard'
}
function doLogout() {
  clearFeatures(); userMenu.value = false; drawer.value = false; pendingJobs.value = 0; clearSearch(); logout()
  openTabs.value = [{ key: 'dashboard', label: '运维总览', icon: 'dashboard' }]; page.value = 'dashboard'
}

const visibleNavGroups = computed(() =>
  navGroups
    .map(g => ({
      ...g,
      items: g.items.filter((n: any) =>
        features.loaded && !requiredTier(n.key) && (!commercial[n.key] || sectionEnabled(n.key)) && (demo ||
          (n.key === 'settings' && auth.user?.org_id === 1 && can('monitor_manage')) ||
          ((!n.perm || can(n.perm)) && (!n.platformAdmin || isPlatformAdmin()))))
    }))
    .filter(g => g.items.length))

const canOpenSettings = computed(() => visibleNavGroups.value.some(g => g.items.some(n => n.key === 'settings')))

watch(visibleNavGroups, groups => {
  if (!features.loaded) return
  const shown = new Set(groups.flatMap(g => g.items.map(n => n.key)))
  openTabs.value = openTabs.value.filter(t => shown.has(t.key))
  if (!shown.has(page.value)) page.value = 'dashboard'
})

function openByKey(key: string) {
  const mapped = SUB_ROUTE_MAP[key]
  const targetParent = mapped ? mapped.parent : key
  for (const g of visibleNavGroups.value) {
    const n = g.items.find((it: any) => it.key === targetParent)
    if (!n) continue
    if (mapped?.sub) {
      const subs = (WORKSPACES[targetParent] || []).filter(t => t.allowed())
      if (subs.some(t => t.key === mapped.sub)) subTabState[targetParent] = mapped.sub
    }
    exposePage(n.key)
    drawer.value = false
    openTab(n)
    page.value = n.key
    if (mapped?.settings) nextTick(() => window.dispatchEvent(new CustomEvent('aibotops-settings', { detail: mapped.settings })))
    if (mapped?.clusterTab != null) nextTick(() => window.dispatchEvent(new CustomEvent('aibotops-cluster-tab', { detail: mapped.clusterTab })))
    if (mapped?.usersTab) nextTick(() => window.dispatchEvent(new CustomEvent('aibotops-users-tab', { detail: mapped.usersTab })))
    return
  }
}

function goSettings(panel: string) {
  openByKey('settings')
  nextTick(() => window.dispatchEvent(new CustomEvent('aibotops-settings', { detail: panel })))
}

const query = ref('')
const collapsed = ref(false)
const drawer = ref(false)
const search = ref<HTMLInputElement>()
const tabs = ref<HTMLElement>()

// 每个一级菜单可搜索的关键词集合（含被归并的二级页中英文名）
function itemSearchText(n: any, groupTitle: string): string {
  const parts = [n.label, englishText(n.label), n.key, groupTitle, englishText(groupTitle)]
  const subs = (WORKSPACES[n.key] || []).filter(t => t.allowed())
  for (const s of subs) parts.push(s.label, englishText(s.label), s.key)
  if (n.key === 'hosts') parts.push('主机管理 容量 预测 维保 临期 闲置 降本 容器 docker compose systemd 镜像 k8s k3s kubernetes pod deployment node 集群 云原生 hosts assets capacity lifecycle warranty container')
  if (n.key === 'files') parts.push('文件管理 建站 站点 反代 宝塔 1panel nginx openresty vhost acme site proxy 网页防篡改 暗链 劫持 取证 fim integrity hijack')
  if (n.key === 'backup') parts.push('主机文件快照 数据库备份 热备 rpo rto 沙箱演练 容灾 切换 韧性演练 网络设备配置 漂移检测 config backup db mysql pg redis dameng drill dr failover network switch router vrp comware ios')
  if (n.key === 'duty') parts.push('值班排班 事件闭环 交接 值班交接 影响面 告警归并 告警降噪 风暴抑制 级联抑制 防抖 升级路由 incident handoff blast radius duty noise storm')
  if (n.key === 'service') parts.push('服务拨测 证书 到期 ssl tls slo 错误预算 可用性预算 中间件 消息队列 rabbitmq kafka tomcat jvm elasticsearch redis 业务打点 业务拓扑 依赖发现 service cert budget middleware mq biz topology impact')
  if (n.key === 'scripts') parts.push('脚本库 单步脚本 sop 运维剧本 编排 预检 黄金配置 模板 漂移 sysctl sshd nginx runbook playbook drift golden')
  if (n.key === 'cron') parts.push('定时任务 批处理 死人开关 心跳 sla crontab 错峰 洪峰 收编 batch heartbeat jitter')
  if (n.key === 'kb') parts.push('知识库 经验卡 故障复盘 coe capa 5-whys 整改 闭环 postmortem')
  if (n.key === 'jobs') parts.push('任务与审批 任务审批队列 变更单 封网 冻结 变更窗口 零常驻 特权 jit 临时提权 吊销 change freeze window approval privilege')
  if (n.key === 'inspection') parts.push('一键巡检 异常排查 数据库深度诊断 慢查询 指纹 脱敏 行锁 阻塞 智能处置 自动处置策略 inspection anomaly db perf slow sql lock autonomy')
  if (n.key === 'cluster') parts.push('双机集群 异地灾备 存储目标与副本 cluster recovery dr backup')
  if (n.key === 'tickets') parts.push('客户工单 客户运营 授权订单 tickets billing orders')
  if (n.key === 'users') {
    parts.push('账号与权限 账户与权限 用户与权限 用户管理 角色权限对比 角色权限矩阵 roles matrix users iam')
    if (!demo && isPlatformAdmin() && !requiredTier('orgs')) parts.push('租户管理 租户与配额 orgs tenants')
  }
  if (n.key === 'vuln') parts.push('漏洞修复 等保 基线 合规 密评 豁免 测评答复 特权账号 ssh 公钥 指纹 监听端口 白名单 供应链 sbom cve 零日 组件 eol 凭据 轮换 密钥 ak sk 到期 credential rotation secret vulnerability compliance mlps cis tls access governance ssh key sudo port')
  if (n.key === 'logwatch') parts.push('日志监控 关键词 盯防 日志聚类 模板 异常 隐私 泄露 脱敏 日志存证 哈希链 断流 留存 180 logwatch cluster drain pii secret audit chain seal')
  if (n.key === 'report') parts.push('运维报表 日报 周报 月报 sla 履约 交付 验收 契约 签字 finops 成本 预算 降本 闲置 roi report acceptance contract cost')
  if (n.key === 'settings') {
    parts.push('通知人 收件人 联系方式 告警通知 值班联系 审批通知 数据保留 用量统计 webhook approval retention usage notifications duty contacts')
    if (demo || isPlatformAdmin()) parts.push('模型 路由 AI 服务 授权 版本 专业运维 专家运维 models license version expert support')
    if (!demo && isPlatformAdmin()) {
      if (!requiredTier('selfcheck')) parts.push('平台自检 selfcheck')
      if (!requiredTier('deploy')) parts.push('智能发布 平台灰度发布 deploy canary release')
      if (sectionEnabled('delivery')) parts.push('交付验收 交付与升级验收 delivery acceptance')
    }
  }
  return parts.join(' ').toLowerCase()
}

const matches = computed(() => {
  const q = query.value.trim().toLowerCase()
  return visibleNavGroups.value
    .map(g => ({
      ...g,
      items: g.items.filter(n => !q || itemSearchText(n, g.title).includes(q)),
    }))
    .filter(g => g.items.length)
})

function firstMatch(e: KeyboardEvent) {
  if (!e.isComposing && matches.value[0]) navTo(matches.value[0].items[0])
}
function clearSearch() { query.value = ''; search.value?.blur() }
function shortcuts(e: KeyboardEvent) {
  if (!auth.user || showPwd.value || e.defaultPrevented || e.isComposing) return
  if (e.key === 'Escape') { drawer.value = false; userMenu.value = false }
  if (document.querySelector('.modal, .dialog, [role="dialog"], .mask')) return
  if (e.key !== '/' || e.ctrlKey || e.altKey || e.metaKey || page.value === 'term' ||
    (e.target as HTMLElement)?.closest?.('input, textarea, select, [contenteditable], .xterm')) return
  e.preventDefault()
  if (matchMedia('(max-width:900px)').matches) drawer.value = true
  else collapsed.value = false
  nextTick(() => search.value?.focus())
}
function revealActiveTab() {
  tabs.value?.querySelector('.on')?.scrollIntoView({ inline: 'nearest', block: 'nearest' })
}
onMounted(() => window.addEventListener('resize', revealActiveTab))
onBeforeUnmount(() => window.removeEventListener('resize', revealActiveTab))
watch(page, () => nextTick(() => {
  revealActiveTab()
  document.querySelector('.sidebar nav .active')?.scrollIntoView({ block: 'nearest' })
}))

function navTo(n: any) {
  const searchTerm = query.value.trim()
  exposePage(n.key)
  clearSearch()
  drawer.value = false
  if (n.href) { window.open(n.href, '_blank'); return }
  openTab(n)
  page.value = n.key
  if (!searchTerm) return
  const q = searchTerm.toLowerCase()
  if (n.key === 'hosts') {
    if (/k8s|k3s|kubernetes|pod|deployment|集群|云原生/i.test(q)) openByKey('k8s_ops')
    else if (/容器|docker|compose|systemd|镜像|container/i.test(q)) openByKey('container_ops')
    else if (/容量|预测|维保|临期|闲置|降本|capacity|lifecycle|warranty/i.test(q)) openByKey('capacity_ops')
    else if (/发现|discovery/i.test(q)) openByKey('discovery')
    else if (/升级|agent|rollout/i.test(q)) openByKey('relay_agent')
    else if (/中转|跨网|relay/i.test(q)) openByKey('relay')
  } else if (n.key === 'files') {
    if (/防篡改|暗链|劫持|挂马|fim|integrity|hijack/i.test(q)) openByKey('fim_ops')
    else if (/建站|站点|反代|宝塔|1panel|nginx|openresty|vhost|acme|site|proxy/i.test(q)) openByKey('site_ops')
    else openByKey('files')
  } else if (n.key === 'backup') {
    if (/容灾|切换|韧性|dr.?drill|failover/i.test(q)) openByKey('dr_drill_ops')
    else if (/数据库|热备|rpo|rto|演练|mysql|redis|dameng|db.?backup|drill/i.test(q)) openByKey('db_backup')
    else if (/网络|交换机|路由器|漂移|net.?config|vrp|comware|ios/i.test(q)) openByKey('net_config')
    else openByKey('backup')
  } else if (n.key === 'vuln') {
    if (/凭据|轮换|密钥|ak|sk|到期|credential|rotation|secret/i.test(q)) openByKey('cred_rotation_ops')
    else if (/供应链|sbom|组件|cve|零日|eol/i.test(q)) openByKey('sbom_ops')
    else if (/特权|公钥|指纹|端口|sudo|ssh|access|port/i.test(q)) openByKey('access_gov')
    else if (/等保|基线|合规|密评|豁免|答复|compliance|mlps|cis/i.test(q)) openByKey('compliance_ops')
    else openByKey('vuln')
  } else if (n.key === 'logwatch') {
    if (/存证|哈希链|防篡改|断流|留存|180|audit.?chain|seal/i.test(q)) openByKey('audit_chain_ops')
    else if (/聚类|隐私|泄露|脱敏|模板|cluster|drain|pii/i.test(q)) openByKey('log_analytics')
    else openByKey('logwatch')
  } else if (n.key === 'report') {
    if (/finops|成本|预算|降本|闲置|roi|cost/i.test(q)) openByKey('finops_ops')
    else if (/sla|履约|验收|契约|签字|accept/i.test(q)) openByKey('sla_accept')
    else openByKey('report')
  } else if (n.key === 'duty') {
    if (/降噪|风暴|抑制|防抖|升级路由|noise|storm|cascade|damp/i.test(q)) openByKey('alert_noise_ops')
    else if (/事件|闭环|交接|归并|影响|incident|handoff|blast/i.test(q)) openByKey('incident_ops')
    else openByKey('duty')
  } else if (n.key === 'service') {
    if (/依赖|dependency/i.test(q)) openByKey('topology_discover')
    else if (/拓扑|影响|topology|impact/i.test(q)) openByKey('topology')
    else if (/中间件|消息队列|rabbitmq|kafka|jvm|tomcat|elasticsearch|middleware|mq/i.test(q)) openByKey('middleware_ops')
    else if (/证书|到期|ssl|tls|slo|预算|cert|budget/i.test(q)) openByKey('cert_slo')
    else if (/打点|biz/i.test(q)) openByKey('biz')
    else openByKey('service')
  } else if (n.key === 'scripts') {
    if (/漂移|黄金|配置模板|sysctl|sshd|drift|golden/i.test(q)) openByKey('config_drift_ops')
    else if (/sop|剧本|编排|runbook|playbook/i.test(q)) openByKey('runbook_ops')
    else openByKey('scripts')
  } else if (n.key === 'cron') {
    if (/批处理|死人开关|心跳|错峰|洪峰|crontab|batch|heartbeat|jitter/i.test(q)) openByKey('batch_ops')
    else openByKey('cron')
  } else if (n.key === 'kb') {
    if (/复盘|coe|capa|5-whys|整改|postmortem/i.test(q)) openByKey('postmortem_ops')
    else openByKey('kb')
  } else if (n.key === 'jobs') {
    if (/jit|临时提权|零常驻|特权|吊销|privilege/i.test(q)) openByKey('jit_ops')
    else if (/变更单|封网|冻结|变更窗口|change|freeze/i.test(q)) openByKey('change_ops')
    else openByKey('jobs')
  } else if (n.key === 'inspection') {
    if (/策略|policy/i.test(q)) openByKey('autonomy_policy')
    else if (/复盘|处置|autonomy|remediation/i.test(q)) openByKey('autonomy')
    else if (/数据库|慢查询|指纹|行锁|阻塞|db.?perf|slow.?sql|lock/i.test(q)) openByKey('db_perf')
    else if (/深排|异常|anomaly|diagnosis/i.test(q)) openByKey('anomaly')
    else openByKey('inspection')
  } else if (n.key === 'cluster') {
    if (/异地|灾备|存储|副本|recovery|dr|storage/i.test(q)) {
      nextTick(() => window.dispatchEvent(new CustomEvent('aibotops-cluster-tab', { detail: 4 })))
    }
  } else if (n.key === 'tickets') {
    if (/订单|order/i.test(q)) openByKey('orders')
    else if (/客户|续费|运营|billing|renewal/i.test(q)) openByKey('billing')
    else openByKey('tickets')
  } else if (n.key === 'users') {
    if (/租户|配额|org|tenant/i.test(q)) {
      nextTick(() => window.dispatchEvent(new CustomEvent('aibotops-users-tab', { detail: 'orgs' })))
    } else if (/角色|权限对比|矩阵|role|matrix/i.test(q)) {
      nextTick(() => window.dispatchEvent(new CustomEvent('aibotops-users-tab', { detail: 'matrix' })))
    }
  } else if (n.key === 'settings') {
    const section = /交付|验收|delivery|acceptance/i.test(q) ? 'delivery'
      : /发布|灰度|deploy|canary/i.test(q) ? 'deploy'
      : /自检|selfcheck/i.test(q) ? 'selfcheck'
      : /授权|版本|license|version/i.test(q) ? 'edition'
      : /专业|专家|expert/i.test(q) ? 'expert'
      : /模型|路由|model/i.test(q) ? 'models'
      : /AI|服务|gateway/i.test(q) ? 'gateway'
      : /审批|webhook|approval/i.test(q) ? 'approval'
      : /保留|清理|retention/i.test(q) ? 'retention'
      : /用量|token|usage/i.test(q) ? 'usage'
      : /值班|duty/i.test(q) ? 'duty'
      : 'notify'
    nextTick(() => window.dispatchEvent(new CustomEvent('aibotops-settings', { detail: section })))
  }
}

// 待审批任务角标
let badgeTimer: any = null
let badgeSeq = 0
async function refreshBadge() {
  const seq = ++badgeSeq
  const owner = auth.user
  if (!auth.user || !features.loaded || requiredTier('jobs') || demo) { pendingJobs.value = 0; return }
  try {
    const jobs = await api.get('/api/exec/pending-count')
    if (seq === badgeSeq && owner === auth.user && Number.isInteger(jobs?.total)) pendingJobs.value = jobs.total
  } catch { /* 保留最近一次成功结果 */ }
}

onMounted(() => {
  fetchBrand(!!auth.token).then(() => { document.title = brand.name })
  void fetchMe()
  badgeTimer = setInterval(() => { if (!document.hidden) refreshBadge() }, 20000)
  window.addEventListener('aibotops-nav', onNavEvent)
  window.addEventListener('aibotops-jobs-updated', refreshBadge)
  window.addEventListener('keydown', shortcuts)
})
function focusQueue(key: string) {
  if (subTabState[key]) subTabState[key] = key
  openByKey(key)
  nextTick(() => { if (page.value === key) activeView.value?.focusQueue?.() })
}
function onNavEvent(e: CustomEvent | Event) {
  if (!(e instanceof CustomEvent)) return
  if (typeof e.detail === 'string') openByKey(e.detail)
  else if (e.detail?.queue) focusQueue(e.detail.queue)
}
onUnmounted(() => {
  clearInterval(badgeTimer)
  window.removeEventListener('aibotops-nav', onNavEvent)
  window.removeEventListener('aibotops-jobs-updated', refreshBadge)
  window.removeEventListener('keydown', shortcuts)
})
</script>

<style scoped>
.demo-note{display:flex;align-items:center;justify-content:space-between;gap:6px;padding:7px 18px;color:#35557f;background:#eaf2ff;font-size:12px}.demo-note button{border:0;cursor:pointer;color:#175acc;background:transparent;flex:none}
.tier-notice{margin:clamp(15px,6vw,80px) auto;max-width:490px;padding:32px;text-align:center;line-height:2;color:#4d6683}.tier-notice h2{color:#102849;font-size:23px;margin:10px auto 0}.tier-notice button,.tier-notice a{display:inline-flex;align-items:center;border:1px solid #d7e2f4;border-radius:7px;font-size:14px;text-decoration:none;cursor:pointer;padding:8px 14px;margin:18px 6px 0;background:#fff;color:#2157aa;line-height:1.6}.tier-notice button{background:#175bc7;color:#fff;border-color:#175bc7}
@media(max-width:580px){.demo-note{padding:7px 12px}.tier-notice{padding:15px}.demo-note span{max-width:210px}}

.boot { height:100%;display:grid;place-items:center;color:var(--text-dim) }
.layout{height:100%;display:flex;--nav:#12223d;--muted:#93a9c9}
.sidebar{width:218px;display:flex;flex-direction:column;flex:none;background:var(--nav);color:#d7e3f6}
.sidebar button,.topbar button{display:inline-flex;align-items:center;justify-content:center;background:none;color:inherit;border:0;padding:0;box-shadow:none;font-size:inherit;border-radius:6px}
.logo{flex:none;height:66px;padding:0 20px;display:flex;align-items:center;gap:10px}
.logo-img{width:34px;height:34px;filter:brightness(1.55) saturate(.75)}
.logo-icon{font-size:24px}
.logo-text{font:bold 21px/1.2 "Segoe UI",sans-serif;color:#fff;letter-spacing:-.45px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.logo-text em{font-style:normal;color:#8dbaff}
.finder{margin:0 14px 10px;border:1px solid #354865;background:#1b2e4c;color:#a9bbd5;border-radius:7px;display:flex;align-items:center;gap:8px;padding:0 10px}
.finder:focus-within{border-color:#7da9fe}
.finder input{padding:0;height:33px;min-width:0;flex:1;border:0;outline:none;background:none;color:white;box-shadow:none}
.finder input::placeholder{color:#b0c1d9}
.finder kbd{border:1px solid #506585;border-radius:4px;padding:1px 5px;font-size:11px;cursor:pointer}
nav{flex:1;min-height:0;overflow:auto;padding:0 10px 12px;scrollbar-width:thin;scrollbar-color:#3b4e6a transparent}
.nav-title{font-size:11px;font-weight:500;letter-spacing:.5px;color:var(--muted);padding:14px 12px 5px}
nav button{justify-content:flex-start!important;display:flex!important;gap:11px;font-size:13.5px!important;width:100%;height:34px;padding:0 12px!important;margin:1.5px 0}
nav button svg{color:#a4b8d8}
nav button:hover,.sidebar .mobile-icon:hover{background:#213758;color:#fff}
nav button.active{background:#285ed5;color:#fff;font-weight:600}
nav button.active svg{color:inherit}
.no-match{color:#afc0dc;padding:16px 12px;font-size:13px}
.badge,.pro-badge{margin-left:auto;border-radius:4px;font-size:10px;line-height:17px;font-weight:600;padding:0 5px;min-width:17px;text-align:center;background:#405576;color:#d5e4ff}
.badge{border-radius:13px;background:#ffd398;color:#704000}
.ver{flex:none;font-size:12px;border-top:1px solid #273b5b;color:#c5d5ea;padding:12px 20px;line-height:1.7}
.ver small,.ver div span{color:#92a9ca;font-size:11.5px}
.exp-warn{display:block;color:#ffce85}
main{flex:1;min-width:0;display:flex;flex-direction:column;overflow:hidden}
.main-content{flex:1;min-height:0;overflow:hidden;position:relative}
.topbar{display:flex;align-items:center;padding:0 22px 0 16px;gap:12px;height:52px;flex:none;background:var(--panel);border-bottom:1px solid var(--border)}
.tabs{display:flex;align-items:stretch;flex:1;min-width:0;height:100%;overflow:auto;scrollbar-width:thin;gap:4px}
.tab{display:flex;align-items:stretch;position:relative;white-space:nowrap;color:var(--text-dim);font-size:13px}
.tab button{gap:7px;padding:0 10px}
.tab .tab-x{align-self:center;width:22px;height:24px;padding:0;margin-left:-5px;margin-right:2px}
.tab:hover{background:#f7f9fc}
.tab.on{color:var(--neon);font-weight:600}
.tab.on:after{content:"";height:2px;background:var(--neon);inset:auto 4px 0;position:absolute;border-radius:2px 2px 0 0}
.topbar .icon-btn{height:34px;width:34px;flex:none;color:var(--text-dim);position:relative}
.icon-btn:hover,.tab .tab-x:hover,.tb-menu button:hover,.account:hover{background:#eaf0fb;color:var(--neon)}
.tasks .badge{position:absolute;top:-1px;right:-3px;background:#cb413b;color:white;line-height:16px}
.tb-user{position:relative;padding-left:14px;border-left:1px solid var(--border)}
.account{gap:8px;padding-right:6px!important}
.tb-avatar{display:grid;place-items:center;background:#e3edff;border-radius:50%;color:#214ca8;font-weight:600;min-width:30px;height:30px}
.tb-name{max-width:130px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:13px}
.tb-menu{position:absolute;right:0;top:calc(100% + 10px);z-index:300;width:202px;border-radius:10px;background:white;box-shadow:0 12px 38px #18376e20;border:1px solid var(--border);padding:6px}
.tb-menu div{padding:10px;font-size:12px;color:var(--text-dim);border-bottom:1px solid var(--border);overflow-wrap:anywhere}
.tb-menu button{width:100%;padding:10px;gap:10px;justify-content:flex-start;font-size:13px}
.tb-menu .exit{color:var(--red)}
.pwd-mask{position:fixed;inset:0;background:#0b1b3766;display:grid;place-items:center;z-index:500}
.pwd-toast{position:fixed;top:18px;left:50%;transform:translateX(-50%);z-index:600;background:#0f6b41;color:#fff;padding:10px 18px;border-radius:8px;font-size:13px;box-shadow:0 10px 28px #0c204333}
.pwd-dlg{width:min(92vw,400px);border-radius:13px;background:white;padding:25px;box-shadow:0 14px 52px #0c204340}
.pwd-dlg label{display:grid;gap:6px;font-size:13px;margin:16px 0}
.pwd-dlg input{width:100%;height:38px}
.pwd-err{font-size:13px;color:var(--red)}
.pwd-act{display:flex;justify-content:flex-end;gap:8px;margin-top:20px}
.sidebar .mobile-icon,.topbar .mobile-icon,.curtain{display:none}
@media(min-width:901px){
.collapsed .sidebar{width:68px}
.collapsed .nav-label,.collapsed .ver,.collapsed .finder,.collapsed .logo-text,.collapsed .badge:not(.tasks *),.collapsed .pro-badge{display:none}
.collapsed nav button{justify-content:center!important}
.collapsed .nav-title{height:1px;background:#304365;font-size:0;margin:10px;padding:0}
.collapsed .logo{padding:0;justify-content:center}
}
@media(max-width:900px){
.sidebar{position:fixed;inset:0 auto 0 0;z-index:411;display:none;width:min(80vw,280px)}
.drawer .sidebar{display:flex}
.curtain{display:block;position:fixed;inset:0;background:#0b1c3c80;border:none;border-radius:0;z-index:410}
.topbar{gap:6px;padding:0 10px;height:52px}
.topbar .desktop-icon,.tb-name,.account svg{display:none}
.sidebar .mobile-icon,.topbar .mobile-icon{display:inline-flex;margin-left:auto;width:36px;height:40px}
.tb-user{padding-left:10px}
nav button{height:42px}
}

.sidebar nav button[hidden]{display:none!important}
.sidebar .nav-title{display:flex;align-items:center;justify-content:space-between;margin:8px 2px 3px;padding:4px 10px;min-height:24px;letter-spacing:.4px;font-size:11.5px;font-weight:500;color:#9cb1d1}
.sidebar .nav-title[role=button]{cursor:pointer;border-radius:5px}
.sidebar .nav-title[role=button]:hover,.sidebar .nav-title:focus-visible{color:white;background:#1d3556}
.sidebar .nav-title[aria-expanded=false] svg{transform:rotate(-90deg)}
.sidebar nav button{height:34px;gap:11px;border-radius:7px;color:#dae4f6}
.sidebar nav button.active{background:#244b83;box-shadow:inset 3px 0 #72bcff;color:#fff}
.sidebar nav button.active svg{color:#98d3ff}
.sidebar nav{scrollbar-color:#375276 transparent;scrollbar-width:thin}
@media(min-width:901px){
 .layout:not(.collapsed) .sidebar{width:222px}
 .collapsed .sidebar .nav-title{display:none}
 .collapsed .nav-group+.nav-group{margin-top:8px;border-top:1px solid #ffffff19;padding-top:8px}
}
@media(max-width:900px){.sidebar nav button{height:43px}.sidebar .nav-title{min-height:34px}}
@media(max-width:620px){.layout .topbar .tabs .tab:not(.on){display:none}.layout .topbar .tabs .tab.on{max-width:100%;margin-left:0}}
.topbar .icon-btn.settings-shortcut[aria-pressed=true]{color:var(--neon);background:var(--neon-dim)}
@media(max-width:390px){.layout .topbar{gap:4px;padding-inline:8px}.topbar .tab.on button{white-space:nowrap}}
</style>