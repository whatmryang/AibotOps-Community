<template>
  <div class="page">
    <div class="ws-head">
      <div class="ws-title">
        <h2>定时任务</h2>
        <span class="ws-pill" :class="enabledCount ? 'ok' : ''">{{ '启用 ' + enabledCount + ' / ' + tasks.length }}</span>
        <span class="ws-sub">cron 5 段表达式；只读脚本自动执行，变更/危险脚本到点生成审批任务，人工批准后执行。</span>
      </div>
      <div class="ws-acts">
        <button @click="load()">刷新</button>
        <button class="primary" @click="openForm()" v-if="isAdmin">＋ 新建任务</button>
      </div>
    </div>

    <div class="ws-strip">
      <div><span>总任务</span><b>{{ tasks.length }}</b></div>
      <div class="green"><span>启用排程</span><b>{{ enabledCount }}</b></div>
      <div><span>已停用</span><b>{{ tasks.length - enabledCount }}</b></div>
      <div :class="{ warn: riskCount }"><span>需审批任务</span><b>{{ riskCount }}</b></div>
    </div>

    <p role="alert" v-if="loadError" class="cron-err">{{ loadError }} <button @click="load()">重试</button></p>

    <div class="ws-table-card">
      <table>
        <thead>
          <tr><th>名称</th><th>cron</th><th>脚本摘要</th><th>主机</th><th>风险</th><th>上次运行</th><th>状态</th><th>操作</th></tr>
        </thead>
        <tbody>
          <tr v-for="t in tasks" :key="t.id" :class="{ off: !t.enabled }" class="ws-row-click" @click="showRuns(t)">
            <td><b>{{ t.name }}</b></td>
            <td class="mono small">{{ t.cron_expr }}</td>
            <td class="mono pat small" :title="t.script">{{ t.script }}</td>
            <td class="dim small">{{ (t.host_names || []).join(', ') || '—' }}</td>
            <td><span class="risk" :class="t.risk_level">{{ t.risk_level }}</span></td>
            <td class="dim nowrap small">{{ stamp(t.last_run_at) }}</td>
            <td>
              <span :class="['tag', t.enabled ? 'green' : 'gray']">{{ t.enabled ? '启用' : '停用' }}</span>
              <span v-if="t.last_status" class="last" :class="t.last_status">{{ statusName(t.last_status) }}</span>
            </td>
            <td class="acts" @click.stop>
              <button class="mini" @click="showRuns(t)">历史</button>
              <template v-if="isAdmin">
                <button class="mini primary" :disabled="running !== null" @click="runNow(t)">立即执行</button>
                <button class="mini" @click="openForm(t)">编辑</button>
                <button class="mini" @click="toggle(t)">{{ t.enabled ? '停用' : '启用' }}</button>
                <button class="mini danger" @click="del(t)">删除</button>
              </template>
            </td>
          </tr>
          <tr v-if="!tasks.length"><td colspan="8" class="dim empty">{{ loadError ? '暂时无法读取计划' : loading ? '加载中…' : '暂无定时任务' }}</td></tr>
        </tbody>
      </table>
    </div>

    <!-- 三级右侧宽抽屉：运行历史与审批 -->
    <WsDrawer
      :open="!!runsOf"
      wide
      :title="runsOf ? '运行历史 · ' + runsOf.name : ''"
      :subtitle="runsOf ? 'cron ' + runsOf.cron_expr + ' · 北京时间 · 最近 20 次运行' : ''"
      @close="runsOf = null"
    >
      <template #badge v-if="runsOf">
        <span class="risk" :class="runsOf.risk_level">{{ runsOf.risk_level }}</span>
      </template>
      <template v-if="runsOf">
        <div v-if="runError" role="alert" class="cron-err">历史记录暂不可用 <button @click="readRuns()">重试</button></div>
        <div class="ws-table-card">
          <table>
            <thead><tr><th>时间</th><th>结果</th><th>关联任务</th><th>说明</th></tr></thead>
            <tbody>
              <tr v-for="r in runs" :key="r.id">
                <td class="dim nowrap small">{{ stamp(r.ts) }}</td>
                <td><span class="last" :class="r.status">{{ statusName(r.status) }}</span></td>
                <td class="mono"><button v-if="r.job_id" class="mini" @click="selectedJob = r.job_id">{{ '查看 #' + r.job_id }}</button><span v-else>—</span></td>
                <td class="dim small">{{ r.summary }}</td>
              </tr>
              <tr v-if="!runs.length"><td colspan="4" class="dim empty">{{ runError ? '暂不可用' : reading ? '加载中…' : '暂无运行记录' }}</td></tr>
            </tbody>
          </table>
        </div>
        <ApprovalCard v-if="selectedJob" :key="selectedJob" :job-id="selectedJob" @decided="refreshRuns" />
      </template>
      <template #footer v-if="runsOf">
        <button class="primary" v-if="isAdmin" :disabled="running !== null" @click="runNow(runsOf)">立即执行一次</button>
        <button @click="runsOf = null">关闭</button>
      </template>
    </WsDrawer>

    <!-- 新建/编辑弹窗 -->
    <div class="ws-modal-mask" v-if="showForm" @click.self="showForm = false">
      <div class="ws-modal">
        <div class="dlg">
          <h3>{{ form.id ? '编辑定时任务' : '新建定时任务' }}</h3>
          <p class="dim small" v-if="form.id">保存不会更改计划的启停状态。</p>
          <label>名称<input v-model="form.name" placeholder="如：每日日志清理" /></label>
          <label>cron 表达式<input v-model="form.cron_expr" class="mono" placeholder="*/10 * * * *" />
            <span class="dim cron-help">常用：* * * * * 每分钟 · */5 * * * * 每 5 分钟 · 0 2 * * * 每天凌晨 2 点 · 0 9 * * mon 每周一 9 点</span>
          </label>
          <label>执行脚本<textarea v-model="form.script" @input="preRisk = null" rows="4" class="mono" placeholder="df -h"></textarea></label>
          <label>目标主机（多选）
            <div class="host-pick">
              <label v-for="h in hosts" :key="h.id" class="hp">
                <input type="checkbox" :value="h.id" v-model="form.host_ids" /> {{ h.name }}
                <span class="dim mono small">{{ h.ip }}</span>
              </label>
            </div>
          </label>
          <div v-if="preRisk" class="risk-box" :class="preRisk.risk">
            {{ '风险预检：' + preRisk.risk + ' — ' + preRisk.reason }}
            <span v-if="preRisk.blocked" class="warn">（黑名单命中，禁止创建）</span>
            <span v-else-if="preRisk.risk !== 'read'" class="warn">（到点后将进入人工审批）</span>
          </div>
          <div class="dlg-act">
            <button @click="precheck" :disabled="!form.script">风险预检</button>
            <button @click="showForm = false">取消</button>
            <button class="primary" @click="save" :disabled="saving">保存</button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import ApprovalCard from '../components/ApprovalCard.vue'
import WsDrawer from '../components/WsDrawer.vue'
import { ref, computed, onMounted, onActivated, onDeactivated, onBeforeUnmount } from 'vue'
import { api } from '../api'
import { can } from '../auth'

const isAdmin = computed(() => can('cron_manage'))
const tasks = ref<any[]>([])
const hosts = ref<any[]>([])
const showForm = ref(false)
const runsOf = ref<any>(null)
const runs = ref<any[]>([])
const preRisk = ref<any>(null)
const emptyForm = () => ({ id: 0, name: '', script: '', cron_expr: '', host_ids: [] as number[] })
const form = ref<any>(emptyForm())

const enabledCount = computed(() => tasks.value.filter(t => t.enabled).length)
const riskCount = computed(() => tasks.value.filter(t => t.risk_level && t.risk_level !== 'read').length)
const statusName = (s: string) => ({ ok: '成功', running: '执行中', queued: '已排队', rejected: '已拒绝', unknown: '结果未知', failed: '失败', pending_approval: '待审批', blocked: '已拦截' }[s] || s)

const running = ref<number | null>(null), saving = ref(false), selectedJob = ref<number | null>(null)
const reading = ref(false), runError = ref(false), loadError = ref(''), loading = ref(false)
const stamp = (t: string) => t ? new Date(t.endsWith('Z') ? t : t + 'Z').toLocaleString('zh-CN', { hour12: false, timeZone: 'Asia/Shanghai' }) : '—'
let seq = 0, rseq = 0, timer: number | undefined
async function load() {
  const key = ++seq; loading.value = true
  try {
    const r = await api.get('/api/phase4/cron-tasks')
    if (!Array.isArray(r)) throw Error()
    if (key === seq) { tasks.value = r; loadError.value = '' }
  } catch { if (key === seq) loadError.value = '计划暂不可用，请刷新后再操作。' }
  finally { if (key === seq) loading.value = false }
}
async function fetchHosts() {
  try { hosts.value = await api.get('/api/hosts') } catch { alert('主机列表暂不可用，请重新打开编辑框') }
}
function openForm(t?: any) {
  preRisk.value = null
  form.value = t ? { id: t.id, name: t.name, script: t.script, cron_expr: t.cron_expr, host_ids: t.host_ids.split(',').map(Number).filter(Boolean) } : emptyForm()
  showForm.value = true; fetchHosts()
}
async function precheck() {
  const value = form.value.script
  try {
    const r = await api.post('/api/exec/classify', { script: form.value.script, host_ids: form.value.host_ids.length ? form.value.host_ids : [0] })
    if (value === form.value.script) preRisk.value = r
  } catch { alert('风险预检暂不可用，请稍后重试') }
}
async function save() {
  const f = form.value
  if (!f.name || !f.script || !f.cron_expr || !f.host_ids.length) return alert('名称/脚本/cron/主机必填')
  const body = { name: f.name, script: f.script, cron_expr: f.cron_expr, host_ids: f.host_ids.join(',') }
  if (saving.value) return
  saving.value = true
  try {
    if (f.id) await api.put(`/api/phase4/cron-tasks/${f.id}`, body)
    else await api.post('/api/phase4/cron-tasks', body)
    showForm.value = false; load()
  } catch (e: any) { alert(e.message || '保存失败') } finally { saving.value = false }
}
async function runNow(t: any) {
  if (running.value !== null || !confirm('确认立即触发「' + t.name + '」？目标 ' + (t.host_names || []).join('、') + '。只读作业将直接执行，变更作业仍需审批。')) return
  running.value = t.id
  try {
    const r = await api.post('/api/phase4/cron-tasks/' + t.id + '/run-now')
    window.dispatchEvent(new Event('aibotops-jobs-updated'))
    showRuns(t, r.run?.job_id); load()
  } catch (e: any) { alert(e.message || '触发失败') }
  finally { running.value = null }
}
async function toggle(t: any) { await api.put(`/api/phase4/cron-tasks/${t.id}/toggle`); load() }
async function del(t: any) {
  if (!confirm(`删除定时任务「${t.name}」？`)) return
  await api.del(`/api/phase4/cron-tasks/${t.id}`); load()
}
function showRuns(t: any, id?: number) { runsOf.value = t; selectedJob.value = id || null; runs.value = []; readRuns() }
async function readRuns() {
  const id = runsOf.value?.id; if (!id) return
  const key = ++rseq; reading.value = true
  try {
    const result = await api.get('/api/phase4/cron-tasks/' + id + '/runs')
    if (!Array.isArray(result)) throw Error()
    if (key === rseq) { runs.value = result; runError.value = false }
  } catch { if (key === rseq) runError.value = true }
  finally { if (key === rseq) reading.value = false }
}
function refreshRuns() { readRuns(); load() }
function start() {
  if (timer !== undefined) return
  load()
  timer = window.setInterval(() => {
    if (document.hidden || showForm.value || loading.value) return
    if (runsOf.value && !reading.value) readRuns()
    if (tasks.value.some(t => ['pending_approval', 'queued', 'running'].includes(t.last_status))) load()
  }, 8000)
}
function stop() { window.clearInterval(timer); timer = undefined; seq++; rseq++; reading.value = false; runsOf.value = null }
onMounted(start); onActivated(start); onDeactivated(stop); onBeforeUnmount(stop)
</script>

<style scoped>
.cron-err { color: var(--red); font-size: 13px; margin: 0 0 10px; }
tr.off td { opacity: .55; }
.mono { font-family: Consolas, monospace; }
.small { font-size: 11.5px; }
.pat { max-width: 220px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.nowrap { white-space: nowrap; }
.empty { text-align: center; padding: 30px; }
.risk { padding: 2px 7px; border-radius: 4px; font-size: 11px; white-space: nowrap; }
.risk.read { background: #e6f6ef; color: #08724f; }
.risk.change { background: #fff4e2; color: #a85a08; }
.risk.danger { background: #fdecea; color: #b4342d; }
.tag { font-size: 11px; padding: 2px 7px; border-radius: 4px; }
.tag.green { background: #e6f6ef; color: #08724f; }
.tag.gray { background: #eef2f7; color: var(--text-dim); }
.last { margin-left: 6px; font-size: 11px; padding: 2px 6px; border-radius: 4px; background: var(--bg-soft); }
.last.ok { color: #08724f; }
.last.pending_approval { color: #a85a08; }
.last.failed, .last.blocked { color: #b4342d; }
.last.running, .last.queued { color: var(--neon); }
.acts { display: flex; gap: 5px; white-space: nowrap; }
.mini { padding: 3px 9px; font-size: 11.5px; }
.mini.primary { background: var(--neon); border-color: var(--neon); color: #fff; }
.mini.danger { color: var(--red); }
.warn { color: #a85a08; }
.dlg h3 { margin: 0 0 12px; font-size: 16px; }
.dlg { display: flex; flex-direction: column; gap: 10px; }
.dlg label { display: flex; flex-direction: column; gap: 5px; font-size: 12.5px; color: var(--text-dim); }
.dlg input:not([type=checkbox]), .dlg textarea, .dlg select { width: 100%; background: var(--panel); border: 1px solid var(--control); color: var(--text); border-radius: 6px; padding: 7px 10px; font-size: 13px; box-sizing: border-box; }
.cron-help { font-size: 11px; margin-top: 2px; }
.host-pick { display: flex; flex-direction: column; gap: 4px; max-height: 130px; overflow: auto; border: 1px solid var(--border); border-radius: 7px; padding: 8px 10px; }
.hp { display: flex; flex-direction: row !important; align-items: center; gap: 6px; color: var(--text) !important; font-size: 12.5px; }
.risk-box { font-size: 12px; padding: 8px 12px; border-radius: 8px; background: var(--bg-soft); border: 1px solid var(--control); }
.risk-box.danger { border-color: #dc262666; background: #fdecea; }
.risk-box.change { border-color: #f59e0b66; background: #fff4e2; }
.dlg-act { display: flex; justify-content: flex-end; gap: 8px; margin-top: 8px; }
</style>
