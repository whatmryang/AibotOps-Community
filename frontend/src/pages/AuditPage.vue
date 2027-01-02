<template>
  <div class="page">
    <div class="ws-head">
      <div class="ws-title">
        <h2>审计日志</h2>
        <span class="ws-pill">{{ scopeLabel }}</span>
        <span class="ws-sub">{{ view === 'logs' ? '北京时间 · CSV 导出限 5 万条' : '统计当前可见范围内的全部操作，不沿用明细筛选' }}</span>
      </div>
      <div class="ws-acts">
        <button v-if="view === 'logs' && canExport" @click="exportCsv" :disabled="!total || loading || !!error || qs() !== applied || exporting">
          导出 CSV
        </button>
      </div>
    </div>

    <div class="ws-tabs" role="tablist" aria-label="审计日志视图">
      <button type="button" role="tab" :class="{ on: view === 'logs' }" :aria-selected="view === 'logs'" @click="view = 'logs'; load()">
        审计明细流水<span v-if="total" class="ws-cnt">{{ total }}</span>
      </button>
      <button type="button" role="tab" :class="{ on: view === 'stats' }" :aria-selected="view === 'stats'" @click="openStats">
        多维统计分析
      </button>
    </div>

    <p class="notice" v-if="error" role="alert">{{ error }} <button @click="view === 'logs' ? load() : loadStats()">重试</button></p>

    <template v-if="view === 'logs'">
      <div class="ws-toolbar">
        <div class="ws-seg" role="group" aria-label="执行者类型">
          <button type="button" :aria-pressed="actor === ''" :class="{ on: actor === '' }" @click="actor = ''; load()">全部</button>
          <button type="button" :aria-pressed="actor === 'human'" :class="{ on: actor === 'human' }" @click="actor = 'human'; load()">人工</button>
          <button type="button" :aria-pressed="actor === 'ai'" :class="{ on: actor === 'ai' }" @click="actor = 'ai'; load()">AI</button>
          <button type="button" :aria-pressed="actor === 'system'" :class="{ on: actor === 'system' }" @click="actor = 'system'; load()">系统</button>
        </div>
        <button v-if="targetUser" class="mini active-chip" @click="targetUser = ''; load()">{{ '账号 #' + targetUser + ' ×' }}</button>
        <select v-model="action" @change="load()">
          <option value="">全部操作类型</option>
          <option v-for="a in actions" :key="a" :value="a">{{ a }}</option>
        </select>
        <input v-model.trim="who" maxlength="64" placeholder="执行者" class="aud-who" @keyup.enter="load()" />
        <input v-model.trim="kw" placeholder="操作或对象" class="ws-search" @keyup.enter="load()" />
        <input v-model="start" type="date" aria-label="开始日期" @change="load()" />
        <span class="dim small">至</span>
        <input v-model="end" type="date" aria-label="结束日期" @change="load()" />
        <div class="ws-spacer">
          <button class="mini" @click="resetFilters">清空</button>
          <button class="mini primary" @click="load()">查询</button>
        </div>
      </div>

      <div class="aud-meta">
        <span class="dim small">{{ loading ? '读取中…' : qs() !== applied ? '条件已更改，请点击查询' : '共 ' + total + ' 条记录' }}</span>
        <div class="pager">
          <button class="mini" :disabled="loading || page <= 1 || qs() !== applied" @click="load(page - 1, true)">上一页</button>
          <span class="dim small">{{ '第 ' + page + ' / ' + Math.max(1, Math.ceil(total / 50)) + ' 页' }}</span>
          <button class="mini" :disabled="loading || page * 50 >= total || qs() !== applied" @click="load(page + 1, true)">下一页</button>
        </div>
      </div>

      <div class="ws-table-card">
        <table>
          <thead><tr><th>时间 / 编号</th><th>执行者</th><th>操作</th><th>对象</th><th>详情摘要</th><th>操作</th></tr></thead>
          <tbody>
            <tr v-for="l in logs" :key="l.id" class="ws-row-click" @click="activeLog = l">
              <td class="mono small nowrap">{{ fmt(l.ts) }} <span class="dim">{{ '#' + l.id }}</span></td>
              <td>
                <span :class="['tag', actorCls(l.actor_type)]">{{ l.actor_type === 'ai' ? 'AI' : l.actor_type === 'human' ? '人工' : '系统' }}</span>
                <span class="aud-user">{{ l.user_id || '—' }}</span>
              </td>
              <td class="mono act">{{ l.action }}</td>
              <td class="small">{{ l.target || '—' }}</td>
              <td class="dim small aud-det">{{ l.detail || '—' }}</td>
              <td @click.stop><button class="mini" @click="activeLog = l">载荷详情</button></td>
            </tr>
            <tr v-if="!logs.length && !loading && !error"><td colspan="6" class="dim empty">暂无匹配记录</td></tr>
          </tbody>
        </table>
      </div>
    </template>

    <!-- 多维统计视图 -->
    <template v-else>
      <div class="ws-kpis">
        <div class="ws-kpi"><small>总操作数</small><b>{{ st.total }}</b></div>
        <div class="ws-kpi blue"><small>人工操作</small><b>{{ st.by_actor_type.human }}</b></div>
        <div class="ws-kpi"><small>AI 发起</small><b class="purple">{{ st.by_actor_type.ai }}</b></div>
        <div class="ws-kpi"><small>系统任务</small><b>{{ st.by_actor_type.system }}</b></div>
      </div>
      <div class="card aud-chart">
        <div class="st-head">
          <b>{{ '操作量趋势（近 ' + statsDays + ' 天）' }}</b>
          <div class="ws-seg">
            <button v-for="d in [7, 14, 30, 90]" :key="d" type="button" :aria-pressed="statsDays === d" :class="{ on: statsDays === d }" @click="statsDays = d; loadStats()">{{ d + ' 天' }}</button>
          </div>
        </div>
        <LineChart v-if="st.trend.length" :series="trendSeries" :labels="trendLabels" unit="条" :auto-max="true" />
        <div v-else class="dim empty">暂无趋势数据</div>
      </div>
      <div class="ws-grid-2" style="margin-top:14px">
        <div class="card aud-chart">
          <div class="st-head"><b>TOP 操作类型</b></div>
          <div v-for="(t, i) in st.top_actions" :key="t.name" class="bar-row">
            <span class="bar-rank">{{ i + 1 }}</span>
            <span class="bar-name mono">{{ t.name }}</span>
            <div class="bar-track"><div class="bar-fill" :style="{ width: barPct(t.count, st.top_actions) }"></div></div>
            <b class="bar-num">{{ t.count }}</b>
          </div>
          <div v-if="!st.top_actions.length" class="dim empty">暂无数据</div>
        </div>
        <div class="card aud-chart">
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

    <!-- 三级右侧抽屉：审计载荷详情 -->
    <WsDrawer
      :open="!!activeLog"
      :title="activeLog ? '审计记录 #' + activeLog.id : ''"
      :subtitle="activeLog ? activeLog.action + ' · ' + fmt(activeLog.ts) : ''"
      @close="activeLog = null"
    >
      <template #badge v-if="activeLog">
        <span :class="['tag', actorCls(activeLog.actor_type)]">{{ activeLog.actor_type === 'ai' ? 'AI' : activeLog.actor_type === 'human' ? '人工' : '系统' }}</span>
      </template>
      <template v-if="activeLog">
        <div class="ws-kv">
          <div><small>操作类型</small><b class="mono">{{ activeLog.action }}</b></div>
          <div><small>执行者</small><span>{{ activeLog.user_id || '—' }}</span></div>
          <div><small>所属组织</small><span>{{ activeLog.org_id ? '#' + activeLog.org_id : '—' }}</span></div>
          <div><small>目标对象</small><span>{{ activeLog.target || '—' }}</span></div>
        </div>
        <div class="ws-drawer-sec">
          <h4>操作详情载荷</h4>
          <pre class="ws-code-box light wrap">{{ activeLog.detail || '无附加信息' }}</pre>
        </div>
      </template>
      <template #footer v-if="activeLog">
        <button @click="action = activeLog.action; activeLog = null; load()">筛选同类操作</button>
        <button v-if="activeLog.user_id" @click="who = activeLog.user_id; activeLog = null; load()">按执行者筛选</button>
        <button class="primary" @click="activeLog = null">关闭</button>
      </template>
    </WsDrawer>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onActivated } from 'vue'
import { api, API_BASE } from '../api'
import { can, isPlatformAdmin } from '../auth'
import LineChart from '../components/LineChart.vue'
import WsDrawer from '../components/WsDrawer.vue'

const scopeLabel = computed(() => isPlatformAdmin() ? '全部组织' : can('user_manage') ? '本组织' : '本人操作')
const targetUser = ref(''), who = ref(''), applied = ref(''), page = ref(1), anchor = ref(0), total = ref(0)
const loading = ref(false), error = ref(''), exporting = ref(false)
const activeLog = ref<any>(null)
let seq = 0, statsSeq = 0
const canExport = computed(() => can('settings_manage'))
const view = ref<'logs' | 'stats'>('logs')
const logs = ref<any[]>([])
const actions = ref<string[]>([])
const actor = ref(''), action = ref(''), kw = ref(''), start = ref(''), end = ref('')
const statsDays = ref(14)
const st = ref<any>({ total: 0, trend: [], top_actions: [], top_users: [], by_actor_type: { ai: 0, human: 0, system: 0 } })

function qs(): string {
  const p = new URLSearchParams()
  if (who.value) p.set('user_id', who.value)
  if (targetUser.value) p.set('target_user', targetUser.value)
  p.set('exact', 'true')
  if (actor.value) p.set('actor_type', actor.value)
  if (action.value) p.set('action', action.value)
  if (kw.value) p.set('kw', kw.value)
  if (start.value) p.set('start', start.value)
  if (end.value) p.set('end', end.value)
  const s = p.toString()
  return s ? '&' + s : ''
}
async function load(to = 1, keep = false) {
  const n = ++seq; statsSeq++; error.value = ''; loading.value = true
  const query = qs()
  try {
    const r = await api.get('/api/audit/logs?limit=50&page=' + to + '&anchor=' + (keep ? anchor.value : 0) + query)
    if (n !== seq) return
    applied.value = query; logs.value = r.items; total.value = r.total; page.value = r.page; anchor.value = r.anchor
  } catch (e: any) { if (n === seq) { error.value = e.message || '日志暂不可用'; logs.value = []; total.value = 0 } }
  finally { if (n === seq) loading.value = false }
}
function resetFilters() {
  who.value = targetUser.value = ''; actor.value = ''; action.value = ''; kw.value = ''; start.value = ''; end.value = ''; load()
}
async function exportCsv() {
  if (exporting.value || applied.value !== qs()) return
  exporting.value = true
  const tok = localStorage.getItem('aibotops_token')
  try {
    const resp = await fetch(API_BASE + '/api/audit/export.csv?anchor=' + anchor.value + applied.value, { headers: { Authorization: 'Bearer ' + tok } })
    if (!resp.ok) { const e = await resp.json().catch(() => ({})); throw new Error(e.detail || ('状态码 ' + resp.status)) }
    const blob = await resp.blob()
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    const cd = resp.headers.get('Content-Disposition') || ''
    const m = /filename="?([^;"]+)"?/.exec(cd)
    a.href = url; a.download = m ? m[1] : 'audit.csv'; document.body.appendChild(a); a.click()
    a.remove(); URL.revokeObjectURL(url)
  } catch (e: any) { alert('导出失败：' + e.message) } finally { exporting.value = false }
}
async function loadStats() {
  const n = ++statsSeq; seq++; loading.value = false; error.value = ''
  try { const r = await api.get('/api/audit/stats?days=' + statsDays.value); if (n === statsSeq) st.value = r }
  catch (e: any) { if (n === statsSeq) error.value = e.message || '统计暂不可用' }
}
function openStats() { view.value = 'stats'; loadStats() }
const trendLabels = computed(() => st.value.trend.map((t: any) => t.date.slice(5)))
const trendSeries = computed(() => [
  { name: '总操作', color: '#205fcd', points: st.value.trend.map((t: any) => t.total) },
  { name: '人工', color: '#139d6d', points: st.value.trend.map((t: any) => t.human) },
  { name: 'AI', color: '#7c3aed', points: st.value.trend.map((t: any) => t.ai) },
])
function barPct(count: number, arr: any[]): string {
  const max = Math.max(...arr.map((x: any) => x.count), 1)
  return Math.round(count / max * 100) + '%'
}
const fmt = (t: string) => t ? new Date(t + 'Z').toLocaleString('zh-CN', { hour12: false, timeZone: 'Asia/Shanghai' }) : '-'
const actorCls = (t: string) => t === 'ai' ? 'purple' : t === 'system' ? 'gray' : 'cyan'

onActivated(async () => {
  const link = sessionStorage.getItem('account-audit')
  sessionStorage.removeItem('account-audit')
  if (link && /^\d+$/.test(link)) { view.value = 'logs'; targetUser.value = link; actor.value = action.value = who.value = kw.value = start.value = end.value = ''; load() }
  else if (view.value === 'stats') loadStats()
  else load(page.value)
  try { actions.value = await api.get('/api/audit/actions') } catch { /* */ }
})
</script>

<style scoped>
.aud-who { width: 120px; }
.aud-meta { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; margin: 0 0 10px; }
.pager { display: flex; align-items: center; gap: 8px; }
.aud-user { margin-left: 6px; font-size: 13px; }
.aud-det { max-width: 300px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.act { color: var(--neon); font-size: 12.5px; }
.active-chip { background: var(--neon-dim); color: var(--neon); border-color: var(--neon); }
.nowrap { white-space: nowrap; }
.notice { color: var(--red); margin: 0 0 10px; font-size: 13px; }
.aud-chart { padding: 16px 18px; }
.st-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 12px; }
.purple { color: #7c3aed; }
.bar-row { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; font-size: 12.5px; }
.bar-rank { width: 18px; text-align: center; color: var(--text-dim); font-size: 11px; }
.bar-name { width: 160px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.bar-track { flex: 1; height: 10px; background: var(--border); border-radius: 5px; overflow: hidden; }
.bar-fill { height: 100%; background: var(--neon); border-radius: 5px; }
.bar-fill.purple { background: #7c3aed; }
.bar-num { width: 42px; text-align: right; }
.tag { font-size: 10.5px; padding: 2px 7px; border-radius: 4px; white-space: nowrap; }
.tag.purple { background: #eef0fb; color: #5b21b6; }
.tag.cyan { background: #ecf3ff; color: var(--neon); }
.tag.gray { background: #eef2f7; color: var(--text-dim); }
.mini { padding: 3px 9px; font-size: 11.5px; }
.mini.primary { background: var(--neon); border-color: var(--neon); color: #fff; }
.empty { text-align: center; padding: 32px !important; font-size: 13px; }
.mono { font-family: Consolas, monospace; }
.small { font-size: 11.5px; }
@media (max-width: 760px) { .aud-who { width: 100%; } .bar-name { width: 110px; } .aud-det { max-width: 180px; } }
</style>
