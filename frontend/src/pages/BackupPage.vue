<template>
  <div class="page">
    <div class="ws-head">
      <div class="ws-title">
        <h2>配置备份</h2>
        <span class="ws-pill" :class="issueCount ? 'warn' : (active.length ? 'ok' : '')">{{ active.length ? '启用 ' + active.length + ' 条策略' : '暂无启用策略' }}</span>
        <span class="ws-sub">通过 SFTP 只读采集，超过两个策略周期视为逾期；下载前逐个文件校验，恢复由管理员手动执行。</span>
      </div>
      <div class="ws-acts">
        <button @click="reset">刷新记录</button>
        <button class="primary" @click="openPolicy" v-if="canManage">＋ 新建备份策略</button>
      </div>
    </div>

    <div class="ws-strip">
      <div><span>启用策略</span><b>{{ active.length }}</b></div>
      <div class="green"><span>覆盖正常</span><b>{{ okCount }}</b></div>
      <div :class="{ warn: issueCount }"><span>逾期或失败</span><b>{{ issueCount }}</b></div>
      <div><span>配置快照总数</span><b>{{ total }}</b></div>
    </div>
    <p v-if="problem" class="problem9">{{ problem }}</p>

    <div class="ws-tabs" role="tablist" aria-label="配置备份视图">
      <button type="button" role="tab" :class="{ on: view === 'snapshots' }" :aria-selected="view === 'snapshots'" @click="view = 'snapshots'">
        快照记录与变更<span class="ws-cnt">{{ total }}</span>
      </button>
      <button type="button" role="tab" :class="{ on: view === 'policies' }" :aria-selected="view === 'policies'" @click="view = 'policies'">
        备份策略与预设<span class="ws-cnt">{{ policies.length }}</span>
      </button>
    </div>

    <template v-if="view === 'snapshots'">
      <div class="ws-toolbar">
        <select v-model="pid" @change="reset" aria-label="按策略筛选">
          <option :value="0">全部策略</option>
          <option v-for="p in policies" :key="p.id" :value="p.id">{{ p.name }}</option>
        </select>
        <select v-model="status" @change="reset" aria-label="按状态筛选">
          <option value="">所有状态</option>
          <option value="failed">失败</option>
          <option value="first">基线</option>
          <option value="done">完成</option>
        </select>
        <input v-model.trim="hid" placeholder="主机 ID" inputmode="numeric" class="bk-hid" @change="reset" />
        <label class="chk small"><input type="checkbox" v-model="changedOnly" @change="reset" /> 只看有变更</label>
        <div class="ws-spacer" v-if="total > 10 || page > 1">
          <button class="mini" :disabled="page <= 1" @click="page--; load()">上一页</button>
          <span class="dim small">{{ page + ' / ' + Math.max(1, Math.ceil(total / 10)) }}</span>
          <button class="mini" :disabled="page * 10 >= total" @click="page++; load()">下一页</button>
        </div>
      </div>

      <div class="ws-table-card" v-if="snapshots.length">
        <table>
          <thead>
            <tr><th>快照</th><th>主机</th><th>策略</th><th>文件数 / 大小</th><th>变更标记</th><th>采集时间</th><th>操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="s in snapshots" :key="s.id" class="ws-row-click" @click="openSnap(s)">
              <td>
                <span class="s-st" :class="'st-' + s.status">{{ ({ first: '基线', done: '快照', failed: '失败' } as Record<string, string>)[s.status] || s.status }}</span>
                <span class="dim small mono">{{ ' #' + s.id }}</span>
              </td>
              <td><b>{{ s.host_name }}</b></td>
              <td class="dim small">{{ policyName(s.policy_id) }}</td>
              <td class="mono small">{{ s.file_count + ' 个 · ' + fmtBytes(s.total_bytes) }}</td>
              <td>
                <span v-if="s.status === 'failed'" class="tag red">采集异常</span>
                <span v-else-if="s.changed" class="tag orange">有变更</span>
                <span v-else class="tag gray">无变更</span>
              </td>
              <td class="dim small">{{ fmt(s.created_at) }}</td>
              <td @click.stop>
                <button type="button" class="mini" @click="openSnap(s)">查看变更</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-else class="card bk-empty dim">当前筛选下没有配置快照记录</div>
    </template>

    <template v-else>
      <div class="card presets" v-if="canManage">
        <b class="small">快速创建常用路径策略：</b>
        <button v-for="(v, k) in presets" :key="k" type="button" class="preset" @click="makePolicy(k, v)">{{ presetName(k) }}</button>
      </div>
      <div class="ws-grid-2" v-if="policies.length">
        <div v-for="p in policies" :key="p.id" class="card policy" :class="{ off: !p.enabled }">
          <div class="p-head">
            <b>{{ '#' + p.id + ' ' + p.name }}</b>
            <span :class="['tag', p.enabled ? 'green' : 'gray']">{{ p.enabled ? '启用' : '停用' }}</span>
            <span v-if="p.health" class="tag" :class="p.enabled && p.health.state !== 'ok' ? 'orange' : 'blue'">
              {{ states[p.health.state] + ' ' + p.health.ok + '/' + p.health.targets }}
            </span>
          </div>
          <div class="dim small mono p-meta">{{ p.paths }}</div>
          <div class="dim small p-meta">
            {{ '每 ' + p.interval_hours + ' 小时 · 保留 ' + p.keep + ' 份 · ' + (p.diff_notify ? '变更通知' : '不通知') + (p.ai_review ? ' · AI审查' : '') }}
            <span v-if="p.last_run_at">{{ ' · 上次 ' + fmt(p.last_run_at) }}</span>
          </div>
          <div class="p-foot">
            <span class="dim small">
              {{ '租户 #' + p.org_id }}
              <template v-if="p.health?.failed">{{ ' · 失败 ' + p.health.failed }}</template>
              <template v-if="p.health?.missing">{{ ' · 缺失 ' + p.health.missing }}</template>
              <template v-if="p.health?.late">{{ ' · 逾期 ' + p.health.late }}</template>
            </span>
            <div class="p-acts" v-if="canManage">
              <button class="mini" @click="editPolicy(p)" :disabled="p.health?.running">编辑</button>
              <button class="mini primary" @click="runNow(p)" :disabled="running != null || !p.enabled || p.health?.running">{{ running === p.id || p.health?.running ? '备份中…' : '立即备份' }}</button>
              <button class="mini danger" @click="delPolicy(p)" v-if="!p.enabled && !p.health?.running">删除</button>
            </div>
          </div>
        </div>
      </div>
      <div v-else class="card bk-empty dim">暂无备份策略。点击「新建备份策略」或使用上方预设快速创建</div>
    </template>

    <!-- 三级右侧宽抽屉：快照 Diff 与 AI 变更审阅 -->
    <WsDrawer
      :open="!!detail"
      wide
      :title="detail ? '快照 #' + detail.id + ' · ' + detail.host_name : ''"
      :subtitle="detail ? fmt(detail.created_at) + ' · ' + policyName(detail.policy_id) : ''"
      @close="detail = null"
    >
      <template #badge v-if="detail">
        <span class="s-st" :class="'st-' + detail.status">{{ ({ first: '基线', done: '快照', failed: '失败' } as Record<string, string>)[detail.status] || detail.status }}</span>
        <span v-if="detail.changed" class="tag orange">有变更</span>
      </template>
      <template v-if="detail">
        <div class="ws-kv">
          <div><small>主机名称</small><b>{{ detail.host_name }}</b></div>
          <div><small>所属策略</small><span>{{ policyName(detail.policy_id) }}</span></div>
          <div><small>文件数量</small><span>{{ detail.file_count + ' 个文件' }}</span></div>
          <div><small>快照体积</small><span class="mono">{{ fmtBytes(detail.total_bytes) }}</span></div>
        </div>
        <div v-if="verified" class="bk-verify">{{ verified }}</div>
        <div class="ws-drawer-sec" v-if="detail.ai_review">
          <h4>AI 变更审阅结论</h4>
          <div class="ai-box">{{ detail.ai_review }}</div>
        </div>
        <div class="ws-drawer-sec">
          <h4>{{ detail.error ? '采集异常信息' : '配置变更差异（Diff）' }}</h4>
          <pre class="ws-code-box wrap">{{ detail.error || detail.diff_summary || '（首轮基线或无文件变更）' }}</pre>
        </div>
      </template>
      <template #footer v-if="detail">
        <template v-if="canManage && !detail.error && detail.status !== 'failed'">
          <button @click="verify(detail)" :disabled="verifying">{{ verifying ? '校验中…' : '校验完整性' }}</button>
          <button class="primary" @click="download(detail)">打包下载</button>
        </template>
        <button @click="detail = null">关闭</button>
      </template>
    </WsDrawer>

    <!-- 策略弹窗 -->
    <div class="ws-modal-mask" v-if="showForm" @click.self="showForm = false">
      <div class="ws-modal">
        <h3>{{ editing ? '编辑备份策略' : '新建备份策略' }}</h3>
        <div class="dlg">
          <label class="chk-row"><input type="checkbox" v-model="form.enabled" /> 启用策略</label>
          <label>策略名称 <input v-model="form.name" placeholder="如：生产机 SSH 与防火墙配置" /></label>
          <label>目标主机
            <select v-model="form.hostSel" multiple size="4">
              <option v-for="h in linuxHosts" :key="h.id" :value="String(h.id)">{{ h.name + ' (#' + h.id + ')' }}</option>
            </select>
            <em class="dim">不选时覆盖当前租户全部 Linux 主机，按 Ctrl 多选</em>
          </label>
          <label>备份路径（逗号分隔，文件或目录）
            <textarea v-model="form.paths" rows="2" class="mono" placeholder="/etc/ssh/sshd_config,/etc/firewalld,/etc/cron.d"></textarea>
            <em class="dim">大文件仅展示哈希变化，完整性校验覆盖全文。</em>
          </label>
          <div class="grid3">
            <label>间隔 (小时) <input v-model.number="form.interval_hours" type="number" min="1" max="168" /></label>
            <label>保留份数 <input v-model.number="form.keep" type="number" min="1" max="90" /></label>
            <label class="chk-row"><input type="checkbox" v-model="form.ai_review" /> 变更 AI 审查</label>
          </div>
          <label class="chk-row"><input type="checkbox" v-model="form.diff_notify" /> 检测到变更时通知</label>
          <label v-if="form.diff_notify">通知渠道
            <span class="chan-pick">
              <label v-for="c in channels" :key="c.id" class="chk-row">
                <input type="checkbox" :value="String(c.id)" v-model="form.chanList" /> {{ c.name }}
              </label>
              <span v-if="!channels.length" class="dim small">（到监控中心 → 规则与静默添加）</span>
            </span>
          </label>
          <div v-if="err" class="err-msg">{{ err }}</div>
          <div class="dlg-act">
            <button @click="showForm = false">取消</button>
            <button class="primary" @click="savePolicy" :disabled="busy">{{ editing ? '保存修改' : '创建策略' }}</button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { api, API_BASE } from '../api'
import { can } from '../auth'
import WsDrawer from '../components/WsDrawer.vue'

const canManage = computed(() => can('monitor_manage'))
const demo = import.meta.env.MODE === 'demo'
const view = ref<'snapshots' | 'policies'>('snapshots')
const policies = ref<any[]>([])
const snapshots = ref<any[]>([])
const presets = ref<Record<string, string>>({})
const channels = ref<any[]>([])
const hosts = ref<any[]>([])
const changedOnly = ref(false)
const showForm = ref(false)
const editing = ref<any>(null)
const detail = ref<any>(null)
const busy = ref(false)
const err = ref('')
const running = ref<number | null>(null)
const linuxHosts = computed(() => hosts.value.filter((h: any) => (h.asset_type || 'linux') === 'linux'))

const emptyForm = () => ({ enabled: true, name: '', hostSel: [] as string[], paths: '', interval_hours: 24, keep: 7, diff_notify: true, ai_review: false, chanList: [] as string[] })
const form = ref<any>(emptyForm())

const PRESET_NAMES: any = { ssh: 'SSH 配置', firewall: '防火墙', cron: '计划任务', nginx: 'Nginx', system: '账户与sudoers', services: 'systemd 服务' }
const presetName = (k: string) => PRESET_NAMES[k] || k
const policyName = (id: number) => policies.value.find(p => p.id === id)?.name || ('策略 #' + id)

const fmt = (t: string) => t ? new Date(/(Z|[+-]\d\d:\d\d)$/i.test(t) ? t : t + 'Z').toLocaleString('zh-CN', { hour12: false, month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }) : '-'
const fmtBytes = (n: number) => n == null ? '-' : n >= 1048576 ? (n / 1048576).toFixed(1) + ' MB' : n >= 1024 ? (n / 1024).toFixed(1) + ' KB' : n + ' B'

const states: Record<string, string> = { disabled: '停用', empty: '无目标', missing: '缺少快照', ok: '正常', late: '逾期', failed: '失败' }
const active = computed(() => policies.value.filter(x => x.enabled))
const okCount = computed(() => active.value.filter(p => p.health?.state === 'ok').length)
const issueCount = computed(() => active.value.filter(p => p.health?.state && p.health.state !== 'ok').length)
const problem = ref(''), verified = ref(''), verifying = ref(false), pid = ref(0), hid = ref(''), status = ref(''), total = ref(0), page = ref(1), anchor = ref(0)
let seq = 0
function reset() { page.value = 1; anchor.value = 0; load() }
async function load() {
  const request = ++seq
  if (hid.value && !Number.isInteger(+hid.value)) { problem.value = '主机 ID 需为数字'; return }
  try {
    const [ps, data] = await Promise.all([
      api.get('/api/backup/policies'),
      api.get('/api/backup/snapshots?limit=10&page=' + page.value + '&anchor=' + (page.value > 1 ? anchor.value : 0) + '&policy_id=' + pid.value + '&host_id=' + (Number(hid.value) || 0) + '&status=' + status.value + '&changed_only=' + changedOnly.value),
    ])
    if (request !== seq) return
    policies.value = Array.isArray(ps) ? ps : []
    snapshots.value = Array.isArray(data?.items) ? data.items : (Array.isArray(data) ? data : [])
    total.value = Number(data?.total ?? snapshots.value.length)
    anchor.value = Number(data?.anchor || 0)
    problem.value = ''
  } catch (e: any) { if (request === seq) problem.value = '列表暂未更新：' + e.message }
}
async function editPolicy(p: any, key = '', paths = '') {
  if (demo) { problem.value = '体验站禁止执行备份，请在自建部署中配置策略'; return }
  try {
    hosts.value = await api.get('/api/backup/targets?org=' + (p?.org_id || 0))
    editing.value = p
    form.value = p ? { ...p, hostSel: (p.host_ids || '').split(',').filter(Boolean), chanList: (p.channels || '').split(',').filter(Boolean) } : { ...emptyForm(), name: key ? presetName(key) + '备份' : '', paths }
    showForm.value = true; err.value = ''
  } catch (e: any) { problem.value = e.message }
}
function openPolicy() { editPolicy(null) }
function makePolicy(key: string, paths: string) { editPolicy(null, key, paths) }
async function verify(s: any) {
  verifying.value = true; verified.value = ''
  try { const r = await api.get('/api/backup/snapshots/' + s.id + '/verify'); if (detail.value?.id === s.id) verified.value = r.files + ' 个文件校验通过' }
  catch (e: any) { if (detail.value?.id === s.id) verified.value = e.message }
  finally { verifying.value = false }
}
async function savePolicy() {
  if (form.value.enabled && !form.value.hostSel.length && !confirm('确认覆盖本租户全部 Linux 主机，包括后续新增的主机？')) return
  busy.value = true; err.value = ''
  const body = {
    name: form.value.name, host_ids: form.value.hostSel.filter((x: string) => x).join(','),
    paths: form.value.paths, interval_hours: form.value.interval_hours, keep: form.value.keep,
    diff_notify: form.value.diff_notify, ai_review: form.value.ai_review,
    channels: form.value.chanList.join(','), enabled: form.value.enabled,
  }
  try {
    if (editing.value) await api.put(`/api/backup/policies/${editing.value.id}`, body)
    else await api.post('/api/backup/policies', body)
    showForm.value = false
    await load()
  } catch (e: any) { err.value = e.message || '保存失败' }
  finally { busy.value = false }
}
async function runNow(p: any) {
  running.value = p.id
  try {
    await api.post(`/api/backup/policies/${p.id}/run-now`, {})
    for (let i = 0; i < 12; i++) {
      await new Promise(r => setTimeout(r, 5000))
      await load()
      if (!policies.value.find(x => x.id === p.id)?.health?.running) break
    }
  } catch (e: any) { alert(e.message) }
  finally { running.value = null }
}
async function delPolicy(p: any) {
  if (!confirm('确认永久删除「' + p.name + '」和 ' + p.health.snapshots + ' 份快照？此操作不可撤销。')) return
  try { await api.del('/api/backup/policies/' + p.id + '?confirm_count=' + p.health.snapshots); pid.value = 0; reset() } catch (e: any) { problem.value = e.message }
}
async function openSnap(s: any) {
  verified.value = ''
  if (!canManage.value && !demo) { detail.value = s; return }
  try {
    const full = await api.get('/api/backup/snapshots/' + s.id)
    detail.value = full && typeof full === 'object' ? { ...s, ...full } : s
  } catch {
    detail.value = s
  }
}
async function download(s: any) {
  const tok = localStorage.getItem('aibotops_token')
  try {
    const resp = await fetch(API_BASE + `/api/backup/snapshots/${s.id}/download`, { headers: { Authorization: 'Bearer ' + tok } })
    if (!resp.ok) { const e = await resp.json().catch(() => ({})); throw new Error(e.detail || ('状态码 ' + resp.status)) }
    const blob = await resp.blob()
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url; a.download = `backup_${s.host_name}_${s.id}.zip`; document.body.appendChild(a); a.click()
    a.remove(); URL.revokeObjectURL(url)
  } catch (e: any) { alert('下载失败：' + e.message) }
}

let timer: any
onMounted(async () => {
  await load()
  try { presets.value = await api.get('/api/backup/presets') } catch { /* */ }
  try { channels.value = await api.get('/api/monitor/channels') } catch { /* */ }
  timer = setInterval(load, 30000)
})
onBeforeUnmount(() => clearInterval(timer))
</script>

<style scoped>
.bk-hid { width: 110px; }
.presets { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding: 12px 16px; margin-bottom: 14px; }
.preset { font-size: 12px; padding: 4px 12px; border: 1px solid var(--border); border-radius: 999px; cursor: pointer; background: var(--bg-soft); color: var(--text-dim); }
.preset:hover { border-color: var(--neon); color: var(--neon); background: var(--neon-dim); }
.policy { padding: 15px 16px; display: flex; flex-direction: column; gap: 8px; }
.policy.off { opacity: .62; }
.p-head { display: flex; align-items: center; gap: 8px; font-size: 14px; flex-wrap: wrap; }
.p-meta { word-break: break-all; line-height: 1.5; }
.p-foot { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; border-top: 1px solid var(--line); padding-top: 10px; margin-top: 2px; }
.p-acts { display: flex; gap: 6px; flex-wrap: wrap; }
.s-st { font-size: 11px; padding: 2px 7px; border-radius: 4px; background: var(--border); color: var(--text-dim); white-space: nowrap; }
.s-st.st-first { background: rgba(36,91,205,.12); color: var(--neon); }
.s-st.st-failed { background: rgba(248,113,113,.15); color: var(--red); }
.tag { font-size: 11px; padding: 2px 7px; border-radius: 4px; white-space: nowrap; }
.tag.green { background: #e6f6ef; color: #08724f; }
.tag.blue { background: #ecf3ff; color: var(--neon); }
.tag.gray { background: #eef2f7; color: var(--text-dim); }
.tag.orange { background: #fff4e2; color: #a85a08; }
.tag.red { background: #fdecea; color: #b4342d; }
.bk-empty { text-align: center; padding: 30px; font-size: 13px; }
.bk-verify { padding: 8px 12px; border-radius: 8px; background: #e6f6ef; color: #08724f; font-size: 12.5px; font-weight: 600; }
.ai-box { background: #f2f6ff; border: 1px solid #d4e2fc; border-radius: 9px; padding: 11px 14px; font-size: 13px; line-height: 1.65; color: var(--text); }
.small { font-size: 11.5px; }
.mono { font-family: Consolas, monospace; }
.mini { padding: 3px 9px; font-size: 11.5px; }
.mini.danger { color: var(--red); }
.mini.primary { background: var(--neon); border-color: var(--neon); color: #fff; }
.chk, .chk-row { display: inline-flex; align-items: center; gap: 6px; font-size: 12.5px; color: var(--text-dim); cursor: pointer; }
.problem9 { color: #a85a08; font-size: 12.5px; margin: 0 0 10px; }
.dlg h3 { margin: 0 0 12px; font-size: 16px; }
.dlg { display: flex; flex-direction: column; gap: 10px; }
.dlg label { display: flex; flex-direction: column; gap: 5px; font-size: 12.5px; color: var(--text-dim); }
.dlg input, .dlg select, .dlg textarea { background: var(--panel); border: 1px solid var(--control); color: var(--text); border-radius: 6px; padding: 7px 10px; font-size: 13px; }
.dlg em { font-style: normal; font-size: 11px; }
.grid3 { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 10px; }
.grid3 .chk-row { align-self: end; padding-bottom: 8px; }
.chan-pick { display: flex; gap: 12px; flex-wrap: wrap; }
.dlg-act { display: flex; justify-content: flex-end; gap: 8px; margin-top: 8px; }
.err-msg { color: var(--red); font-size: 12px; }
@media (max-width: 760px) { .grid3 { grid-template-columns: 1fr; } .bk-hid { width: 90px; } }
</style>
