<template>
  <div class="page">
    <div class="ws-head">
      <div class="ws-title">
        <h2>脚本库</h2>
        <span class="ws-pill">{{ '共 ' + scripts.length + ' 个脚本' }}</span>
        <span class="ws-sub">入库自动风险预分级，命中黑名单拒绝；执行仍走实时 risk.py 分级与审批闸门，AI 生成脚本须审核通过后方可执行。</span>
      </div>
      <div class="ws-acts">
        <button @click="seed" v-if="isAdmin" title="导入内置常用巡检脚本（幂等）">导入内置脚本</button>
        <button class="primary" @click="openForm()" v-if="canEdit">＋ 新建脚本</button>
      </div>
    </div>

    <div class="pending-banner" v-if="pendingCount" @click="filterPending = !filterPending">
      <span>{{ '⚠ ' + pendingCount + ' 个 AI 生成脚本待审核' }}</span>
      <span class="lnk">{{ filterPending ? '显示全部 →' : '只看待审 →' }}</span>
    </div>

    <div class="ws-toolbar">
      <div class="ws-seg" role="group" aria-label="脚本分类">
        <button v-for="c in CATS" :key="c.k" type="button" :aria-pressed="cat === c.k" :class="{ on: cat === c.k }" @click="cat = c.k; load()">
          {{ c.n }}<span v-if="c.k && countByCat[c.k]" class="ws-cnt">{{ countByCat[c.k] }}</span>
        </button>
      </div>
      <div class="ws-spacer">
        <input v-model="kw" class="ws-search" placeholder="搜索名称、标签或说明…" @input="load" />
      </div>
    </div>

    <!-- 双列脚本卡片网格 -->
    <div class="ws-grid-2" v-if="filtered.length">
      <div v-for="s in filtered" :key="s.id" class="card script-card" :class="{ unreviewed: !s.reviewed }" @click="inspect = s">
        <div class="sc-head">
          <b>{{ s.name }}</b>
          <span class="tag" :class="riskCls(s.risk_level)">{{ riskName(s.risk_level) }}</span>
          <span class="tag gray">{{ catName(s.category) }}</span>
          <span v-if="!s.reviewed" class="tag yellow">AI待审</span>
          <span v-if="!s.enabled" class="tag gray">停用</span>
        </div>
        <div class="dim small sc-desc">{{ s.description || '点击查看脚本源码与风险预检信息' }}</div>
        <div class="sc-snippet mono">{{ snippet(s.content) }}</div>
        <div class="sc-foot" @click.stop>
          <span class="dim small">{{ '使用 ' + s.use_count + ' 次 · ' + (s.created_by.startsWith('ai') ? 'AI' : s.created_by.replace('human:', '')) }}</span>
          <div class="sc-acts">
            <button class="mini" @click="inspect = s">详情</button>
            <button class="mini primary" @click="openRun(s)" v-if="s.reviewed && s.enabled && canRun">执行</button>
            <button class="mini ok" @click="review(s)" v-if="!s.reviewed && isAdmin">审核通过</button>
          </div>
        </div>
      </div>
    </div>
    <div v-else class="card empty dim">暂无脚本。点击「新建脚本」创建，或「导入内置脚本」导入常用巡检脚本。</div>

    <!-- 三级右侧宽抽屉：脚本源码检视与执行 -->
    <WsDrawer
      :open="!!inspect"
      wide
      :title="inspect ? inspect.name : ''"
      :subtitle="inspect ? catName(inspect.category) + ' · ' + (inspect.asset_types || 'linux') + ' · 使用 ' + inspect.use_count + ' 次' : ''"
      @close="inspect = null"
    >
      <template #badge v-if="inspect">
        <span class="tag" :class="riskCls(inspect.risk_level)">{{ riskName(inspect.risk_level) }}</span>
        <span v-if="!inspect.reviewed" class="tag yellow">AI待审</span>
      </template>
      <template v-if="inspect">
        <div class="ws-kv">
          <div><small>风险预分级</small><b>{{ riskName(inspect.risk_level) }}</b></div>
          <div><small>脚本分类</small><span>{{ catName(inspect.category) }}</span></div>
          <div><small>适用资产</small><span>{{ inspect.asset_types || 'linux' }}</span></div>
          <div><small>来源</small><span>{{ inspect.created_by.startsWith('ai') ? 'AI 生成' : inspect.created_by.replace('human:', '') }}</span></div>
        </div>
        <div class="ws-drawer-sec" v-if="inspect.description">
          <h4>脚本说明</h4>
          <p class="sc-dp">{{ inspect.description }}</p>
        </div>
        <div class="ws-drawer-sec">
          <div class="ws-drawer-sec-head">
            <b>脚本源码</b>
            <button class="mini" @click="copyContent(inspect)">复制内容</button>
          </div>
          <pre class="ws-code-box">{{ inspect.content }}</pre>
        </div>
        <div v-if="inspect.tags" class="dim small">{{ '标签：' + inspect.tags }}</div>
      </template>
      <template #footer v-if="inspect">
        <button class="mini danger" @click="del(inspect); inspect = null" v-if="canEdit">删除</button>
        <button @click="openForm(inspect); inspect = null" v-if="canEdit">编辑</button>
        <button v-if="!inspect.reviewed && isAdmin" @click="review(inspect)">审核通过</button>
        <button class="primary" @click="openRun(inspect); inspect = null" v-if="inspect.reviewed && inspect.enabled && canRun">选择主机执行</button>
        <button @click="inspect = null">关闭</button>
      </template>
    </WsDrawer>

    <!-- 编辑弹窗 -->
    <div v-if="showForm" class="ws-modal-mask" @click.self="showForm = false">
      <div class="ws-modal wide">
        <div class="dlg">
          <h3>{{ editing ? '编辑脚本' : '新建脚本' }}</h3>
          <label class="fld">名称 * <input v-model="form.name" placeholder="如：清理 journal 日志释放磁盘" /></label>
          <div class="grid2">
            <label class="fld">分类
              <select v-model="form.category">
                <option v-for="c in CATS.filter(x => x.k)" :key="c.k" :value="c.k">{{ c.n }}</option>
              </select>
            </label>
            <label class="fld">适用资产
              <select v-model="form.asset_types">
                <option value="linux">Linux</option><option value="windows">Windows</option>
                <option value="network">网络设备</option><option value="database">数据库</option>
              </select>
            </label>
          </div>
          <label class="fld">说明 <input v-model="form.description" placeholder="这个脚本做什么、什么场景使用" /></label>
          <label class="fld">脚本内容 *
            <textarea v-model="form.content" rows="10" class="mono" @input="previewRisk" placeholder="#!/bin/bash&#10;df -h"></textarea>
          </label>
          <div v-if="riskPreview" class="risk-preview" :class="'rp-' + riskPreview.risk">
            {{ '预分级：' + riskName(riskPreview.blocked ? 'blocked' : riskPreview.risk) + (riskPreview.reason ? ' · ' + riskPreview.reason : '') }}
          </div>
          <label class="fld">标签 <input v-model="form.tags" placeholder="逗号分隔，如：磁盘,清理" /></label>
          <div v-if="err" class="err">{{ err }}</div>
          <div class="modal-actions">
            <button @click="showForm = false">取消</button>
            <button class="primary" @click="save" :disabled="busy">保存</button>
          </div>
        </div>
      </div>
    </div>

    <!-- 执行弹窗 -->
    <div v-if="runTarget" class="ws-modal-mask" @click.self="!busy && (runTarget = null)">
      <div class="ws-modal">
        <div class="dlg">
          <h3>{{ '执行「' + runTarget.name + '」' }}</h3>
          <p class="dim small">{{ '将走标准执行流水线：实时风险分级 → read 自动放行 / change、danger 进入审批。当前预分级：' + riskName(runTarget.risk_level) }}</p>
          <div class="host-pick">
            <label v-for="h in runHosts" :key="h.id" class="chk-row">
              <input type="checkbox" :value="h.id" v-model="runHostIds" /> {{ h.name }} <span class="dim mono small">{{ h.ip }}</span>
            </label>
            <div v-if="!runHosts.length" class="dim small">没有适配该脚本资产类型的主机</div>
          </div>
          <div v-if="runErr" class="err">{{ runErr }}</div>
          <div v-if="runResult" class="ok-msg">{{ '已创建任务 #' + runResult.id + '，可在下方审批并查看执行结果。' }}</div>
          <ApprovalCard v-if="runResult" :key="runResult.id" :job-id="runResult.id" />
          <div class="modal-actions">
            <button @click="runTarget = null" :disabled="busy">关闭</button>
            <button class="primary" @click="doRun" :disabled="busy || !runHostIds.length || !!runResult">
              {{ runResult ? '已提交' : '执行（' + runHostIds.length + ' 台）' }}
            </button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import ApprovalCard from '../components/ApprovalCard.vue'
import WsDrawer from '../components/WsDrawer.vue'
import { api } from '../api'
import { can, auth } from '../auth'

const CATS = [
  { k: '', n: '全部' }, { k: 'inspect', n: '巡检查看' }, { k: 'deploy', n: '部署发布' },
  { k: 'backup', n: '备份' }, { k: 'restore', n: '恢复' }, { k: 'cleanup', n: '清理' },
  { k: 'security', n: '安全加固' }, { k: 'other', n: '其他' },
]
const RISK_NAMES: any = { read: '只读', change: '需审批', danger: '危险', blocked: '黑名单' }

const canEdit = computed(() => can('exec_submit'))
const canRun = computed(() => can('exec_submit'))
const isAdmin = computed(() => auth.user?.is_admin)

const scripts = ref<any[]>([])
const kw = ref('')
const cat = ref('')
const filterPending = ref(false)
const hosts = ref<any[]>([])
const inspect = ref<any>(null)

const showForm = ref(false)
const editing = ref<any>(null)
const form = ref<any>({})
const riskPreview = ref<any>(null)
const err = ref('')
const busy = ref(false)

const runTarget = ref<any>(null)
const runHostIds = ref<number[]>([])
const runErr = ref('')
const runResult = ref<any>(null)

const pendingCount = computed(() => scripts.value.filter(s => !s.reviewed).length)
const countByCat = computed(() => {
  const m: any = {}
  for (const s of scripts.value) m[s.category] = (m[s.category] || 0) + 1
  return m
})
const filtered = computed(() => filterPending.value ? scripts.value.filter(s => !s.reviewed) : scripts.value)
const riskName = (l: string) => RISK_NAMES[l] || l
const riskCls = (l: string) => ({ read: 'green', change: 'yellow', danger: 'red', blocked: 'red' }[l] || 'gray')
const catName = (k: string) => (CATS.find(c => c.k === k) || { n: k }).n
const snippet = (s: string) => String(s || '').split('\n').slice(0, 2).join('\n').slice(0, 110)

async function load() {
  const rows = await api.get('/api/scripts' + (cat.value ? `?category=${cat.value}` : ''))
  let list = Array.isArray(rows) ? rows : []
  if (kw.value) {
    const k = kw.value.toLowerCase()
    list = list.filter((s: any) => s.name.toLowerCase().includes(k) || (s.tags || '').toLowerCase().includes(k) || (s.description || '').toLowerCase().includes(k))
  }
  scripts.value = list
}
function openForm(s?: any) {
  editing.value = s || null; err.value = ''; riskPreview.value = null
  form.value = s ? { ...s } : { name: '', category: 'inspect', description: '', content: '#!/bin/bash\n', asset_types: 'linux', tags: '', enabled: true }
  showForm.value = true
}
let riskTimer: any
async function previewRisk() {
  clearTimeout(riskTimer)
  riskTimer = setTimeout(async () => {
    if (!form.value.content?.trim()) { riskPreview.value = null; return }
    try { riskPreview.value = await api.post('/api/exec/classify', { script: form.value.content, host_ids: [] }) } catch { /* */ }
  }, 400)
}
async function save() {
  busy.value = true; err.value = ''
  try {
    if (editing.value) await api.put(`/api/scripts/${editing.value.id}`, form.value)
    else await api.post('/api/scripts', form.value)
    showForm.value = false
    await load()
  } catch (e: any) { err.value = e.message }
  finally { busy.value = false }
}
async function review(s: any) {
  await api.post(`/api/scripts/${s.id}/review`, {})
  await load()
  if (inspect.value?.id === s.id) inspect.value = scripts.value.find(x => x.id === s.id) || null
}
async function del(s: any) {
  await api.del(`/api/scripts/${s.id}`)
  await load()
}
async function seed() {
  const r = await api.post('/api/scripts/seed', {})
  alert(r.added ? `已导入 ${r.added} 个内置脚本` : '内置脚本都已存在，无新增')
  await load()
}
function copyContent(s: any) { navigator.clipboard?.writeText(s.content) }
const runHosts = computed(() => {
  if (!runTarget.value) return []
  const types = (runTarget.value.asset_types || 'linux').split(',')
  return hosts.value.filter((h: any) => types.includes(h.asset_type || 'linux'))
})
function openRun(s: any) { runTarget.value = s; runHostIds.value = []; runErr.value = ''; runResult.value = null }
async function doRun() {
  if (busy.value || runResult.value) return
  busy.value = true; runErr.value = ''
  try {
    runResult.value = await api.post(`/api/scripts/${runTarget.value.id}/run`, { host_ids: runHostIds.value })
    window.dispatchEvent(new Event('aibotops-jobs-updated'))
    await load()
  } catch (e: any) { runErr.value = e.message }
  finally { busy.value = false }
}
onMounted(async () => {
  await load()
  try { hosts.value = await api.get('/api/hosts') } catch { /* */ }
})
</script>

<style scoped>
.pending-banner { background: #fff4e2; border: 1px solid #f59e0b66; border-radius: 9px; padding: 9px 14px; font-size: 13px; color: #9b540a; margin-bottom: 12px; cursor: pointer; display: flex; justify-content: space-between; align-items: center; gap: 10px; }
.lnk { color: var(--neon); font-weight: 600; }
.script-card { padding: 15px 16px; display: flex; flex-direction: column; gap: 9px; cursor: pointer; transition: border-color .15s; }
.script-card:hover { border-color: #9bbcf3; }
.script-card.unreviewed { border-color: #f59e0b99; }
.sc-head { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; font-size: 14.5px; }
.sc-desc { line-height: 1.5; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.sc-snippet { background: #0f172a; color: #cbd5e1; border-radius: 7px; padding: 8px 10px; font-size: 11.5px; line-height: 1.5; overflow: hidden; white-space: pre; text-overflow: ellipsis; max-height: 54px; }
.sc-foot { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; border-top: 1px solid var(--line); padding-top: 9px; margin-top: auto; }
.sc-acts { display: flex; gap: 6px; }
.sc-dp { margin: 0; font-size: 13px; color: var(--text-dim); line-height: 1.6; }
.tag { font-size: 11px; padding: 2px 7px; border-radius: 4px; white-space: nowrap; }
.tag.green { background: #e6f6ef; color: #08724f; }
.tag.yellow { background: #fff4e2; color: #a85a08; }
.tag.red { background: #fdecea; color: #b4342d; }
.tag.gray { background: #eef2f7; color: var(--text-dim); }
.mini { padding: 3px 9px; font-size: 11.5px; }
.mini.primary { background: var(--neon); border-color: var(--neon); color: #fff; }
.mini.danger { color: var(--red); }
.mini.ok { color: #08724f; border-color: #139d6d66; }
.empty { text-align: center; padding: 36px; font-size: 13px; }
.dlg h3 { margin: 0 0 12px; font-size: 16px; }
.fld { display: flex; flex-direction: column; gap: 5px; font-size: 12.5px; color: var(--text-dim); margin-bottom: 11px; }
.fld input, .fld select, .fld textarea { background: var(--panel); border: 1px solid var(--control); color: var(--text); border-radius: 6px; padding: 7px 10px; font-size: 13px; }
.grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.risk-preview { font-size: 12.5px; padding: 8px 12px; border-radius: 7px; margin-bottom: 11px; border: 1px solid var(--border); }
.rp-read { color: #08724f; background: #e6f6ef; border-color: #139d6d44; }
.rp-change { color: #a85a08; background: #fff4e2; border-color: #f59e0b44; }
.rp-danger { color: #b4342d; background: #fdecea; border-color: #dc262644; }
.host-pick { max-height: 220px; overflow-y: auto; border: 1px solid var(--border); border-radius: 8px; padding: 8px 12px; margin: 10px 0; }
.chk-row { display: flex; align-items: center; gap: 7px; font-size: 12.5px; padding: 3px 0; color: var(--text); }
.modal-actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 14px; }
.err { color: var(--red); font-size: 12.5px; margin-top: 8px; }
.ok-msg { color: #08724f; font-size: 12.5px; margin-top: 8px; line-height: 1.6; }
.mono { font-family: Consolas, monospace; }
.small { font-size: 11.5px; }
@media (max-width: 600px) { .grid2 { grid-template-columns: 1fr; } }
</style>
