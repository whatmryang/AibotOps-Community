<template>
  <div class="page">
    <div class="top">
      <h2>脚本库</h2>
      <div>
        <button @click="seed" v-if="isAdmin" title="导入内置常用巡检脚本（幂等）">导入内置脚本</button>
        <button class="primary" @click="openForm()" v-if="canEdit">＋ 新脚本</button>
      </div>
    </div>
    <p class="hint dim">沉淀可复用运维脚本。入库时自动风险预分级（read/change/danger），命中黑名单拒绝入库；<b>执行仍走与批量执行完全相同的 risk.py 实时分级 + 审批闸门</b>。AI 对话保存的脚本强制「AI待审」，管理员审核后才能执行。</p>

    <!-- 待审横幅 -->
    <div class="pending-banner" v-if="pendingCount" @click="filterPending = !filterPending">
      ⚠ {{ pendingCount }} 个 AI 生成脚本待审核 <span class="lnk">{{ filterPending ? '显示全部' : '只看待审' }} →</span>
    </div>

    <!-- 筛选栏 -->
    <div class="filters">
      <input v-model="kw" placeholder="搜索名称/标签/描述…" style="width:220px" @input="load" />
      <a v-for="c in CATS" :key="c.k" class="fchip" :class="{ on: cat === c.k }" @click="cat = c.k; load()">
        {{ c.n }}<span v-if="countByCat[c.k]" class="cnt">{{ countByCat[c.k] }}</span>
      </a>
    </div>

    <!-- 脚本卡片列表 -->
    <div class="script-list">
      <div v-for="s in filtered" :key="s.id" class="card script-card" :class="{ unreviewed: !s.reviewed }">
        <div class="sc-head">
          <b>{{ s.name }}</b>
          <span class="tag" :class="riskCls(s.risk_level)">{{ riskName(s.risk_level) }}</span>
          <span class="tag gray">{{ catName(s.category) }}</span>
          <span v-if="!s.reviewed" class="tag yellow">AI待审</span>
          <span v-if="!s.enabled" class="tag gray">停用</span>
          <span class="right dim small">用过 {{ s.use_count }} 次 · {{ s.created_by.startsWith('ai') ? 'AI' : '' + s.created_by.replace('human:', '') }}</span>
        </div>
        <div class="dim small sc-desc" v-if="s.description">{{ s.description }}</div>
        <pre class="sc-content mono">{{ s.content.length > 300 ? s.content.slice(0, 300) + '…' : s.content }}</pre>
        <div class="sc-tags dim small" v-if="s.tags">{{ s.tags }}</div>
        <div class="sc-acts">
          <button class="mini primary" @click="openRun(s)" v-if="s.reviewed && s.enabled && canRun">▶ 执行</button>
          <button class="mini" @click="openForm(s)" v-if="canEdit">编辑</button>
          <button class="mini" @click="copyContent(s)">复制</button>
          <button class="mini ok" @click="review(s)" v-if="!s.reviewed && isAdmin">✓ 审核通过</button>
          <button class="mini danger" @click="del(s)" v-if="canEdit">删除</button>
        </div>
      </div>
      <div v-if="!filtered.length" class="dim empty">暂无脚本。点「＋ 新脚本」创建，或「导入内置脚本」导入内置常用巡检脚本</div>
    </div>

    <!-- 编辑弹窗 -->
    <div v-if="showForm" class="mask" @click.self="showForm = false">
      <div class="card modal wide">
        <h3>{{ editing ? '编辑' : '新' }}脚本</h3>
        <label class="fld">名称* <input v-model="form.name" placeholder="如：清理journal日志释放磁盘" /></label>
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
        <label class="fld">说明 <input v-model="form.description" placeholder="这个脚本做什么、什么场景用" /></label>
        <label class="fld">脚本内容*
          <textarea v-model="form.content" rows="10" class="mono" @input="previewRisk"
            placeholder="#!/bin/bash&#10;df -h"></textarea>
        </label>
        <div v-if="riskPreview" class="risk-preview" :class="'rp-' + riskPreview.risk">
          预分级：<b>{{ riskName(riskPreview.blocked ? 'blocked' : riskPreview.risk) }}</b>
          <span v-if="riskPreview.reason" class="dim"> · {{ riskPreview.reason }}</span>
        </div>
        <label class="fld">标签 <input v-model="form.tags" placeholder="逗号分隔，如：磁盘,清理" /></label>
        <div v-if="err" class="err">{{ err }}</div>
        <div class="modal-actions">
          <button @click="showForm = false">取消</button>
          <button class="primary" @click="save" :disabled="busy">保存</button>
        </div>
      </div>
    </div>

    <!-- 执行弹窗 -->
    <div v-if="runTarget" class="mask" @click.self="!busy && (runTarget = null)">
      <div class="card modal">
        <h3>执行「{{ runTarget.name }}」</h3>
        <p class="dim small">将走标准执行流水线：实时风险分级 → read 自动放行 / change、danger 进审批。当前预分级：<b :class="'txt-' + runTarget.risk_level">{{ riskName(runTarget.risk_level) }}</b></p>
        <div class="host-pick">
          <label v-for="h in runHosts" :key="h.id" class="chk-row">
            <input type="checkbox" :value="h.id" v-model="runHostIds" /> {{ h.name }} <span class="dim mono small">{{ h.ip }}</span>
          </label>
          <div v-if="!runHosts.length" class="dim small">没有适配该脚本资产类型的主机</div>
        </div>
        <div v-if="runErr" class="err">{{ runErr }}</div>
        <div v-if="runResult" class="ok-msg">已创建任务 #{{runResult.id}}，可在下方审批并查看执行结果。</div>
        <ApprovalCard v-if="runResult" :key="runResult.id" :job-id="runResult.id" />
        <div class="modal-actions">
          <button @click="runTarget = null" :disabled="busy">关闭</button>
          <button class="primary" @click="doRun" :disabled="busy || !runHostIds.length || !!runResult">
            {{ runResult ? '已提交' : `执行（${runHostIds.length} 台）` }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import ApprovalCard from '../components/ApprovalCard.vue'
import { api } from '../api'
import { can, auth } from '../auth'

const CATS = [{ k: '', n: '全部' }, { k: 'inspect', n: '巡检查看' }, { k: 'deploy', n: '部署发布' },
  { k: 'backup', n: '备份' }, { k: 'restore', n: '恢复' }, { k: 'cleanup', n: '清理' },
  { k: 'security', n: '安全加固' }, { k: 'other', n: '其他' }]
const RISK_NAMES: any = { read: '只读', change: '需审批', danger: '危险', blocked: '黑名单' }

const canEdit = computed(() => can('exec_submit'))
const canRun = computed(() => can('exec_submit'))
const isAdmin = computed(() => auth.user?.is_admin)

const scripts = ref<any[]>([])
const kw = ref('')
const cat = ref('')
const filterPending = ref(false)
const hosts = ref<any[]>([])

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
const filtered = computed(() => {
  let rows = scripts.value
  if (filterPending.value) rows = rows.filter(s => !s.reviewed)
  return rows
})

const riskName = (l: string) => RISK_NAMES[l] || l
const riskCls = (l: string) => ({ read: 'green', change: 'yellow', danger: 'red', blocked: 'red' }[l] || 'gray')
const catName = (k: string) => (CATS.find(c => c.k === k) || { n: k }).n

async function load() {
  scripts.value = await api.get('/api/scripts' + (cat.value ? `?category=${cat.value}` : ''))
  if (kw.value) {
    const k = kw.value.toLowerCase()
    scripts.value = scripts.value.filter((s: any) =>
      s.name.toLowerCase().includes(k) || (s.tags || '').toLowerCase().includes(k)
      || (s.description || '').toLowerCase().includes(k))
  }
}

function openForm(s?: any) {
  editing.value = s || null
  err.value = ''; riskPreview.value = null
  form.value = s
    ? { ...s }
    : { name: '', category: 'inspect', description: '', content: '#!/bin/bash\n', asset_types: 'linux', tags: '', enabled: true }
  showForm.value = true
}

let riskTimer: any
async function previewRisk() {
  clearTimeout(riskTimer)
  riskTimer = setTimeout(async () => {
    if (!form.value.content?.trim()) { riskPreview.value = null; return }
    try { riskPreview.value = await api.post('/api/exec/classify', { script: form.value.content, host_ids: [] }) }
    catch { /* */ }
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

function copyContent(s: any) {
  navigator.clipboard?.writeText(s.content)
}

const runHosts = computed(() => {
  if (!runTarget.value) return []
  const types = (runTarget.value.asset_types || 'linux').split(',')
  return hosts.value.filter((h: any) => types.includes(h.asset_type || 'linux'))
})

function openRun(s: any) {
  runTarget.value = s
  runHostIds.value = []
  runErr.value = ''
  runResult.value = null
}

async function doRun() {
  if(busy.value || runResult.value)return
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
.top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; }
.hint { font-size: 12px; margin-bottom: 12px; line-height: 1.7; }
.pending-banner { background: rgba(251,191,36,.08); border: 1px solid rgba(251,191,36,.4);
  border-radius: 9px; padding: 8px 14px; font-size: 12.5px; color: var(--yellow);
  margin-bottom: 12px; cursor: pointer; display: flex; justify-content: space-between; }
.lnk { color: var(--neon); }
.filters { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin-bottom: 12px; }
.filters input { background: var(--panel); border: 1px solid var(--control); color: var(--text); border-radius: 6px; padding: 6px 10px; font-size: 12.5px; }
.fchip { font-size: 12px; padding: 4px 12px; border: 1px solid var(--border); border-radius: 14px;
  cursor: pointer; color: var(--text-dim); }
.fchip.on { border-color: var(--neon); color: var(--neon); background: var(--neon-dim); }
.fchip .cnt { margin-left: 4px; opacity: .6; font-size: 10px; }
.script-list { display: flex; flex-direction: column; gap: 10px; }
.script-card { padding: 14px 16px; }
.script-card.unreviewed { border-color: rgba(251,191,36,.45); }
.sc-head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 14px; }
.sc-head .right { margin-left: auto; }
.sc-desc { margin-top: 5px; }
.sc-content { background: var(--panel); border: 1px solid var(--border); border-radius: 8px; padding: 10px 12px;
  font-size: 11.5px; color: var(--green); white-space: pre-wrap; word-break: break-all; margin: 8px 0; max-height: 160px; overflow: auto; }
.sc-tags { margin-bottom: 6px; }
.sc-acts { display: flex; gap: 6px; flex-wrap: wrap; }
.tag { font-size: 10px; padding: 1px 8px; border-radius: 4px; }
.tag.green { background: rgba(19,157,109,.15); color: var(--green); }
.tag.yellow { background: rgba(251,191,36,.15); color: var(--yellow); }
.tag.red { background: rgba(248,113,113,.15); color: var(--red); }
.tag.gray { background: var(--border); color: var(--text-dim); }
.mini { padding: 3px 11px; font-size: 11.5px; }
.mini.primary { background: linear-gradient(135deg, #2563eb, #1d4ed8); border-color: #3b82f6; color: #fff; }
.mini.danger { color: var(--red); }
.mini.ok { color: var(--green); border-color: rgba(19,157,109,.4); }
.empty { text-align: center; padding: 30px; font-size: 12.5px; }
.mask { position: fixed; inset: 0; background: rgba(5,8,15,.75); display: flex;
  align-items: center; justify-content: center; z-index: 50; }
.mask .modal { width: 560px; max-width: 94vw; max-height: 90vh; overflow-y: auto; padding: 22px; }
.mask .modal.wide { width: 640px; }
.mask .modal h3 { margin-bottom: 12px; font-size: 15px; }
.fld { display: flex; flex-direction: column; gap: 5px; font-size: 12.5px; color: var(--text-dim); margin-bottom: 11px; }
.fld input, .fld select, .fld textarea { background: var(--panel); border: 1px solid var(--control); color: var(--text);
  border-radius: 6px; padding: 7px 10px; font-size: 13px; }
.grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.risk-preview { font-size: 12.5px; padding: 7px 12px; border-radius: 7px; margin-bottom: 11px;
  border: 1px solid var(--border); }
.rp-read { color: var(--green); border-color: rgba(19,157,109,.4); }
.rp-change { color: var(--yellow); border-color: rgba(251,191,36,.4); }
.rp-danger { color: var(--red); border-color: rgba(248,113,113,.5); background: rgba(248,113,113,.06); }
.host-pick { max-height: 220px; overflow-y: auto; border: 1px solid var(--border); border-radius: 8px;
  padding: 8px 12px; margin: 10px 0; }
.chk-row { display: flex; align-items: center; gap: 7px; font-size: 12.5px; padding: 3px 0; color: var(--text); }
.modal-actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 14px; }
.err { color: var(--red); font-size: 12.5px; margin-top: 8px; }
.ok-msg { color: var(--green); font-size: 12.5px; margin-top: 8px; line-height: 1.6; }
.txt-read { color: var(--green); } .txt-change { color: var(--yellow); } .txt-danger { color: var(--red); }
.mono { font-family: Consolas, monospace; }
.small { font-size: 11px; }
</style>
