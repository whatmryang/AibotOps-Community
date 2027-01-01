<template>
  <div class="page">
    <div class="top">
      <h2>审计日志</h2>
      <div>
        <button :class="{ active: view === 'logs' }" @click="view='logs';load()">明细</button>
        <button :class="{ active: view === 'stats' }" @click="openStats">统计分析</button>
        <button v-if="view === 'logs' && canExport" @click="exportCsv" :disabled="!total||loading||!!error||qs()!==applied||exporting" title="按当前筛选条件导出审计明细">导出当前筛选明细（CSV）</button>
      </div>
    </div>

    <p class="notice" v-if="error" role="alert">{{error}} <button @click="view==='logs'?load():loadStats()">重试</button></p>
    <p class="dim small" v-if="view==='logs'">{{scopeLabel}} · 北京时间 · 导出限 5 万条</p>
    <p class="dim small" v-else>统计当前可见范围内的全部操作，不沿用明细筛选。</p>
    <template v-if="view === 'logs'">
      <div class="filters">
        <button v-if="targetUser" class="active" @click="targetUser='';load()">账号 #{{targetUser}} 的变更记录 ×</button>
        <button :class="{ active: actor === '' }" @click="actor = ''; load()">全部</button>
        <button :class="{ active: actor === 'human' }" @click="actor = 'human'; load()">人工操作</button>
        <button :class="{ active: actor === 'ai' }" @click="actor = 'ai'; load()">AI 操作</button>
        <button :class="{ active: actor === 'system' }" @click="actor = 'system'; load()">系统</button>
        <select v-model="action" @change="load()">
          <option value="">全部操作类型</option>
          <option v-for="a in actions" :key="a" :value="a">{{ a }}</option>
        </select>
        <input v-model.trim="who" maxlength="64" placeholder="执行者" @keyup.enter="load()"/>
        <input v-model.trim="kw" placeholder="操作或对象" @keyup.enter="load()" style="width:190px" />
        <span class="dim small">日期</span>
        <input v-model="start" type="date" @change="load()" />
        <span class="dim small">至</span>
        <input v-model="end" type="date" @change="load()" />
        <button @click="resetFilters">✕ 清空</button>
        <button @click="load()">查询</button>
        <span class="dim small count">{{loading?'读取中…':qs()!==applied?'条件已更改，请查询':'共 '+total+' 条'}}</span>
      </div>
      <div class="pager">
        <button :disabled="loading||page<=1||qs()!==applied" @click="load(page-1,true)">上一页</button>
        <span>第 {{page}} / {{Math.max(1,Math.ceil(total/50))}} 页</span>
        <button :disabled="loading||page*50>=total||qs()!==applied" @click="load(page+1,true)">下一页</button>
      </div>
      <div class="card list8">
        <div class="auditRow dim small labels"><span>时间 / 编号</span><span>执行者</span><span>操作</span><span>对象</span><span>详情</span></div>
        <details v-for="l in logs" :key="l.id">
          <summary class="auditRow">
            <span class="mono">{{fmt(l.ts)}} <small class="dim">#{{l.id}}</small></span>
            <span><span :class="['tag',actorCls(l.actor_type)]">{{l.actor_type==='ai'?'AI':l.actor_type==='human'?'人工':'系统'}}</span>{{l.user_id}}</span>
            <span class="mono act">{{l.action}}</span><span>{{l.target||'—'}}</span>
            <span class="dim detail">{{l.detail||'展开查看'}} </span>
          </summary>
          <section>记录 #{{l.id}} · 组织 #{{l.org_id||'—'}} · {{l.action}}<p>对象 {{l.target||'—'}}</p><p>{{l.detail||'无附加信息'}}</p>
            <button @click="action=l.action;load()">同类操作</button>
            <button v-if="l.user_id" @click="who=l.user_id;load()">按执行者筛选</button>
          </section>
        </details>
        <div v-if="!logs.length&&!loading&&!error" class="dim empty">暂无匹配记录</div>
      </div>
    </template>
    <!-- 统计视图 -->
    <template v-else>
      <div class="card">
        <div class="st-head">
          <b>操作量趋势（近{{ statsDays }}天）</b>
          <span class="days-pick">
            <a v-for="d in [7, 14, 30, 90]" :key="d" :class="{ on: statsDays === d }" @click="statsDays = d; loadStats()">{{ d }}天</a>
          </span>
        </div>
        <div class="stat-kpis">
          <div class="sk"><b>{{ st.total }}</b><span class="dim">总操作</span></div>
          <div class="sk"><b class="purple">{{ st.by_actor_type.ai }}</b><span class="dim">AI 发起</span></div>
          <div class="sk"><b class="cyan2">{{ st.by_actor_type.human }}</b><span class="dim">人工</span></div>
          <div class="sk"><b>{{ st.by_actor_type.system }}</b><span class="dim">⚙ 系统</span></div>
        </div>
        <LineChart v-if="st.trend.length" :series="trendSeries" :labels="trendLabels" unit="条" :auto-max="true" />
      </div>
      <div class="stat-cols">
        <div class="card">
          <div class="st-head"><b>TOP 操作类型</b></div>
          <div v-for="(t, i) in st.top_actions" :key="t.name" class="bar-row">
            <span class="bar-rank">{{ i + 1 }}</span>
            <span class="bar-name mono">{{ t.name }}</span>
            <div class="bar-track"><div class="bar-fill" :style="{ width: barPct(t.count, st.top_actions) }"></div></div>
            <b class="bar-num">{{ t.count }}</b>
          </div>
          <div v-if="!st.top_actions.length" class="dim empty">暂无数据</div>
        </div>
        <div class="card">
          <div class="st-head"><b>TOP 执行者</b></div>
          <div v-for="(t, i) in st.top_users" :key="t.name" class="bar-row">
            <span class="bar-rank">{{ i + 1 }}</span>
            <span class="bar-name">{{ t.name }}</span>
            <div class="bar-track"><div class="bar-fill purple" :style="{ width: barPct(t.count, st.top_users) }"></div></div>
            <b class="bar-num">{{ t.count }}</b>
          </div>
          <div v-if="!st.top_users.length" class="dim empty">暂无数据</div>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onActivated } from 'vue'
import { api, API_BASE } from '../api'
import { can,isPlatformAdmin } from '../auth'
import LineChart from '../components/LineChart.vue'

const scopeLabel=computed(()=>isPlatformAdmin()?'全部组织':can('user_manage')?'本组织':'本人操作')
const targetUser=ref(''),who=ref(''),applied=ref(''),page=ref(1),anchor=ref(0),total=ref(0)
const loading=ref(false),error=ref(''),exporting=ref(false)
let seq=0,statsSeq=0
const canExport = computed(() => can('settings_manage'))
const view = ref<'logs' | 'stats'>('logs')
const logs = ref<any[]>([])
const actions = ref<string[]>([])
const actor = ref('')
const action = ref('')
const kw = ref('')
const start = ref('')
const end = ref('')

const statsDays = ref(14)
const st = ref<any>({ total: 0, trend: [], top_actions: [], top_users: [],
  by_actor_type: { ai: 0, human: 0, system: 0 } })

function qs(): string {
  const p = new URLSearchParams()
  if(who.value)p.set('user_id',who.value)
  if(targetUser.value)p.set('target_user',targetUser.value)
  p.set('exact','true')
  if (actor.value) p.set('actor_type', actor.value)
  if (action.value) p.set('action', action.value)
  if (kw.value) p.set('kw', kw.value)
  if (start.value) p.set('start', start.value)
  if (end.value) p.set('end', end.value)
  const s = p.toString()
  return s ? '&' + s : ''
}

async function load(to=1,keep=false){
  const n=++seq;statsSeq++;error.value='';loading.value=true
  const query=qs()
  try{
    const r=await api.get('/api/audit/logs?limit=50&page='+to+'&anchor='+(keep?anchor.value:0)+query)
    if(n!==seq)return
    applied.value=query;logs.value=r.items;total.value=r.total;page.value=r.page;anchor.value=r.anchor
  }catch(e:any){if(n===seq){error.value=e.message||'读取失败';logs.value=[];total.value=0}}
  finally{if(n===seq)loading.value=false}
}
function resetFilters() {
  who.value=targetUser.value=''
  actor.value = ''; action.value = ''; kw.value = ''; start.value = ''; end.value = ''
  load()
}
async function exportCsv() {
  if(exporting.value||applied.value!==qs())return
  exporting.value=true
  const tok = localStorage.getItem('aibotops_token')
  try {
    const resp = await fetch(API_BASE + '/api/audit/export.csv?anchor='+anchor.value+applied.value, { headers: { Authorization: 'Bearer ' + tok } })
    if (!resp.ok) { const e = await resp.json().catch(() => ({})); throw new Error(e.detail || ('HTTP ' + resp.status)) }
    const blob = await resp.blob()
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    const cd = resp.headers.get('Content-Disposition') || ''
    const m = /filename="?([^;"]+)"?/.exec(cd)
    a.href = url; a.download = m ? m[1] : 'audit.csv'; document.body.appendChild(a); a.click()
    a.remove(); URL.revokeObjectURL(url)
  } catch (e: any) { alert('导出失败：' + e.message) } finally{exporting.value=false}
}

async function loadStats(){
  const n=++statsSeq;seq++;loading.value=false;error.value=''
  try{const r=await api.get('/api/audit/stats?days='+statsDays.value);if(n===statsSeq)st.value=r}
  catch(e:any){if(n===statsSeq)error.value=e.message||'统计读取失败'}
}
function openStats() { view.value = 'stats'; loadStats() }
const trendLabels = computed(() => st.value.trend.map((t: any) => t.date.slice(5)))
const trendSeries = computed(() => [
  { name: '总操作', color: '#22d3ee', points: st.value.trend.map((t: any) => t.total) },
  { name: '人工', color: '#34d399', points: st.value.trend.map((t: any) => t.human) },
  { name: 'AI', color: '#a78bfa', points: st.value.trend.map((t: any) => t.ai) },
])
function barPct(count: number, arr: any[]): string {
  const max = Math.max(...arr.map((x: any) => x.count), 1)
  return Math.round(count / max * 100) + '%'
}

const fmt = (t: string) => t ? new Date(t + 'Z').toLocaleString('zh-CN', { hour12: false,timeZone:'Asia/Shanghai' }) : '-'
const actorCls = (t: string) => t === 'ai' ? 'purple' : t === 'system' ? 'gray' : 'cyan'

onActivated(async () => {
  const link=sessionStorage.getItem('account-audit')
  sessionStorage.removeItem('account-audit')
  if(link&&/^\d+$/.test(link)){view.value='logs';targetUser.value=link;actor.value=action.value=who.value=kw.value=start.value=end.value='';load()}
  else if(view.value==='stats')loadStats()
  else load(page.value)

  try { actions.value = await api.get('/api/audit/actions') } catch { /* */ }
})
</script>

<style scoped>
.top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; }
.top button.active { border-color: var(--neon); color: var(--neon); background: var(--neon-dim); }
.filters { display: flex; gap: 8px; margin-bottom: 14px; align-items: center; flex-wrap: wrap; }
.filters button.active { border-color: var(--neon); color: var(--neon); background: var(--neon-dim); }
.filters select, .filters input { background: var(--panel); border: 1px solid var(--control); color: var(--text);
  border-radius: 6px; padding: 5px 9px; font-size: 12.5px; }
.filters .count { margin-left: auto; }
.act { color: var(--neon); font-size: 12.5px; }
.detail { max-width: 420px; font-size: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.empty { text-align: center; padding: 30px !important; }
.tag { font-size: 10.5px; padding: 1px 8px; border-radius: 4px; }
.tag.purple { background: rgba(83,101,181,.15); color: var(--purple); }
.tag.cyan { background: rgba(36,91,205,.12); color: var(--neon); }
.tag.gray { background: var(--border); color: var(--text-dim); }
.st-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
.days-pick { font-size: 11px; font-weight: 400; }
.days-pick a { margin-left: 6px; padding: 1px 8px; border: 1px solid var(--border); border-radius: 10px;
  cursor: pointer; color: var(--text-dim); }
.days-pick a.on { border-color: var(--neon); color: var(--neon); background: var(--neon-dim); }
.stat-kpis { display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 14px; }
.sk { border: 1px solid var(--border); border-radius: 9px; padding: 8px 18px; text-align: center;
  display: flex; flex-direction: column; gap: 2px; }
.sk b { font-size: 19px; }
.sk span { font-size: 10.5px; }
.sk .purple { color: var(--purple); } .sk .cyan2 { color: var(--neon); }
.stat-cols { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-top: 12px; align-items: start; }
.bar-row { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; font-size: 12.5px; }
.bar-rank { width: 18px; text-align: center; color: var(--text-dim); font-size: 11px; }
.bar-name { width: 170px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.bar-track { flex: 1; height: 10px; background: var(--border); border-radius: 5px; overflow: hidden; }
.bar-fill { height: 100%; background: linear-gradient(90deg, var(--neon), #2563eb); border-radius: 5px; transition: width .5s; }
.bar-fill.purple { background: linear-gradient(90deg, var(--purple), #7c3aed); }
.bar-num { width: 40px; text-align: right; }
.mono { font-family: Consolas, monospace; }
.small { font-size: 11px; }

.top,.top>div,.st-head,.pager{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.pager{justify-content:flex-end;font-size:12px;margin-bottom:8px}
.filters{margin-top:10px}.filters input,.filters select{max-width:100%}
.notice{color:var(--red);margin:10px 0}.auditRow{display:grid;grid-template-columns:1.1fr 1fr 1.1fr 1.2fr 1.5fr;align-items:center;gap:10px;padding:12px 4px;font-size:12px}
.auditRow>span{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
summary{cursor:pointer;border-top:1px solid var(--border)}
summary:hover,details[open] summary{background:var(--neon-dim)}
section{padding:14px;font-size:13px;overflow-wrap:anywhere;white-space:pre-wrap;line-height:1.8;background:var(--bg-soft)}
section button{margin:10px 6px 0 0}
@media(max-width:900px){.stat-cols{grid-template-columns:minmax(0,1fr)}.stat-kpis,.auditRow{display:grid;grid-template-columns:repeat(2,minmax(0,1fr))}.labels{display:none}.detail{grid-column:1/-1}.filters input{min-width:0}.list8{padding:8px}.auditRow>span:first-child{grid-column:1/-1}.bar-name{width:120px}.top button{font-size:12px}}

</style>
