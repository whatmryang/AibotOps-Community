<template>
  <section class="alert-queue" :class="{ compact }" aria-label="告警事件">
    <header v-if="compact">
      <h3>最近告警 <small>最近 30 条，包含所有状态</small></h3>
      <button class="more" @click="emit('open')">查看未处理 <UiIcon name="right" :size="15"/></button>
    </header>
    <Teleport to="body">
      <dialog ref="drawer" class="evidence" aria-label="告警排障依据" @close="closeEvidence">
        <template v-if="item">
          <div class="ev-head"><b>告警 #{{item.id}} · 排障依据</b><button @click="drawer?.close()">关闭</button></div>
          <h3>{{item.host_name}} · {{item.metric}}</h3>
          <div>{{item.message}}</div>
          <div class="ev-section"><b>AI 初诊</b><p>{{item.ai_diagnosis || (item.ai_diagnosis_status==='pending'?'诊断中':'本条没有初诊结果，可参考下方记录。')}}</p></div>
          <div v-if="evError" role="alert">{{evError}}</div>
          <template v-else-if="ev">
            <div class="ev-section"><b>通知投递 · 最近 10 条</b>
              <div class="ev-muted" v-if="!ev.deliveries?.length">{{item.suppressed ? '本条告警已静默。' : '暂无关联投递记录，无法判断是否送达。'}}</div>
              <p v-for="d in ev.deliveries" :key="d.id">{{d.channel_name}} · {{d.source==='escalation'?'升级通知':'初次通知'}} · {{deliveryState[d.status] || d.status}}<br>
                <small>{{fmt(d.sent_at || d.created_at)}}{{d.next_retry_at ? '　下次重试 '+fmt(d.next_retry_at) : ''}}</small>
                <br v-if="d.error">{{d.error}}
              </p>
            </div>
            <div class="ev-section"><b>触发前 30 分钟</b><p>{{fmt(ev.start)}} 至 {{fmt(ev.end)}}</p>
              <div class="ev-peaks" v-if="ev.samples"><div v-for="(v,key) in ev.peaks" :key="key">
                {{key}}峰值<strong>{{v.peak}}%</strong><small>{{fmt(v.at)}}</small>
              </div></div>
              <div v-if="ev.samples" class="ev-muted">共 {{ev.samples}} 个采样点，最后采样 {{fmt(ev.latest)}}</div>
              <div v-else>这个时间段没有可用采样。</div>
            </div>
            <div class="ev-section"><b>日志命中 {{ev.log_count}} 条 · 配置变更 {{ev.change_count}} 次</b>
              <p v-for="l in ev.logs" :key="'l'+l.id">{{fmt(l.at)}}　日志 #{{l.id}} · 规则 #{{l.rule}} · {{l.count}} 条</p>
              <p v-for="c in ev.changes" :key="'c'+c.id">{{fmt(c.at)}}　配置快照 #{{c.id}}</p>
              <div class="ev-muted">同一主机每类最多展示最近 5 条记录。时间相近只说明有关联，原因仍需核实。</div>
            </div>
          </template>
          <p v-else>正在读取已有监控记录…</p>
        </template>
      </dialog>
    </Teleport>
    <div class="card events">
      <div v-if="!compact" class="filter-row">
        <div class="states" role="group" aria-label="筛选告警状态">
          <button v-for="s in states" :key="s.key" :aria-pressed="status===s.key" @click="choose(s.key)">{{ s.label }}</button>
        </div>
        <button class="reload" :disabled="busy" @click="reload"><UiIcon name="refresh" :size="15"/>刷新</button>
      </div>
      <div v-if="!compact" class="tools">
        <label class="keyword"><UiIcon name="search" :size="16"/>
          <input v-model="query" type="search" aria-label="查找全部告警" placeholder="搜索主机、指标、消息或 #编号"/>
        </label>
        <select v-model="flag" aria-label="告警标记">
          <option value="">全部标记</option><option value="escalated">已升级</option>
          <option value="muted">已静默</option><option value="repeat">重复触发</option>
        </select>
        <label>从 <input type="date" aria-label="开始日期" v-model="fromDay" :max="toDay || undefined"/></label>
        <label>到 <input type="date" aria-label="结束日期" v-model="toDay" :min="fromDay || undefined"/></label>
        <button class="more" v-if="query || flag || fromDay || toDay" @click="clearSearch">清空筛选</button>
        <span class="summary" v-if="loaded">共 {{ total }} 条 · {{ updated }} 更新</span>
      </div>
      <div v-if="failed" class="notice error" role="alert">告警读取失败。{{ loaded ? '保留上次结果，请刷新后再操作。' : '暂时无法判断告警状态。' }}
        <button @click="reload" :disabled="busy">重试</button>
      </div>
      <div v-if="actionError" role="alert" class="notice error">{{ actionError }}</div>
      <div class="scroll">
        <table v-if="pageRows.length">
          <thead><tr><th>触发时间</th><th>主机</th><th>告警内容</th><th>状态</th><th>AI 初诊</th><th>操作</th></tr></thead>
          <tbody>
            <tr v-for="r in pageRows" :key="r.id">
              <td class="when"><time :title="fmt(r.created_at)">{{ fmt(r.created_at) }}</time><span class="dim">#{{ r.id }}</span></td>
              <td class="host">{{ r.host_name || ('#'+r.host_id) }}</td>
              <td class="message">{{ r.message }}
                <div class="marks">
                  <span v-if="r.escalated_count" class="tag yellow">升级 {{ r.escalated_count }} 次</span>
                  <span v-if="r.suppressed" class="tag gray" title="维护窗口或临时静默期内未通知">已静默</span>
                  <span v-if="r.fire_count > 1" class="tag cyan" :title="'最近触发 '+fmt(r.last_fire_at)">触发 {{ r.fire_count }} 次</span>
                </div>
              </td>
              <td><span :class="['tag', r.status==='firing'?'red':r.status==='ack'?'yellow':r.status==='resolved'?'green':'gray']">{{ statusText(r.status) }}</span>
                <div v-if="r.ack_by" class="receipt">{{ r.ack_at ? r.ack_by : '历史确认' }}<br v-if="r.ack_at"/>{{ r.ack_at ? fmt(r.ack_at) : '' }}</div>
              </td>
              <td class="analysis">
                <span v-if="r.ai_diagnosis_status==='pending'" class="dim">诊断中…</span>
                <details v-else-if="r.ai_diagnosis && r.ai_diagnosis.length > 52">
                  <summary>查看初诊</summary><p>{{ r.ai_diagnosis }}</p>
                </details>
                <span v-else>{{ r.ai_diagnosis || '—' }}</span>
                <button class="evidence-link" @click="readEvidence(r)">查看排障依据</button>
              </td>
              <td>
                <button v-if="r.status==='firing'" class="ack" :disabled="failed || pending.has(r.id)"
                  :aria-label="'确认告警 #'+r.id" @click="ack(r.id)">{{ pending.has(r.id) ? '确认中' : '确认' }}</button>
                <span v-else class="dim">—</span>
              </td>
            </tr>
          </tbody>
        </table>
        <p v-else-if="!failed" class="empty dim" role="status">
          {{ !loaded ? '正在加载告警…' : (query || flag) ? '没有符合条件的告警' : '当前范围内没有告警' }}
        </p>
      </div>
      <footer v-if="!compact && pageCount > 1">
        <span>第 {{ page }} / {{ pageCount }} 页</span>
        <button :disabled="page <= 1" @click="move(-1)">上一页</button>
        <button :disabled="page >= pageCount" @click="move(1)">下一页</button>
      </footer>
    </div>
  </section>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onActivated, onDeactivated, onBeforeUnmount, watch, nextTick } from 'vue'
import { api } from '../api'
import UiIcon from './UiIcon.vue'

type AlertRow = {
  ack_at?: string; ack_by?:string; id: number; host_name: string; host_id: number; status: string
  message: string; metric: string; created_at: string; last_fire_at: string
  suppressed: boolean; fire_count: number; escalated_count: number
  ai_diagnosis?: string; ai_diagnosis_status?: string
}

const drawer=ref<HTMLDialogElement|null>(null)
const item=ref<AlertRow|null>(null), ev=ref<any>(null), evError=ref('')
let evSeq=0
function closeEvidence(){evSeq++;item.value=null;ev.value=null;evError.value=''}
async function readEvidence(row:AlertRow){
  const n=++evSeq
  item.value=row
  ev.value=null
  evError.value=''
  drawer.value?.showModal()
  try{
    const result=await api.get('/api/monitor/alerts/'+row.id+'/evidence')
    if(!result || result.alert_id!==row.id)throw Error()
    if(n===evSeq)ev.value=result
  }catch{if(n===evSeq)evError.value='关联记录暂不可用，请稍后再试。'}
}
onDeactivated(()=>drawer.value?.close())
const props = defineProps<{compact:boolean}>()
const emit = defineEmits<{open:[]}>()
const states = [
  { key:'firing', label:'未处理' }, { key:'ack', label:'已确认' },
  { key:'resolved', label:'已恢复' }, { key:'', label:'全部状态' }
]
const statusText = (s:string) => states.find(v=>v.key===s && s)?.label || '未知'
const total=ref(0),fromDay=ref(''),toDay=ref('')
const SIZE = 20
const status = ref('firing')
const query = ref('')
const flag = ref('')
const rows = ref<AlertRow[]>([])
const loaded = ref(false)
const busy = ref(false)
const failed = ref(false)
const updated = ref('')
const pending = ref(new Set<number>())
const actionError = ref('')
const page = ref(1)
const pageCount=computed(()=>Math.max(1,Math.ceil(total.value/SIZE)))
const pageRows=rows
let debounce:number|undefined
watch([query,flag,fromDay,toDay],()=>{
  page.value=1
  rows.value=[]
  total.value=0
  loaded.value=false
  seq++
  busy.value=false
  window.clearTimeout(debounce)
  debounce=window.setTimeout(reload,280)
},{flush:'sync'})
const deliveryState:Record<string,string>={ok:'渠道已接受',sent_retry:'补发已接受',failed:'投递失败',retrying:'重试中'}
const fmt = (t:string) => {
  if (!t) return '—'
  const date = new Date(/(Z|[+-]\d\d:?\d\d)$/i.test(t) ? t : t+'Z')
  return Number.isNaN(date.getTime()) ? '—' : date.toLocaleString('zh-CN',{hour12:false})
}

let seq = 0
let active = false
let timer: number | undefined
async function reload() {
  if (!active) return
  const id = ++seq
  busy.value = true
  const state = props.compact ? '' : status.value
  const params=new URLSearchParams({limit:String(props.compact?30:SIZE)})
  if(!props.compact){
    params.set('page',String(page.value))
    if(query.value.trim())params.set('search',query.value.trim())
    if(flag.value)params.set('flag',flag.value)
    if(fromDay.value)params.set('since',new Date(fromDay.value+'T00:00:00').toISOString())
    if(toDay.value){ const end=new Date(toDay.value+'T00:00:00');end.setDate(end.getDate()+1);params.set('until',end.toISOString()) }
  }
  if (state) params.set('status', state)
  try {
    const res = await api.get('/api/monitor/alerts?' + params.toString())
    const data=props.compact ? res : res?.items
    if (id !== seq) return
    if (!Array.isArray(data) || data.some(r=>!r || r.id==null || (state && r.status !== state))) throw Error('invalid response')
    if(!props.compact){
      if(!Number.isInteger(res.total)||!Number.isInteger(res.page))throw Error('invalid pagination')
      total.value=res.total
      page.value=res.page
    }
    rows.value = data
    updated.value = new Date().toLocaleTimeString('zh-CN',{ hour12:false })
    loaded.value = true
    failed.value = false
    actionError.value = ''
  } catch {
    if (id === seq) failed.value = true
  } finally {
    if (id === seq) busy.value = false
  }
}
function choose(next:string) {
  if (status.value === next) return
  status.value = next
  reset()
}
function clearSearch(){query.value='';flag.value='';fromDay.value='';toDay.value=''}
function reset() {
  clearSearch()
  window.clearTimeout(debounce)
  total.value=0
  page.value=1
  loaded.value=false
  rows.value=[]
  actionError.value=''
  failed.value=false
  void reload()
}
function focusQueue() {
  status.value = 'firing'
  reset()
}
function move(delta:number) {
  page.value = Math.max(1, Math.min(pageCount.value, page.value + delta))
  rows.value=[];loaded.value=false;void reload()
  nextTick(() => document.querySelector('.alert-queue .filter-row')?.scrollIntoView({ block:'nearest' }))
}
async function ack(id:number) {
  if (pending.value.has(id) || failed.value) return
  pending.value.add(id)
  try {
    await api.post('/api/monitor/alerts/'+id+'/ack')
    if (active) await reload()
  } catch {
    actionError.value = '告警 #'+id+' 的确认结果未知，请先刷新核对。'
  } finally {
    pending.value.delete(id)
  }
}
function start() {
  if (active) return
  active = true
  nextTick(() => { if (active && !busy.value) void reload() })
  timer = window.setInterval(() => { if (!busy.value && !document.hidden) void reload() }, 30000)
}
function stop() {
  active = false
  seq++
  busy.value = false
  window.clearInterval(timer)
  window.clearTimeout(debounce)
}
onMounted(start)
onActivated(start)
onDeactivated(stop)
onBeforeUnmount(stop)
watch(() => props.compact, focusQueue)
defineExpose({ focusQueue, reload })
</script>
<style scoped>
.alert-queue{min-width:0}
header,.filter-row,.states,.tools,.reload,.more,.notice,footer,.keyword,.marks{display:flex;align-items:center;gap:9px;flex-wrap:wrap}
header,.filter-row{justify-content:space-between}
header{margin:22px 0 10px}
small,.summary,footer,.when,.analysis{color:var(--text-dim);font-size:12px;font-weight:400}
small{margin-left:6px}
h3{font-size:15px}
.events.card{padding:0;overflow:hidden}
.filter-row,.tools,footer{padding:13px 17px;border-bottom:1px solid var(--line)}
.states{gap:4px}
.states button,.more{color:var(--text-dim);padding:6px 13px;border-color:transparent}
.states button[aria-pressed=true]{color:var(--neon);background:var(--neon-dim);font-weight:600}
.more{color:var(--neon);background:transparent;padding:3px;gap:4px}
.reload,footer button,.tools select,.notice button{padding:6px 12px}
.keyword{border:1px solid var(--control);border-radius:7px;padding:0 10px;color:var(--text-dim);flex:0 1 310px;min-width:0;flex-wrap:nowrap}
.keyword:focus-within{border-color:var(--neon)}
.keyword input{flex:1;min-width:0;padding:6px 0;border:none;outline:0;box-shadow:none}
.summary{margin-left:auto}
.notice{color:#92500b;background:#fff7e8;padding:10px 18px;font-size:13px}
.notice:not(.error){flex-wrap:nowrap;align-items:flex-start}
.notice svg{flex:none;margin-top:3px}
.notice.error{background:#fff3f1;color:var(--red)}
.scroll{overflow-x:auto}
table{min-width:785px}
td,th{padding:12px 14px}
th:first-child,td:first-child{padding-left:20px}
td{overflow-wrap:anywhere;vertical-align:top}
.when{width:155px;white-space:nowrap}
.when span{display:block;margin-top:3px}
.host{width:16%;font-weight:600}
.message,.analysis p{white-space:pre-wrap}
.message{min-width:195px}
.analysis{width:22%}
summary{cursor:pointer;color:var(--neon)}
.analysis p{margin-top:7px;max-height:240px;overflow:auto}
.marks{gap:6px}
.marks .tag{font-size:11px;margin-top:6px}
.ack{padding:5px 12px;white-space:nowrap;color:var(--neon)}
.empty{padding:35px;text-align:center}
footer{border:0;border-top:1px solid var(--line);justify-content:flex-end}
@media(max-width:780px){
  .filter-row,.tools{padding:11px 12px}
  .states{gap:1px}
  .states button{padding:7px 8px}
  .keyword{flex:1 1 100%}
  .summary{margin-left:0}
  .reload{padding:6px 9px}
  table,tbody,tr,td{display:block;min-width:0;width:100%}
  thead{display:none}
  tr{padding:13px 14px;display:grid;grid-template-columns:1fr auto;align-items:center;border-bottom:1px solid var(--line);gap:7px 10px}
  td,td:first-child{padding:0;border:none}
  .when,.host,.message,.analysis{width:auto;min-width:0}
  .when,.message,.analysis{grid-column:1/-1}
  .when span{display:inline;margin-left:10px}
  .host{grid-row:2;font-size:14px}
  td:nth-child(4){grid-row:2;grid-column:2}
  td:last-child{justify-self:end;grid-column:2}
  .analysis{grid-column:1}
  .analysis:has(details[open]){grid-column:1/-1}
  .ack{padding:7px 13px}
  .alert-queue .events.card{padding:0}
}
.receipt{font-size:11px;color:var(--text-dim);margin-top:4px;overflow-wrap:anywhere}
.tools label{font-size:12px;color:var(--text-dim)}
.tools input[type=date]{width:142px;max-width:100%;font-size:12px}
@media(max-width:600px){
.tools{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.tools .keyword,.tools .summary{grid-column:1/-1;min-width:0}
.tools select{grid-column:1/-1;width:100%}
.tools label:not(.keyword){display:flex;align-items:center;gap:4px}
.tools input[type=date]{width:100%;flex:1;min-width:0;padding:6px}
}
.evidence-link{display:block;margin:5px 0 0;padding:0;border:none;color:var(--neon);background:none;font-size:12px}
.evidence{margin:0 0 0 auto;width:min(580px,100vw);height:100dvh;max-width:100vw;max-height:100dvh;color:var(--text);background:var(--panel);border:0;border-left:1px solid var(--border);border-radius:14px 0 0 14px;box-shadow:-8px 0 32px #0f172a28;padding:22px;overflow:auto;font-size:14px;line-height:1.7;overflow-wrap:anywhere}
@media(max-width:760px){.evidence{width:100vw;border-radius:0;border-left:0;padding:16px}}
.evidence::backdrop{background:#091d3b55}
.ev-head{display:flex;justify-content:space-between;align-items:center;margin-bottom:18px;font-size:16px}
.ev-section{border-top:1px solid var(--border);padding:16px 0;margin-top:12px}
.ev-section p{white-space:pre-wrap;margin:6px 0;font-size:13px}
.ev-peaks{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin:12px 0}
.ev-peaks div{padding:9px;border-radius:8px;background:var(--bg);font-size:12px}
.ev-peaks strong{display:block;font-size:19px;color:var(--neon)}.ev-muted,.ev-peaks small{font-size:12px;color:var(--text-dim)}
</style>
