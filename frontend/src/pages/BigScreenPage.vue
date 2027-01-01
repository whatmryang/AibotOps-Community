<template>
  <div class="screen" ref="screenEl">
    <!-- 顶栏 -->
    <header>
      <div class="h-left">
        <span class="logo">{{ brandName }}</span>
        <span class="sub">智能运维监控中心</span>
      </div>
      <div class="h-mid" v-if="loaded">
        <span class="big-num" :class="{ bad: downHosts > 0 }">{{ hosts.length }}</span><span class="lab">资产</span>
        <span class="big-num green">{{ onlineHosts }}</span><span class="lab">在线</span>
        <span class="big-num" :class="downHosts ? 'red' : ''">{{ downHosts }}</span><span class="lab">离线</span>
        <span class="big-num" :class="firingAlerts ? 'red blink' : ''">{{ firingAlerts }}</span><span class="lab">告警</span>
        <template v-if="featEnabled('service_checks')"><span class="big-num" :class="downServices ? 'red' : 'green'">{{ upServices }}/{{ upServices + downServices }}</span><span class="lab">服务</span></template>
      </div>
      <div class="h-right">
        <span class="clock mono">{{ clock }}</span>
        <button type="button" class="exit" @click="exitFull" title="退出大屏" aria-label="退出大屏">✕</button>
      </div>
    </header>

    <div v-if="problems.length" class="feed-error" role="alert">{{problems.join('、')}}刷新失败。{{loaded?'部分数据可能已过期。':'暂时无法判断运行状态。'}}<button @click="loadAll" :disabled="refreshing">重试</button></div>
    <div v-else-if="!loaded" role="status" class="empty">正在读取监控数据…</div>
    <!-- 主体三列 -->
    <div v-if="loaded" class="body">
      <!-- 左列：告警流 -->
      <section class="col">
        <div class="panel grow">
          <div class="p-head">实时告警</div>
          <div class="alert-flow">
            <div v-for="a in alerts" :key="a.id" class="al" :class="a.status">
              <div class="al-t mono">{{ fmtT(a.created_at) }}</div>
              <div class="al-m">{{ a.host_name }} · {{ a.message }}</div>
              <div v-if="a.status === 'firing'" class="al-s red">未处理</div>
              <div v-else class="al-s dim">{{ a.status === 'ack' ? '已确认' : '已恢复' }}</div>
            </div>
            <div v-if="!alerts.length" class="dim empty">当前没有告警</div>
          </div>
        </div>
        <div class="panel" v-if="featEnabled('service_checks')">
          <div class="p-head">服务拨测</div>
          <div class="svc-list">
            <div v-for="s in services" :key="s.id" class="svc">
              <span class="dot" :class="s.last_status === 'up' ? 'g' : s.last_status === 'down' ? 'r blink' : ''"></span>
              <span class="svc-n">{{ s.name }}</span>
              <span class="mono dim svc-l">{{ s.last_latency_ms != null ? s.last_latency_ms + 'ms' : '-' }}</span>
            </div>
            <div v-if="!services.length" class="dim empty small">{{problems.includes('服务拨测')?'数据暂不可用':'未配置拨测'}}</div>
          </div>
        </div>
      </section>

      <!-- 中列：主机卡片矩阵 -->
      <section class="col wide">
        <div class="panel grow">
          <div class="p-head">主机健康 <span class="dim small">（每60秒采集）</span></div>
          <div v-if="!hosts.length" class="dim empty">暂无主机，请先在主机管理添加资产</div>
          <div class="host-grid" v-else>
            <div v-for="h in hosts" :key="h.host_id" class="hc" :class="{ bad: h.firing_alerts > 0, off: h.status !== 'online' }">
              <div class="hc-n">{{ h.name }}</div>
              <div class="hc-bars">
                <div class="bar-row"><span class="bl">CPU</span><div class="bar"><i :style="{ width: (h.cpu || 0) + '%' }" :class="barCls(h.cpu)"></i></div><span class="bv mono">{{ Math.round(h.cpu ?? 0) }}</span></div>
                <div class="bar-row"><span class="bl">内存</span><div class="bar"><i :style="{ width: (h.mem || 0) + '%' }" :class="barCls(h.mem)"></i></div><span class="bv mono">{{ Math.round(h.mem ?? 0) }}</span></div>
                <div class="bar-row"><span class="bl">磁盘</span><div class="bar"><i :style="{ width: (h.disk || 0) + '%' }" :class="barCls(h.disk)"></i></div><span class="bv mono">{{ Math.round(h.disk ?? 0) }}</span></div>
              </div>
              <div class="hc-f mono dim">↓{{ fmtNet(h.net_rx_kb) }} ↑{{ fmtNet(h.net_tx_kb) }} · 负载{{ h.load1 ?? '-' }}</div>
              <div v-if="h.firing_alerts" class="hc-alarm blink">⚠ {{ h.firing_alerts }}</div>
            </div>
          </div>
        </div>
      </section>

      <!-- 右列：选中主机曲线 + WAF + 任务 -->
      <section class="col">
        <div class="panel">
          <div class="p-head">{{ focusHost?.name || '—' }} · 60分钟趋势
            <span class="host-sw">
              <a v-for="h in hosts.slice(0, 5)" :key="h.host_id" :class="{ on: focusHost?.host_id === h.host_id }" @click="pickHost(h.host_id)">{{ h.name.slice(0, 4) }}</a>
            </span>
          </div>
          <LineChart v-if="metrics.length" :series="chartSeries" unit="%" :labels="chartLabels" />
          <div v-else class="dim empty small">{{problems.includes('主机趋势')?'趋势暂不可用':focusHost?'暂无采样数据':'暂无主机'}}</div>
        </div>
        <div class="panel" :class="{grow:!featEnabled('team_jobs')}">
          <div class="p-head">WAF 拦截 · 近 24 小时</div>
          <div class="waf-num mono">{{ wafBlocked }}</div>
          <div class="waf-top">
            <div v-for="(t, i) in wafTop" :key="i" class="wt">
              <span class="mono">{{ t.ip }}</span><span class="red mono">×{{ t.count }}</span>
            </div>
            <div v-if="!wafTop.length" class="dim empty small">{{problems.includes('WAF')?'数据暂不可用':'近 24 小时无来源记录'}}</div>
          </div>
        </div>
        <div class="panel grow" v-if="featEnabled('team_jobs')">
          <div class="p-head">最近任务</div>
          <div class="job-list">
            <div v-for="j in jobs" :key="j.id" class="jb">
              <span class="tag" :class="jobCls(j.status)">{{ jobLabel(j.status) }}</span>
              <span class="jb-s mono">{{ (j.script || '').slice(0, 34) }}</span>
            </div>
            <div v-if="!jobs.length" class="dim empty small">{{problems.includes('任务')?'数据暂不可用':'暂无任务'}}</div>
          </div>
        </div>
      </section>
    </div>
  </div>
</template>

<script setup lang="ts">
import {featEnabled} from '../features'
import { ref, computed, onMounted } from 'vue'
import { usePagePolling } from '../usePagePolling'
import { api } from '../api'
import { brand } from '../brand'
import LineChart from '../components/LineChart.vue'

const emit = defineEmits(['exit'])
const screenEl = ref<HTMLElement | null>(null)
const clock = ref('')
const hosts = ref<any[]>([])
const alerts = ref<any[]>([])
const services = ref<any[]>([])
const jobs = ref<any[]>([])
const metrics = ref<any[]>([])
const wafBlocked = ref<number|string>('—')
const wafTop = ref<any[]>([])
const focusId = ref<number | null>(null)

const brandName = computed(() => brand.name || 'AibotOps')
const onlineHosts = computed(() => hosts.value.filter(h => h.status === 'online').length)
const downHosts = computed(() => hosts.value.filter(h => h.status !== 'online').length)
const firingAlerts = computed(() => alerts.value.filter(a => a.status === 'firing').length)
const upServices = computed(() => services.value.filter(s => s.last_status === 'up').length)
const downServices = computed(() => services.value.filter(s => s.last_status === 'down').length)
const focusHost = computed(() => hosts.value.find(h => h.host_id === focusId.value) || hosts.value[0])

const chartLabels = computed(() => metrics.value.map(m => {
  if (!m.ts) return ''
  const d = new Date(m.ts.endsWith('Z') || m.ts.includes('+') ? m.ts : m.ts + 'Z')
  return d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', hour12: false })
}))
const chartSeries = computed(() => [
  { name: 'CPU%', color: '#22d3ee', points: metrics.value.map(m => m.cpu) },
  { name: '内存%', color: '#a78bfa', points: metrics.value.map(m => m.mem) },
  { name: '磁盘%', color: '#fbbf24', points: metrics.value.map(m => m.disk) },
])

const barCls = (v: number | null) => (v ?? 0) >= 90 ? 'red' : (v ?? 0) >= 75 ? 'yellow' : 'green'
const fmtNet = (kb: number | null) => kb == null ? '-' : kb >= 1024 ? (kb / 1024).toFixed(1) + 'M' : Math.round(kb) + 'K'
const fmtT = (t: string) => t ? new Date(t + 'Z').toLocaleTimeString('zh-CN', { hour12: false }) : ''
const jobLabel = (s: string) => ({ pending: '待审批', approved: '已批准', running: '执行中', done: '完成', failed: '失败', rejected: '拒绝' }[s] || s)
const jobCls = (s: string) => ({ pending: 'yellow', running: 'cyan', done: 'green', failed: 'red' }[s] || 'gray')

const loaded=ref(false),refreshing=ref(false),problems=ref<string[]>([])
async function loadAll() {
  if(refreshing.value)return
  refreshing.value=true
  const failed:string[]=[]
  try {
    const [ov, al, sv, jb] = await Promise.all([
      api.get('/api/monitor/overview'),
      api.get('/api/monitor/alerts?limit=20'),
      featEnabled('service_checks') ? api.get('/api/services').catch(() => {failed.push('服务拨测');return services.value}) : [],
      featEnabled('team_jobs') ? api.get('/api/exec/jobs?limit=8').catch(() => {failed.push('任务');return jobs.value}) : [],
    ])
    hosts.value = ov; alerts.value = al; services.value = sv; jobs.value = jb
    loaded.value=true
    if (!ov.some((h:any)=>h.host_id===focusId.value))focusId.value=ov[0]?.host_id??null
    if(!focusId.value)metrics.value=[]
    if (focusId.value) {
      metrics.value = await api.get(`/api/monitor/metrics/${focusId.value}?minutes=60`).catch(() => {failed.push('主机趋势');return []})
    }
    const ws = await api.get('/api/waf/stats').catch(() => null)
    if (!ws)failed.push('WAF')
    if (ws) { wafBlocked.value = ws.blocked_24h ?? 0; wafTop.value = (ws.top_ips || []).slice(0, 5) }
  } catch { failed.push('资产与告警') }
  finally{problems.value=failed;refreshing.value=false}
}

function pickHost(id: number) {
  if(refreshing.value||id===focusId.value)return
  focusId.value=id;metrics.value=[];loadAll()
}

async function exitFull() {
  try { if (document.fullscreenElement) await document.exitFullscreen() } catch { /* */ }
  emit('exit')
}

function enterFull() {
  screenEl.value?.requestFullscreen?.().catch(() => { /* 用户手势限制时静默 */ })
}

usePagePolling(loadAll, 30000)
usePagePolling(() => { clock.value = new Date().toLocaleString('zh-CN', { hour12: false }) }, 1000)
onMounted(enterFull)
</script>

<style scoped>
.screen { --panel:#14233c; --panel-2:#1c304f; --bg:#0b1425; --bg-soft:#102037; --text:#e3ecfa; --text-dim:#a6b8d4; --neon:#77bbff; --red:#ff8586; --green:#46dcb0; --yellow:#f5c571; --border:#294062; color-scheme:dark; position: fixed; inset: 0; z-index: 100; background: radial-gradient(ellipse at 50% -20%, #0d1b33 0%, #060a14 60%);
  display: flex; flex-direction: column; color: #dbe4f3; font-size: 14px; }
header { display: flex; align-items: center; padding: 14px 26px; border-bottom: 1px solid #1c2b4a;
  background: linear-gradient(180deg, rgba(20,35,66,.6), transparent); }
.h-left { display: flex; align-items: baseline; gap: 12px; }
.logo { font-size: 22px; font-weight: 800; color: #22d3ee; text-shadow: 0 0 18px rgba(34,211,238,.5); letter-spacing: 1px; }
.sub { font-size: 13px; color: #7c8aa5; letter-spacing: 3px; }
.h-mid { flex: 1; display: flex; align-items: baseline; justify-content: center; gap: 10px; }
.big-num { font-size: 30px; font-weight: 800; font-family: Consolas, monospace; color: #e6edf9; }
.big-num.green { color: #34d399; } .big-num.red { color: #f87171; text-shadow: 0 0 14px rgba(248,113,113,.6); }
.lab { font-size: 11px; color: #7c8aa5; margin-right: 18px; }
.h-right { display: flex; align-items: center; gap: 14px; }
.clock { font-size: 15px; color: #8aa3c8; }
.exit { cursor: pointer; color: #7c8aa5; font-size: 16px; padding: 4px 8px; border: 1px solid #2b3c5e; border-radius: 6px; }
.exit:hover { color: #f87171; border-color: #f87171; }
.body { flex: 1; display: grid; grid-template-columns: 1fr 1.6fr 1fr; gap: 14px; padding: 14px 20px; min-height: 0; }
.col { display: flex; flex-direction: column; gap: 14px; min-height: 0; }
.panel { background: rgba(13,22,40,.72); border: 1px solid #1c2b4a; border-radius: 12px; padding: 12px 14px;
  display: flex; flex-direction: column; min-height: 0; overflow: hidden; }
.panel.grow { flex: 1; }
.p-head { font-size: 13px; color: #8aa3c8; margin-bottom: 10px; display: flex; align-items: center; gap: 8px; letter-spacing: 1px; }
.host-sw { margin-left: auto; display: flex; gap: 4px; }
.host-sw a { font-size: 10px; padding: 1px 7px; border-radius: 8px; border: 1px solid #2b3c5e; cursor: pointer; color: #7c8aa5; }
.host-sw a.on { color: #22d3ee; border-color: rgba(34,211,238,.5); }
/* 告警流 */
.alert-flow { overflow-y: auto; flex: 1; display: flex; flex-direction: column; gap: 7px; }
.al { border-left: 3px solid #f87171; background: rgba(248,113,113,.06); border-radius: 0 8px 8px 0; padding: 7px 10px; }
.al.resolved { border-left-color: #34d399; opacity: .5; }
.al.ack { border-left-color: #fbbf24; opacity: .7; }
.al-t { font-size: 10px; color: #7c8aa5; }
.al-m { font-size: 12px; line-height: 1.5; margin: 2px 0; word-break: break-all; }
.al-s { font-size: 10.5px; }
.red { color: #f87171; } .green { color: #34d399; }
/* 服务拨测 */
.svc-list { display: flex; flex-direction: column; gap: 6px; max-height: 170px; overflow-y: auto; }
.svc { display: flex; align-items: center; gap: 8px; font-size: 12.5px; }
.svc-n { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.svc-l { font-size: 11px; }
.dot { width: 8px; height: 8px; border-radius: 50%; background: #3b4a6b; flex-shrink: 0; }
.dot.g { background: #34d399; box-shadow: 0 0 8px rgba(52,211,153,.6); }
.dot.r { background: #f87171; box-shadow: 0 0 8px rgba(248,113,113,.7); }
/* 主机矩阵 */
.host-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(215px, 1fr)); gap: 10px; overflow-y: auto; flex: 1; }
.hc { position: relative; background: rgba(10,17,32,.8); border: 1px solid #1c2b4a; border-radius: 10px; padding: 10px 12px; }
.hc.bad { border-color: rgba(248,113,113,.55); box-shadow: 0 0 16px rgba(248,113,113,.15); }
.hc.off { opacity: .45; }
.hc-n { font-size: 13.5px; font-weight: 700; margin-bottom: 8px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.hc-bars { display: flex; flex-direction: column; gap: 5px; }
.bar-row { display: flex; align-items: center; gap: 6px; }
.bl { font-size: 10px; color: #7c8aa5; width: 26px; }
.bar { flex: 1; height: 7px; background: #101c33; border-radius: 4px; overflow: hidden; }
.bar i { display: block; height: 100%; border-radius: 4px; transition: width .6s; }
.bar i.green { background: linear-gradient(90deg, #059669, #34d399); }
.bar i.yellow { background: linear-gradient(90deg, #d97706, #fbbf24); }
.bar i.red { background: linear-gradient(90deg, #dc2626, #f87171); }
.bv { font-size: 10.5px; width: 24px; text-align: right; color: #8aa3c8; }
.hc-f { font-size: 10px; margin-top: 7px; }
.hc-alarm { position: absolute; top: 8px; right: 10px; font-size: 12px; color: #f87171; font-weight: 700; }
/* WAF */
.waf-num { font-size: 34px; font-weight: 800; color: #fbbf24; text-shadow: 0 0 16px rgba(251,191,36,.35); }
.waf-top { display: flex; flex-direction: column; gap: 3px; margin-top: 6px; }
.wt { display: flex; justify-content: space-between; font-size: 11.5px; color: #8aa3c8; }
/* 任务 */
.job-list { display: flex; flex-direction: column; gap: 6px; overflow-y: auto; flex: 1; }
.jb { display: flex; align-items: center; gap: 8px; }
.jb-s { font-size: 11px; color: #8aa3c8; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tag { font-size: 9.5px; padding: 1px 7px; border-radius: 4px; flex-shrink: 0; }
.tag.green { background: rgba(52,211,153,.15); color: #34d399; }
.tag.cyan { background: rgba(34,211,238,.15); color: #22d3ee; }
.tag.yellow { background: rgba(251,191,36,.15); color: #fbbf24; }
.tag.red { background: rgba(248,113,113,.15); color: #f87171; }
.tag.gray { background: #1f2c47; color: #7c8aa5; }
.empty { text-align: center; padding: 18px; }
.small { font-size: 11px; }
.dim { color: #7c8aa5; }
.mono { font-family: Consolas, monospace; }
.blink { animation: bk 1.3s infinite; }
@keyframes bk { 50% { opacity: .4; } }

.exit{background:transparent;color:#c6d7ee;min-width:36px;min-height:36px}
.screen .p-head{font-weight:600;letter-spacing:0;color:#c6d8ef}
.screen .p-head:before{content:'';height:13px;width:3px;background:#4da7ff;border-radius:3px}
.screen .feed-error{color:#ffcb8a;background:#482e24;padding:8px 16px;font-size:13px}
.screen .feed-error button{margin-left:10px;color:#e7edf8}
.screen .lab,.screen .sub,.screen .dim{color:#9fb1ca}
.col{min-width:0}
@media(max-width:1200px){.sub{display:none}.lab{margin-right:6px}.h-mid{gap:6px}.clock{font-size:12px}header{padding:12px 16px}}
@media(max-width:960px),(max-height:560px){
 .screen{display:block;overflow:auto}
 .screen header{position:sticky;top:0;z-index:2;background:#101d33;justify-content:space-between;flex-wrap:wrap;gap:8px;padding:10px 14px}
 .screen .body{grid-template-columns:minmax(0,1fr);gap:12px;padding:12px}
 .screen .col{gap:12px}
 .screen .panel,.screen .panel.grow{flex:0 0 auto;overflow:visible}
 .screen .panel .empty{padding:18px 4px}
 .screen .h-mid{flex:1 0 100%;order:3;display:grid;grid-auto-flow:column;grid-template-rows:auto auto;grid-auto-columns:minmax(0,1fr);gap:0 4px;text-align:center}
 .screen .lab{margin:0;font-size:12px}.screen .big-num{font-size:clamp(17px,5vw,24px);overflow-wrap:anywhere}
 .screen .logo{font-size:18px;letter-spacing:0;text-shadow:none}.h-right{gap:8px}.screen .h-left{max-width:46%;overflow-wrap:anywhere}
 .screen .host-grid{grid-template-columns:repeat(auto-fit,minmax(min(214px,100%),1fr));max-height:60dvh}
 .screen .alert-flow,.screen .job-list{max-height:310px}
 .screen .p-head,.screen .host-sw{flex-wrap:wrap;overflow-wrap:anywhere}
}
@media(max-width:365px){.h-right .clock{display:none}}
</style>
