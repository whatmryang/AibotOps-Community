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
            <UiIcon :name="commercial[n.key]?.icon||n.key"/><span class="nav-label">{{ n.label }}</span>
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
      <div v-if="demo" class="demo-note"><span>社区版体验 R34 · 样例数据只读</span><button @click="goSettings('edition')">版本与授权 ↗</button></div>
      <div class="topbar">
        <button class="icon-btn desktop-icon" :title="collapsed?'展开导航':'折叠导航'" @click="collapsed=!collapsed"><UiIcon :name="collapsed?'expand':'fold'" :size="18"/></button>
        <button class="icon-btn mobile-icon" aria-label="打开菜单" @click="drawer=true"><UiIcon name="menu" :size="20"/></button>
        <div class="tabs" ref="tabs">
          <div v-for="t in openTabs" :key="t.key" :class="['tab', { on: t.key === page }]" @auxclick.middle.prevent="closeTab(t.key)">
            <button @click="page = t.key" :aria-pressed="t.key === page">
              <UiIcon :name="commercial[t.key]?.icon||t.key" :size="15"/>{{ t.label }}
            </button>
            <button v-if="t.key !== 'dashboard'" class="tab-x" @click="closeTab(t.key)" :aria-label="'关闭'+t.label"><UiIcon name="x" :size="13"/></button>
          </div>
        </div>
        <button v-if="features.loaded && !requiredTier('jobs')" class="icon-btn tasks"  :title="'任务与审批'+(pendingJobs?' · '+pendingLabel+' 待审批':'')" @click="focusQueue('jobs')">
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
      <keep-alive v-if="features.loaded">
        <component v-if="!requiredTier(page) && (!commercial[page] || sectionEnabled(page))" v-bind="commercial[page]?{moduleKey:page}:{}" ref="activeView" :is="PAGES[page]" :key="page" @exit="exitScreen" @navigate="openByKey" @settings="goSettings" />
      </keep-alive>
      </div>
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
import {englishText} from './language'
import UiIcon from './components/UiIcon.vue'
import { watch, nextTick, ref, onMounted, onUnmounted, onBeforeUnmount, computed } from 'vue'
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
import DutyPage from './pages/DutyPage.vue'
import DiscoveryPage from './pages/DiscoveryPage.vue'
import ScriptsPage from './pages/ScriptsPage.vue'
import SelfCheckPage from './pages/SelfCheckPage.vue'
import CommercialPage from './pages/CommercialPage.vue'
import { commercial, sectionEnabled } from './commercial'
import DeployPage from './pages/DeployPage.vue'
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
import OrgsPage from './pages/OrgsPage.vue'
import { auth, fetchMe, logout, can, isPlatformAdmin } from './auth'
import { api } from './api'
import { brand, fetchBrand, brandSplit } from './brand'
import { features, fetchFeatures, requiredTier, clearFeatures } from './features'

// ---- 顶栏用户菜单 + 修改密码 ----
const demo=import.meta.env.MODE==='demo'
const userMenu = ref(false)
const showPwd = ref(false)
const pwdBusy = ref(false)
const pwdErr = ref('')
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
    alert('密码已修改，请牢记新密码')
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

// 左下角版本信息：中文版本名 + 构建期注入的版本号/日期
const appVersion = __APP_VERSION__
const buildDate = __BUILD_DATE__
const EDITION_NAMES: Record<string, string> = {
  community: '社区版', pro: '专业版', enterprise: '企业版', custom:'定制版',
}
const editionName = computed(() =>
  EDITION_NAMES[brand.edition] || (brand.license_status === 'valid' ? brand.edition : '社区版'))
const ROLE_LABELS: Record<string, string> = { admin: '管理员', operator: '运维', dev: '开发', viewer: '只读' }
const roleLabel = computed(() => ROLE_LABELS[auth.user?.role || ''] || (auth.user?.is_admin ? '管理员' : '只读'))

const activeView = ref<{ focusQueue?: () => void }>()
const page = ref('dashboard')

const pendingJobs = ref(0)
const pendingLabel = computed(() => String(pendingJobs.value))

// ---- 多页签：打开的页面驻留顶栏，keep-alive 缓存组件状态 ----
const PAGES: Record<string, any> = {
  chat: ChatPage, hosts: HostsPage, monitor: MonitorPage, service: ServicePage,
  waf: WafPage, sec: SecurityPage, term: TerminalPage, files: FilesPage, jobs: JobsPage,
  report: ReportPage, cron: CronPage, kb: KbPage, vuln: VulnPage,
  inspection: InspectionPage, anomaly: AnomalyPage, logwatch: LogWatchPage,
  screen: BigScreenPage, biz: BizPage, backup: BackupPage, duty: DutyPage,
  discovery: DiscoveryPage, scripts: ScriptsPage, selfcheck: SelfCheckPage,
  ...Object.fromEntries(Object.keys(commercial).map(key=>[key, CommercialPage])), deploy: DeployPage, dashboard: DashboardPage, audit: AuditPage,
  users: UsersPage, orgs: OrgsPage, settings: SettingsPage,
}
const openTabs = ref<any[]>([{ key: 'dashboard', label: '运维总览' }])
const MAX_TABS = 7

function openTab(n: any) {
  const exist = openTabs.value.find(t => t.key === n.key)
  if (!exist) {
    if (openTabs.value.length >= MAX_TABS) {
      // 超出上限：关掉最早打开的非当前、非dashboard页签
      const idx = openTabs.value.findIndex(t => t.key !== 'dashboard' && t.key !== 'term' && t.key !== page.value)
      if (idx > -1) openTabs.value.splice(idx, 1)
    }
    openTabs.value.push({ key: n.key, label: n.label })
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
function openByKey(key: string) {
  for (const g of visibleNavGroups.value) {
    const n = g.items.find((it: any) => it.key === key)
    if (n) { navTo(n); return }
  }
}

// 分组导航：总览 → 安全防护 → 资源管理 → 智能运维 → 流程审计 → 系统
const navGroups = [
  { title: '', items: [
    { key: 'dashboard', label: '运维总览' },
  ]},
  { title: '资产与连接', items: [
    { key: 'hosts', label: '主机管理' },
    { key: 'discovery', label: '资产发现' },
    { key: 'term', label: 'Web 终端', perm: 'term_open' },
    { key: 'relay', label: '跨网运维' },
    { key: 'files', label: '文件管理' },
    { key: 'backup', label: '配置备份' },
  ]},
  { title: '监控与值班', items: [
    { key: 'monitor', label: '监控中心' },
    { key: 'logwatch', label: '日志监控' },
    { key: 'service', label: '服务拨测' },
    { key: 'biz', label: '业务打点' },
    { key: 'topology', label: '业务拓扑' },
    { key: 'duty', label: '值班排班' },
    { key: 'screen', label: '监控大屏' },
  ]},
  { title: '作业与发布', items: [
    { key: 'scripts', label: '脚本库' },
    { key: 'cron', label: '定时任务', perm: 'cron_manage' },
    { key: 'jobs', label: '任务与审批' },
    { key: 'deploy', label: '智能发布', perm: 'settings_manage', platformAdmin: true },
  ]},
  { title: '安全与审计', items: [
    { key: 'sec', label: '安全中心' },
    { key: 'waf', label: 'WAF 防火墙' },
    { key: 'vuln', label: '漏洞修复' },
    { key: 'audit', label: '审计日志' },
  ]},
  { title: '智能运维', items: [
    { key: 'chat', label: 'AI 控制台' },
    { key: 'inspection', label: '一键巡检' },
    { key: 'anomaly', label: '异常排查' },
    { key: 'autonomy', label: '智能处置' },
    { key: 'kb', label: '知识库' },
  ]},
  { title: '高可用与灾备', items: [
    { key: 'cluster', label: '双机集群' },
    { key: 'recovery', label: '异地灾备' },
  ]},
  { title: '客户与交付', items: [
    { key: 'tickets', label: '客户工单' },
    { key: 'billing', label: '客户运营' },
    { key: 'delivery', label: '交付验收' },
  ]},
  { title: '系统管理', items: [
    { key: 'report', label: '运维报表' },
    { key: 'users', label: '用户与权限', perm: 'user_manage' },
    { key: 'orgs', label: '租户管理', perm: 'user_manage', platformAdmin: true },
    { key: 'selfcheck', label: '平台自检', perm: 'settings_manage', platformAdmin:true },
    { key: 'settings', label: '系统设置', perm: 'settings_manage', platformAdmin: true },
  ]},
]
const folded=ref<string[]>([])
try{
 const prefs=JSON.parse(localStorage.getItem('ops.menu.folded')||'[]')
 if(Array.isArray(prefs)) folded.value=navGroups.filter(g=>g.title&&prefs.includes(g.title)).map(g=>g.title)
}catch{}
function setFold(title:string,fold:boolean){
 folded.value=fold?[...new Set([...folded.value,title])]:folded.value.filter(t=>t!==title)
 try{localStorage.setItem('ops.menu.folded',JSON.stringify(folded.value))}catch{}
}
function isFolded(title:string){
 return !!title && !query.value.trim() && !(collapsed.value && !drawer.value) && folded.value.includes(title)
}
function exposePage(key:string){
 const g=navGroups.find(group=>group.items.some(item=>item.key===key))
 if(g && folded.value.includes(g.title))setFold(g.title,false)
}
watch(page,key=>exposePage(key),{immediate:true})
watch(()=>auth.user?.id,id=>{
  clearFeatures()
  if(id!=null){void fetchFeatures().then(refreshBadge);void fetchBrand(true)}
},{immediate:true})
function onLoggedIn() {
  userMenu.value=false
  openTabs.value = [{ key: 'dashboard', label: '运维总览' }]
  page.value = 'dashboard'
}
function doLogout() { clearFeatures(); userMenu.value=false; drawer.value=false; pendingJobs.value=0; clearSearch(); logout(); openTabs.value = [{ key: 'dashboard', label: '运维总览' }]; page.value = 'dashboard' }

// 按权限过滤导航（无 perm 项人人可见；有 perm 项调 can() 判断，后端仍强校验；
// platformAdmin 项仅平台管理员可见）
const visibleNavGroups = computed(() =>
  navGroups
    .map(g => ({ ...g, items: g.items.filter((n: any) =>
      features.loaded && !requiredTier(n.key) && (!commercial[n.key] || sectionEnabled(n.key)) && (demo ||
        (n.key==='settings' && auth.user?.org_id===1 && can('monitor_manage')) ||
        ((!n.perm || can(n.perm)) && (!n.platformAdmin || isPlatformAdmin())))) }))
    .filter(g => g.items.length))

const canOpenSettings=computed(()=>visibleNavGroups.value.some(g=>g.items.some(n=>n.key==='settings')))
// 搜索和标签页只保留当前版本与角色可见的入口。
watch(visibleNavGroups, groups=>{
  if(!features.loaded)return
  const shown=new Set(groups.flatMap(g=>g.items.map(n=>n.key)))
  openTabs.value=openTabs.value.filter(t=>shown.has(t.key))
  if(!shown.has(page.value))page.value='dashboard'
})
function goSettings(panel:string){
  openByKey('settings')
  nextTick(()=>window.dispatchEvent(new CustomEvent('aibotops-settings',{detail:panel})))
}
const query = ref('')
const collapsed = ref(false)
const drawer = ref(false)
const search = ref<HTMLInputElement>()
const tabs = ref<HTMLElement>()
const matches = computed(() => {
  const q = query.value.trim().toLowerCase()
  return visibleNavGroups.value.map(g => ({ ...g, items: g.items.filter(n =>
    (n.label + ' ' + englishText(n.label) + ' ' + englishText(g.title) + ' ' + n.key + ' ' + g.title + (n.key==='settings'?' 通知人 收件人 联系方式 告警通知 值班联系'+(demo||isPlatformAdmin()?' 模型 路由 AI 服务 授权 版本 专业运维 专家运维 models license version expert support notifications':''):'')).toLowerCase().includes(q))
  })).filter(g => g.items.length)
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
function revealActiveTab(){
  tabs.value?.querySelector('.on')?.scrollIntoView({ inline: 'nearest', block: 'nearest' })
}
onMounted(()=>window.addEventListener('resize',revealActiveTab))
onBeforeUnmount(()=>window.removeEventListener('resize',revealActiveTab))
watch(page, () => nextTick(() => {
  revealActiveTab()
  document.querySelector('.sidebar nav .active')?.scrollIntoView({ block: 'nearest' })
}))
function navTo(n: any) {
  const searchTerm=query.value.trim()
  exposePage(n.key)
  clearSearch()
  drawer.value = false
  if (n.href) { window.open(n.href, '_blank'); return }   // 外链入口（如 AI 终端 → hermes dashboard）
  openTab(n)
  page.value = n.key
  if(n.key==='settings' && searchTerm){
    const section=/授权|版本/.test(searchTerm)?'edition' :/专业|专家/.test(searchTerm)?'expert':/模型|路由/.test(searchTerm)?'models':/AI|服务/i.test(searchTerm)?'gateway':/值班/.test(searchTerm)?'duty':'notify'
    nextTick(()=>window.dispatchEvent(new CustomEvent('aibotops-settings',{detail:section})))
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
  openByKey(key)
  nextTick(() => { if (page.value === key) activeView.value?.focusQueue?.() })
}
function onNavEvent(e: CustomEvent | Event) {
  if (!(e instanceof CustomEvent)) return
  if (typeof e.detail === 'string') openByKey(e.detail)
  else if (e.detail?.queue) focusQueue(e.detail.queue)
}
onUnmounted(() => { clearInterval(badgeTimer); window.removeEventListener('aibotops-nav', onNavEvent)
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
.logo{flex:none;height:72px;padding:0 21px;display:flex;align-items:center;gap:10px}
.logo-img{width:35px;height:35px;filter:brightness(1.55) saturate(.75)}
.logo-icon{font-size:24px}
.logo-text{font:bold 21px/1.2 "Segoe UI",sans-serif;color:#fff;letter-spacing:-.45px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.logo-text em{font-style:normal;color:#8dbaff}
.finder{margin:0 15px 12px;border:1px solid #354865;background:#1b2e4c;color:#a9bbd5;border-radius:7px;display:flex;align-items:center;gap:8px;padding:0 10px}
.finder:focus-within{border-color:#7da9fe}
.finder input{padding:0;height:34px;min-width:0;flex:1;border:0;outline:none;background:none;color:white;box-shadow:none}
.finder input::placeholder{color:#b0c1d9}
.finder kbd{border:1px solid #506585;border-radius:4px;padding:1px 5px;font-size:11px;cursor:pointer}
nav{flex:1;min-height:0;overflow:auto;padding:0 11px 12px;scrollbar-width:thin;scrollbar-color:#3b4e6a transparent}
.nav-title{font-size:11px;font-weight:500;letter-spacing:.6px;color:var(--muted);padding:18px 13px 7px}
nav button{justify-content:flex-start!important;display:flex!important;gap:12px;font-size:13.5px!important;width:100%;height:37px;padding:0 13px!important;margin:2px 0}
nav button svg{color:#a4b8d8}
nav button:hover,.sidebar .mobile-icon:hover{background:#213758;color:#fff}
nav button.active{background:#285ed5;color:#fff;font-weight:600}
nav button.active svg{color:inherit}
.no-match{color:#afc0dc;padding:16px 12px;font-size:13px}
.badge,.pro-badge{margin-left:auto;border-radius:4px;font-size:10px;line-height:17px;font-weight:600;padding:0 5px;min-width:17px;text-align:center;background:#405576;color:#d5e4ff}
.badge{border-radius:13px;background:#ffd398;color:#704000}
.ver{flex:none;font-size:12px;border-top:1px solid #273b5b;color:#c5d5ea;padding:14px 23px;line-height:1.8}
.ver small,.ver div span{color:#92a9ca;font-size:11.5px}
.exp-warn{display:block;color:#ffce85}
main{flex:1;min-width:0;display:flex;flex-direction:column;overflow:hidden}
.main-content{flex:1;min-height:0;overflow:hidden;position:relative}
.topbar{display:flex;align-items:center;padding:0 22px 0 16px;gap:14px;height:56px;flex:none;background:var(--panel);border-bottom:1px solid var(--border)}
.tabs{display:flex;align-items:stretch;flex:1;min-width:0;height:100%;overflow:auto;scrollbar-width:thin;gap:6px}
.tab{display:flex;align-items:stretch;position:relative;white-space:nowrap;color:var(--text-dim);font-size:13.5px}
.tab button{gap:8px;padding:0 11px}
.tab .tab-x{align-self:center;width:22px;height:24px;padding:0;margin-left:-6px;margin-right:3px}
.tab:hover{background:#f7f9fc}
.tab.on{color:var(--neon);font-weight:600}
.tab.on:after{content:"";height:3px;background:var(--neon);inset:auto 4px 0;position:absolute;border-radius:4px 4px 0 0}
.topbar .icon-btn{height:34px;width:34px;flex:none;color:var(--text-dim);position:relative}
.icon-btn:hover,.tab .tab-x:hover,.tb-menu button:hover,.account:hover{background:#eaf0fb;color:var(--neon)}
.tasks .badge{position:absolute;top:-1px;right:-3px;background:#cb413b;color:white;line-height:16px}
.tb-user{position:relative;padding-left:16px;border-left:1px solid var(--border)}
.account{gap:9px;padding-right:6px!important}
.tb-avatar{display:grid;place-items:center;background:#e3edff;border-radius:50%;color:#214ca8;font-weight:600;min-width:31px;height:31px}
.tb-name{max-width:130px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:13px}
.tb-menu{position:absolute;right:0;top:calc(100% + 10px);z-index:300;width:202px;border-radius:10px;background:white;box-shadow:0 12px 38px #18376e20;border:1px solid var(--border);padding:6px}
.tb-menu div{padding:10px;font-size:12px;color:var(--text-dim);border-bottom:1px solid var(--border);overflow-wrap:anywhere}
.tb-menu button{width:100%;padding:10px;gap:10px;justify-content:flex-start;font-size:13px}
.tb-menu .exit{color:var(--red)}
.pwd-mask{position:fixed;inset:0;background:#0b1b3766;display:grid;place-items:center;z-index:500}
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
.sidebar .nav-title{display:flex;align-items:center;justify-content:space-between;margin:9px 2px 3px;padding:4px 11px;min-height:24px;letter-spacing:.4px;font-size:12px;font-weight:500;color:#9cb1d1}
.sidebar .nav-title[role=button]{cursor:pointer;border-radius:5px}
.sidebar .nav-title[role=button]:hover,.sidebar .nav-title:focus-visible{color:white;background:#1d3556}
.sidebar .nav-title[aria-expanded=false] svg{transform:rotate(-90deg)}
.sidebar nav button{height:36px;gap:11px;border-radius:7px;color:#dae4f6}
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
