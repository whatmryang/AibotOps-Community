<template>
  <div class="page dash">
    <div class="ws-head">
      <div class="ws-title">
        <h2>运维总览</h2>
        <span v-if="clock && ov.assets.total" class="ws-pill" :class="ov.assets.offline ? 'warn' : 'ok'">
          {{ '在线率 ' + Math.round(ov.assets.online / ov.assets.total * 100) + '%' }}
        </span>
      </div>
      <div class="ws-acts">
        <span v-if="clock" class="dim dash-clock"><UiIcon name="clock" :size="14"/> {{ failed ? '上次成功' : '更新于' }} {{ clock }}</span>
        <button :disabled="loading" @click="load"><UiIcon name="refresh" :size="15"/>{{ loading ? '刷新中' : '刷新' }}</button>
      </div>
    </div>
    <div v-if="failed" role="alert" class="warning"><UiIcon name="alert"/> {{ clock ? '更新失败，以下为上次成功获取的数据。' : '总览加载失败，暂时无法判断资产和告警状态。' }}<button @click="load" :disabled="loading">重新加载</button></div>
    <div v-if="!clock && !failed" class="card dim wait" role="status">正在读取运维数据…</div>
    <div v-if="unavailable.length" class="warning" role="alert">
      <UiIcon name="alert"/> 数据暂不可用 · {{ unavailable.join('、') }}<span>其余模块正常展示</span>
    </div>
    <template v-if="clock">
      <div class="warning" v-if="ov.maintenance?.active_count">
        <UiIcon name="clock"/> 维护期间告警静默
        <span v-for="w in ov.maintenance.active" :key="w.name">{{ w.name }}（至 {{ w.end_at }}）</span>
      </div>
      <section aria-label="运维指标" class="kpis card">
        <button v-for="m in metrics" :key="m.key" class="kpi" @click="nav(m.key,m.key==='jobs'||m.key==='monitor')">
          <span class="metric-label"><UiIcon :name="m.icon" :size="16"/> {{ m.title }}</span>
          <template v-if="missing(moduleKeys[m.key])"><span class="number">—</span><span class="metric-note">暂不可用</span></template>
          <template v-else><span class="number" :class="m.tone">{{ m.value }}<small v-if="m.total !== undefined"> / {{ m.total }}</small></span>
          <span class="metric-note" :class="m.noteTone">{{ m.note }}</span></template>
        </button>
      </section>
    </template>

    <div class="columns">
      <div class="column primary-col" v-if="clock">
        <section class="card">
          <header><h3>待关注事项 <span class="count">{{ attention.length }}</span></h3></header>
          <button class="att" v-for="a in attention" :key="a.text" @click="nav(a.to,true)">
            <span class="signal" :class="a.level"><UiIcon :name="a.to" :size="16"/></span>
            <span class="att-text">{{ a.text }}</span>
            <span class="go">{{ destination[a.to] }} <UiIcon name="right" :size="14"/></span>
          </button>
          <div class="empty" v-if="!attention.length"><UiIcon name="check"/> {{ unavailable.length ? '部分数据暂缺，请核对提示' : '当前没有待关注事项' }}</div>
        </section>
        <section class="card">
          <header><h3>未处理告警</h3><button class="link" @click="nav('monitor',true)">查看未处理 <UiIcon name="right" :size="14"/></button></header>
          <div v-for="a in ov.alerts.recent" :key="a.id" class="item">
            <span class="dot" />
            <div class="detail"><b>{{ a.host }}</b> <span v-if="a.escalated" class="tag yellow">升级 × {{ a.escalated }}</span><p :title="a.message">{{ a.message }}</p></div>
            <time>{{ fmtT(a.created_at) }}</time>
          </div>
          <div v-if="missing('alerts')" class="empty">告警统计暂不可用</div>
          <div v-else-if="!ov.alerts.recent.length" class="empty"><UiIcon name="check"/> 当前没有未处理告警</div>
        </section>
        <section class="card">
          <header><h3>配置变更 <small>近 24 小时</small></h3><button class="link" @click="nav('backup')">查看备份 <UiIcon name="right" :size="14"/></button></header>
          <div v-for="(c,i) in ov.config_changes.recent" :key="i" class="item">
            <span class="dot info" /><div class="detail"><b>{{ c.host }}</b><p :title="c.summary">{{ c.summary }}</p></div>
            <time>{{ fmtT(c.created_at) }}</time>
          </div>
          <div v-if="!ov.config_changes.recent.length" class="empty">{{ missing('config_changes') ? '配置记录暂不可用' : '近 24 小时没有配置变更' }}</div>
        </section>
      </div>
      <div class="column">
        <section v-if="clock" class="card distribution">
          <header><h3>资产分布</h3><button class="link" @click="nav('hosts')">资产管理 <UiIcon name="right" :size="14"/></button></header>
          <div class="asset-body" v-if="types.length && ov.assets.total">
            <div class="donut">
              <svg viewBox="0 0 124 124" aria-hidden="true">
                <circle v-for="t in types" :key="t.name" r="53" cx="62" cy="62" fill="none" :stroke="t.color" stroke-width="15"
                  pathLength="100" :stroke-dasharray="t.length+' '+(100-t.length)" :stroke-dashoffset="-t.start" transform="rotate(-90 62 62)" />
              </svg>
              <div><strong>{{ ov.assets.total }}</strong><small>资产总数</small></div>
            </div>
            <div class="legend">
              <div class="legend-head"><span>资产类型</span><span>在线 / 总数</span></div>
              <div v-for="t in types" :key="t.name"><i :style="{ background:t.color }"></i><span>{{ t.name }}</span><b>{{ t.online }} <em>/ {{ t.total }}</em></b></div>
            </div>
          </div>
          <div v-else class="empty">{{ missing('assets') ? '资产统计暂不可用' : '还没有纳管资产' }}</div>
        </section>
        <section class="card">
          <header><h3>快捷入口</h3></header>
          <div class="quick"><button v-for="q in shortcuts" :key="q[0]" @click="nav(q[0])"><UiIcon :name="q[0]" :size="18"/>{{ q[1] }}</button></div>
        </section>
        <section class="card" v-if="clock">
          <header><h3>平台活动 <small>近 24 小时</small></h3></header>
          <div class="activities">
            <div v-for="entry in activity" :key="entry[0]"><b>{{ missing(activityKeys[entry[0]]) ? '—' : entry[1] }}</b><span>{{ entry[0] }}</span></div>
          </div>
        </section>
        <section v-if="dutyFailed || duty.on_duty?.name" class="card">
          <header><h3>今日值班</h3><button class="link" @click="nav('duty')">查看排班 <UiIcon name="right" :size="14"/></button></header>
          <div v-if="dutyFailed" class="dim">值班信息暂不可用</div>
          <div v-else class="duty">
            <b>{{ duty.on_duty.name }}</b><span v-if="duty.on_duty.phone">{{ duty.on_duty.phone }}</span>
            <span v-if="duty.overridden" class="tag yellow">换班</span>
            <span class="dim">{{ duty.roster }}</span>
          </div>
        </section>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { featEnabled, requiredTier } from '../features' 
import { ref, computed, onActivated, onDeactivated, onBeforeUnmount } from 'vue'
import UiIcon from '../components/UiIcon.vue'
import { can } from '../auth'
import { api } from '../api'

const emptyOv = () => ({
  ts: '', assets: { total: 0, online: 0, offline: 0, by_type: {} },
  alerts: { firing: 0, day: 0, recent: [] }, jobs: { pending: 0, running: 0 },
  services: { total: 0, up: 0, down: 0, ssl_expiring: 0, down_list: [] },
  vulns: { scan_id: null, open_high: 0, open_total: 0, last_scan: null },
  remediation: { active: 0, verified: 0 }, config_changes: { day_changed: 0, recent: [] },
  log_hits: { day: 0, rules: 0 }, waf: { blocked: 0, total: 0 },
  inspection: { score: null, grade: '', at: null }, tokens: { today_total: 0, today_calls: 0 },
  edition: { edition: 'community', license_status: 'none' },
})
const ov = ref<any>(emptyOv())
const moduleKeys:Record<string,string>={hosts:'assets',monitor:'alerts',jobs:'jobs',service:'services',vuln:'vulns',inspection:'inspection',logwatch:'log_hits',waf:'waf'}
const healthLabels:Record<string,string>={assets:'资产',alerts:'告警',jobs:'任务',services:'拨测',vulns:'漏洞',inspection:'巡检',maintenance:'维护窗口',config_changes:'配置变更',log_hits:'日志',waf:'WAF',tokens:'Token',edition:'版本',remediation:'处置'}
const missing=(key:string)=>ov.value.health?.[key]?.ok===false
const unavailable=computed(()=>Object.keys(healthLabels).filter(k=>missing(k)&&!Object.keys(moduleKeys).some(m=>moduleKeys[m]===k&&requiredTier(m))).map(k=>healthLabels[k]))
const duty = ref<any>({})
const clock = ref('')

const scoreCls = computed(() => {
  const s = ov.value.inspection?.score
  if (s == null) return ''
  return s >= 90 ? 'green' : s >= 75 ? 'yellow' : 'red'
})
const typeName = (k: string) => ({ linux: 'Linux', windows: 'Windows', database: '数据库', network: '网络设备' }[k] || k)
const fmtT = (t: string) => t ? new Date(/(Z|[+-]\d\d:\d\d)$/i.test(t) ? t : t + 'Z').toLocaleString('zh-CN', { hour12: false, month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }) : '-'
function fmtNum(n: number): string {
  if (n == null) return '0'
  if (n >= 1e6) return (n / 1e6).toFixed(1) + 'M'
  if (n >= 1e3) return (n / 1e3).toFixed(1) + 'K'
  return String(n)
}

// 需要关注的事项（按优先级聚合各模块的红/黄信号）
const attention = computed(() => {
  const list: any[] = []
  const o = ov.value
  if (o.assets.offline > 0) list.push({ level: 'red', text: `${o.assets.offline} 台资产离线`, to: 'hosts' })
  if (o.alerts.firing > 0) list.push({ level: 'red', text: `${o.alerts.firing} 条告警未处理`, to: 'monitor' })
  if (o.services.down > 0) list.push({ level: 'red', text: `${o.services.down} 个服务不可用`, to: 'service' })
  if (o.vulns.open_high > 0) list.push({ level: 'red', text: `${o.vulns.open_high} 个高危漏洞待修复`, to: 'vuln' })
  if (o.jobs.pending > 0) list.push({ level: 'yellow', text: `${o.jobs.pending} 个任务待审批`, to: 'jobs' })
  if (o.services.ssl_expiring > 0) list.push({ level: 'yellow', text: `${o.services.ssl_expiring} 个证书即将到期`, to: 'service' })
  if (o.config_changes.day_changed > 0) list.push({ level: 'yellow', text: `近 24 小时有 ${o.config_changes.day_changed} 处配置变更`, to: 'backup' })
  return list.filter(a=>!requiredTier(a.to))
})


const destination: Record<string,string> = { hosts:'资产管理', monitor:'监控中心', service:'服务拨测', vuln:'漏洞巡检', jobs:'任务与审批', backup:'配置备份' }
const shortcuts = computed(() => [
  ['chat','AI 控制台'], ['anomaly','巡检与诊断'], ['inspection','全量巡检'],
  ['hosts','资产管理'], ['term','Web 终端'], ['screen','监控大屏'],['files','文件管理'],['kb','知识库'],['scripts','脚本库']
].filter(([k]) => !requiredTier(k) && (k !== 'term' || can('term_open'))).slice(0,6))
const activityKeys:Record<string,string>={'配置变更':'config_changes','今日调用':'tokens','WAF 拦截':'waf','日志命中':'log_hits','处置中':'remediation','今日 Token':'tokens'}
const activity = computed(() => {
  const o = ov.value
  if(requiredTier('jobs'))return [['配置变更',o.config_changes.day_changed],['处置中',o.remediation.active],['今日调用',o.tokens.today_calls],['今日 Token',fmtNum(o.tokens.today_total)]]
  return [['WAF 拦截',o.waf.blocked],['日志命中',o.log_hits.day],['处置中',o.remediation.active],['今日 Token',fmtNum(o.tokens.today_total)]]
})
const metrics = computed(() => {
  const { assets:a, alerts:b, jobs:j, services:s, vulns:v, inspection:i } = ov.value
  return [
    {key:'hosts',icon:'hosts', title:'在线资产',value:a.online,total:a.total,note:a.offline ? a.offline+' 台离线' : (a.total?'在线率 '+Math.round(a.online/a.total*100)+'%':'暂无资产'),noteTone:a.offline?'red':''},
    {key:'monitor',icon:'bell',title:'未处理告警',value:b.firing,tone:b.firing?'red':'',note:'近 24 小时 '+b.day+' 条'},
    {key:'jobs',icon:'jobs',title:'待审批任务',value:j.pending,tone:j.pending?'yellow':'',note:j.running+' 项执行中'},
    {key:'service',icon:'service',title:'正常服务',value:s.up,total:s.total,note:s.ssl_expiring?s.ssl_expiring+' 个证书临期':s.down?s.down+' 个不可用':s.total?'服务拨测':'暂无拨测',noteTone:s.down?'red':s.ssl_expiring?'yellow':''},
    {key:'vuln',icon:'vuln',title:'高危漏洞',value:v.open_high,tone:v.open_high?'red':'',note:'未修复 '+v.open_total+' 个'},
    {key:'inspection',icon:'inspection',title:'巡检健康分',value:i.score??'—',tone:scoreCls.value,note:i.grade||'未巡检'},
    {key:'waf',icon:'waf',title:'WAF 拦截',value:ov.value.waf.blocked,note:'请求总量 '+fmtNum(ov.value.waf.total)},
    {key:'logwatch',icon:'logwatch',title:'日志命中',value:ov.value.log_hits.day,note:'监控规则 '+ov.value.log_hits.rules+' 条'}
  ].filter(m=>!requiredTier(m.key)).slice(0,6)
})
const types = computed(() => {
  const colors = ['#3266d5','#15988b','#7296e9','#e4a148','#8693ac']
  let start = 0
  const entries = Object.entries(ov.value.assets.by_type) as [string, {total:number; online:number}][]
  return entries.filter(([,v])=> v.total>0).sort((a,b)=>b[1].total-a[1].total).map(([k,v],idx,all) => {
    const part = 100*v.total/Math.max(ov.value.assets.total,1)
    const item = { ...v, start, name:typeName(k), color:colors[idx%colors.length], length:part - (all.length>1?Math.min(.8,part/4):0) }
    start += part
    return item
  })
})
const loading = ref(false)
const failed = ref(false)
const dutyFailed = ref(false)
async function load() {
  if (loading.value) return
  loading.value = true
  const status = api.get('/api/dashboard/overview').then(data => {
    if (!data || !['assets','alerts','jobs','services','vulns','inspection','waf','tokens','config_changes','remediation','log_hits'].every(k => data[k] && typeof data[k]==='object') ||
        !Array.isArray(data.alerts.recent) || !Array.isArray(data.config_changes.recent) || !data.assets.by_type)
      throw Error('overview unavailable')
    ov.value = data
    clock.value = (data.ts ? new Date(data.ts.endsWith('Z') ? data.ts : data.ts+'Z') : new Date()).toLocaleTimeString('zh-CN',{hour12:false})
    failed.value = false
  }).catch(() => { failed.value = true })
  const shift = !featEnabled('duty') ? Promise.resolve() : api.get('/api/duty/now').then(data => {
    duty.value = data || {}
    dutyFailed.value = false
  }).catch(() => { dutyFailed.value = true })
  await Promise.all([status, shift])
  loading.value = false
}
function nav(page: string, queue = false) {
  window.dispatchEvent(new CustomEvent('aibotops-nav', { detail: queue ? { queue:page } : page }))
}
let timer: number | undefined
onActivated(() => { load(); timer = window.setInterval(load,20000) })
onDeactivated(() => window.clearInterval(timer))
onBeforeUnmount(() => window.clearInterval(timer))
</script>
<style scoped>
.dash{padding:22px 26px 26px}
.dash-clock,header,.duty,.warning,.att,.item,.go,.empty,.link,.metric-label,.ws-acts button{display:flex;align-items:center}
.dash-clock{gap:5px;font-size:12.5px}
header{justify-content:space-between;gap:10px}
.warning,.kpis,.wait{margin-bottom:17px}
.ws-acts button,.warning button{padding:6px 12px;gap:6px}
.warning{background:#fff6e5;color:#96530c;font-size:13px;padding:12px 15px;border-radius:8px;gap:10px;flex-wrap:wrap}
.warning button{margin-left:auto}
.kpis{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));padding:0;overflow:hidden}
.kpi,.att,.link{border:none;border-radius:0;background:transparent;text-align:left}
.kpi{padding:18px clamp(14px,1.5vw,28px) 16px;position:relative;min-width:0}
.kpi+.kpi::before{content:"";position:absolute;left:0;top:20px;bottom:20px;width:1px;background:var(--line)}
.metric-label{color:#495c76;font-size:13px;gap:7px}
.metric-label svg{color:var(--neon)}
.number{display:block;font:650 30px/1.35 "Segoe UI",system-ui,sans-serif;margin:4px 0;color:var(--text);letter-spacing:-.5px}
.number small{font-size:16px;color:var(--text-dim);font-weight:400}
.metric-note{color:var(--text-dim);font-size:12px}
.red{color:var(--red)}
.yellow{color:var(--yellow)}
.green{color:var(--green)}
.columns{display:grid;grid-template-columns:minmax(0,1.32fr) minmax(370px,1fr);gap:17px;align-items:start}
.column{display:grid;gap:16px;min-width:0}
.column .card{min-width:0;padding:17px 20px}
header{margin-bottom:10px;min-height:25px}
h3{font-size:15.5px;line-height:1.4;font-weight:650}
h3 small,.count{font-size:12px;font-weight:400;color:var(--text-dim);margin-left:6px}
.count{border-radius:5px;background:var(--bg);padding:1px 7px}
.link,.go{gap:4px;font-size:12.5px;color:var(--neon);padding:0}
.go{margin-left:auto;color:var(--text-dim)}
.link:hover{background:transparent!important;text-decoration:underline}
.att,.item{gap:11px;width:100%;padding:10px 0;border-bottom:1px solid var(--line);line-height:1.5}
.att{padding:8px 2px}
.att:last-child,.item:last-child{border:0;padding-bottom:2px}
.att:hover .go{color:var(--neon)}
.signal{display:grid;place-items:center;border-radius:7px;width:28px;height:28px;background:#ffefed;flex:none}
.signal.yellow{background:#fff4e2}
.item{align-items:baseline;font-size:13.5px}
.dot{width:7px;height:7px;flex:none;border-radius:50%;background:#dc5754;align-self:flex-start;margin-top:7px}
.dot.info{background:#5781d5}
.detail{min-width:0;flex:1}
.detail b{overflow-wrap:anywhere;font-weight:600}
.detail p{font-size:12.5px;color:var(--text-dim);overflow:hidden;white-space:nowrap;text-overflow:ellipsis;margin-top:3px}
time{flex:none;color:var(--text-dim);font-size:12px}
.empty{gap:7px;justify-content:center;color:var(--text-dim);font-size:13px;padding:22px 0}
.empty svg{color:var(--green)}
.asset-body{display:flex;align-items:center;gap:clamp(20px,2.4vw,48px);padding:8px 2px 3px}
.donut{width:clamp(114px,10vw,155px);position:relative;flex:none}
.donut svg{display:block;width:100%;height:auto}
.donut div{position:absolute;inset:0;display:grid;align-content:center;justify-items:center}
.donut strong{font:650 26px/1.25 "Segoe UI",sans-serif}
.donut small,.legend-head{font-size:12px;color:var(--text-dim)}
.legend{display:grid;gap:9px;flex:1;font-size:13px}
.legend>div{display:flex;align-items:center;gap:9px}
.legend-head{justify-content:space-between}
.legend i{width:9px;height:9px;border-radius:3px}
.legend b{margin-left:auto;font-weight:600}
.legend em{color:var(--text-dim);font-weight:400;font-style:normal}
.quick{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:9px;padding-top:4px}
.quick button{display:flex;align-items:center;gap:8px;justify-content:center;padding:13px 2px;border-color:var(--border);font-size:13px}
.quick button svg{color:var(--neon)}
.activities{display:grid;grid-template-columns:repeat(4,1fr);padding:6px 0 2px}
.activities div{display:grid;gap:4px;text-align:center}
.activities div+div{border-left:1px solid var(--line)}
.activities b{font:600 21px/1.3 "Segoe UI",sans-serif;overflow-wrap:anywhere}
.activities span,.duty{font-size:12px;color:var(--text-dim)}
.duty{flex-wrap:wrap;gap:10px}
.duty b{font-size:14px;color:var(--text)}
.duty .dim{margin-left:auto}
@media(min-width:1700px){.dash{padding:28px 32px}.column .card{padding:20px 24px}.att,.item{padding-block:12px}.columns,.column{gap:20px}}
@media(max-width:1190px){.kpi{padding:15px 12px}.dash{padding:18px}.column .card{padding:15px}.quick button{font-size:12px;gap:5px}}
@media(max-width:1040px){.kpis{grid-template-columns:repeat(3,1fr)}.kpi:nth-child(n+4){border-top:1px solid var(--line)}.kpi:nth-child(4):before{display:none}.kpi{padding:12px 19px}.number{font-size:26px}.columns{grid-template-columns:minmax(0,1.1fr) minmax(327px,1fr)}.asset-body{gap:13px}.legend{font-size:12px}}
@media(max-width:760px){.columns{grid-template-columns:minmax(0,1fr)}.dash{padding:15px 13px}.kpis,.dash-head{margin-bottom:13px}.sync{gap:8px;font-size:11px}.sync button{font-size:12px;padding:6px 9px}.column{gap:13px}.asset-body{gap:24px}.metric-label,.metric-note{font-size:12px}.metric-label svg{display:none}.kpi{padding:11px 10px}.number{font-size:23px}.number small{font-size:13px}.activities b{font-size:18px}.activities span{font-size:11px}time{font-size:11px}}
@media(max-width:360px){.sync span svg{display:none}.kpis,.quick{grid-template-columns:repeat(2,1fr)}.dash-head{flex-wrap:wrap}.asset-body{gap:10px}.donut{width:94px}}
@media(min-width:761px){.kpis:has(.kpi:nth-child(4):last-child){grid-template-columns:repeat(4,minmax(0,1fr))}.kpis:has(.kpi:nth-child(4):last-child) .kpi{border-top:0}}
@media(max-width:760px){.kpis:has(.kpi:nth-child(4):last-child){grid-template-columns:repeat(2,minmax(0,1fr))}}
</style>
