<template>
  <div class="page">
    <div class="ws-head">
      <div class="ws-title">
        <h2>知识库</h2>
        <span class="ws-pill">{{ '共 ' + total + ' 张经验卡' }}</span>
        <span class="ws-sub">AI 排障仅引用已审核卡片；待审内容请先核实依据与适用范围再通过。</span>
      </div>
      <div class="ws-acts">
        <button @click="seed" v-if="isAdmin">导入内置经验</button>
        <button v-if="canWrite" class="primary" @click="openForm()">＋ 新建经验卡</button>
      </div>
    </div>

    <div class="pending-banner" v-if="pendingCount" @click="filterPending = !filterPending; load()">
      <span>{{ '⚠ ' + pendingCount + ' 张 AI 沉淀经验卡待审核' }}</span>
      <span class="lnk">{{ filterPending ? '返回全部 →' : '只看待审 →' }}</span>
    </div>

    <!-- 单行统一工具栏 -->
    <div class="ws-toolbar">
      <div class="ws-seg" role="group" aria-label="知识库分类">
        <button v-for="c in ['', 'incident', 'howto', 'env', 'general']" :key="c" type="button" :aria-pressed="filterCat === c" :class="{ on: filterCat === c }" @click="filterCat = c; load()">
          {{ c ? catName(c) : '全部' }}
        </button>
      </div>
      <input v-model="query" class="ws-search" placeholder="搜索标题、标签或正文…" @keyup.enter="doSearch" />
      <button class="mini primary" @click="doSearch">搜索</button>
      <button v-if="lastQuery" class="mini" @click="clearSearch">清除</button>
      <div class="ws-spacer">
        <button class="mini" :class="{ active: popular }" @click="popular = !popular; load()">{{ popular ? '按引用量' : '按最新' }}</button>
        <button class="mini" @click="load(pageNo)">刷新</button>
      </div>
    </div>

    <div v-if="problem" class="warn-tag" role="alert">{{ problem }}</div>
    <template v-else>
      <div v-if="loading" class="empty dim">正在加载…</div>
      <div v-else-if="items.length" class="ws-grid-2">
        <div v-for="k in items" :key="k.id" class="card kb-card" :class="{ pending: !k.reviewed }" @click="view(k.id)">
          <div class="c-head">
            <span class="cat" :class="k.category">{{ catName(k.category) }}</span>
            <b>{{ '#' + k.id + ' ' + k.title }}</b>
            <span v-if="k.created_by === 'ai'" class="ai-tag">AI</span>
            <span v-if="!k.reviewed" class="ai-tag warn-tag">待审</span>
          </div>
          <div class="c-meta dim">
            <span>{{ '引用 ' + k.usage_count + ' 次 · 更新 ' + (k.updated_at || '').replace('T', ' ').slice(0, 16) }}</span>
            <span v-if="k.tags" class="kb-tags">{{ (k.tags || '').split(',').filter(Boolean).map((t: string) => '#' + t).join(' ') }}</span>
          </div>
        </div>
      </div>
      <div v-else class="card dim empty">未找到匹配的经验卡</div>
      <div class="kb-pager" v-if="total > 20">
        <button class="mini" :disabled="pageNo <= 1" @click="load(pageNo - 1)">上一页</button>
        <span class="dim small">{{ pageNo + ' / ' + Math.ceil(total / 20) }}</span>
        <button class="mini" :disabled="pageNo * 20 >= total" @click="load(pageNo + 1)">下一页</button>
      </div>
    </template>

    <!-- 三级右侧宽抽屉：SOP 知识阅读与审核 -->
    <WsDrawer
      :open="!!detail"
      wide
      :title="detail ? detail.title : ''"
      :subtitle="detail ? '#' + detail.id + ' · ' + (detail.created_by === 'ai' ? 'AI 沉淀' : '人工创建') + ' · 引用 ' + detail.usage_count + ' 次 · ' + (detail.updated_at || '').replace('T', ' ').slice(0, 16) : ''"
      @close="detail = null"
    >
      <template #badge v-if="detail">
        <span class="cat" :class="detail.category">{{ catName(detail.category) }}</span>
        <span v-if="!detail.reviewed" class="ai-tag warn-tag">待审</span>
        <span v-else class="ai-tag ok-tag">已审核</span>
      </template>
      <template v-if="detail">
        <div v-if="detail.tags" class="dim small">{{ '标签：' + detail.tags }}</div>
        <pre class="ws-code-box light wrap kb-content">{{ detail.content }}</pre>
      </template>
      <template #footer v-if="detail">
        <button v-if="isAdmin" class="mini danger" @click="del(detail)">删除</button>
        <button v-if="canWrite" @click="openForm(detail)">编辑</button>
        <button v-if="canWrite && !detail.reviewed" class="primary" @click="review(detail)">审核通过</button>
        <button @click="detail = null">关闭</button>
      </template>
    </WsDrawer>

    <!-- 新建/编辑弹窗 -->
    <div class="ws-modal-mask" v-if="showForm" @click.self="showForm = false">
      <div class="ws-modal wide">
        <div class="dlg">
          <h3>{{ form.id ? '编辑经验卡' : '新建经验卡' }}</h3>
          <label>标题<input v-model="form.title" placeholder="如：MySQL 连接数打满的排查与处置" /></label>
          <div class="row">
            <label>分类
              <select v-model="form.category">
                <option value="incident">故障复盘</option>
                <option value="howto">操作手册</option>
                <option value="env">环境备忘</option>
                <option value="general">通用</option>
              </select>
            </label>
            <label>标签（逗号分隔）<input v-model="form.tags" placeholder="mysql,连接数" /></label>
          </div>
          <label>内容（Markdown）
            <textarea v-model="form.content" rows="12" placeholder="现象 → 根因 → 解决步骤 → 预防建议"></textarea>
          </label>
          <div class="dlg-act">
            <button @click="showForm = false">取消</button>
            <button class="primary" @click="save">保存</button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onActivated, onMounted } from 'vue'
import { api } from '../api'
import { auth, can } from '../auth'
import WsDrawer from '../components/WsDrawer.vue'

const isAdmin = computed(() => auth.user?.is_admin)
const items = ref<any[]>([])
const query = ref('')
const lastQuery = ref('')
const filterCat = ref('')
const filterPending = ref(false)
const detail = ref<any>(null)
const showForm = ref(false)
const emptyForm = () => ({ id: 0, title: '', category: 'incident', tags: '', content: '', reviewed: true })
const form = ref<any>(emptyForm())

const catName = (c: string) => ({ incident: '故障复盘', howto: '操作手册', env: '环境备忘', general: '通用' }[c] || c)
const canWrite = computed(() => can('kb_write'))
const pageNo = ref(1), total = ref(0), pendingCount = ref(0), popular = ref(false), problem = ref(''), loading = ref(false)
let serial = 0, viewSerial = 0
async function load(page = 1) {
  const key = ++serial
  loading.value = true; problem.value = ''; items.value = []
  try {
    const q = new URLSearchParams({ page: String(page), limit: '20', category: filterCat.value, q: lastQuery.value, popular: String(popular.value) })
    if (filterPending.value) q.set('reviewed', 'false')
    const data = await api.get('/api/kb/items?' + q)
    if (serial !== key) return
    if (!Array.isArray(data.items)) throw Error('知识库响应异常')
    items.value = data.items; total.value = data.total; pendingCount.value = data.pending; pageNo.value = data.page
  } catch (e: any) { if (key === serial) problem.value = e.message || '知识库暂不可用' }
  finally { if (key === serial) loading.value = false }
}
function doSearch() { lastQuery.value = query.value.trim(); load() }
function clearSearch() { lastQuery.value = query.value = ''; load() }
async function view(id: number) {
  const key = ++viewSerial
  try { const r = await api.get('/api/kb/items/' + id); if (key === viewSerial) detail.value = r }
  catch (e: any) { alert(e.message) }
}
function openForm(k?: any) {
  detail.value = null
  form.value = k ? { id: k.id, title: k.title, category: k.category, tags: k.tags || '', content: k.content || '', reviewed: k.reviewed } : emptyForm()
  showForm.value = true
}
async function save() {
  const f = form.value
  if (!f.title || !f.content) return alert('标题和内容必填')
  const body = { title: f.title, category: f.category, tags: f.tags, content: f.content, reviewed: f.reviewed }
  try {
    if (f.id) await api.put(`/api/kb/items/${f.id}`, body)
    else await api.post('/api/kb/items', body)
    showForm.value = false; load()
  } catch (e: any) { alert(e.message || '保存失败') }
}
async function review(k: any) {
  if (!confirm('确认审核通过？AI 将可以引用该卡片。')) return
  try { await api.put('/api/kb/items/' + k.id + '/review') } catch (e: any) { alert(e.message); return }
  detail.value = null; load()
}
async function del(k: any) {
  if (!confirm(`删除经验卡「${k.title}」？`)) return
  await api.del(`/api/kb/items/${k.id}`)
  detail.value = null; load()
}
async function seed() {
  const r = await api.post('/api/kb/seed')
  alert(`内置经验导入完成：新增 ${r.added} 张，共 ${r.total} 张`)
  load()
}
onMounted(() => load())
onActivated(() => { if (!loading.value) load(pageNo.value) })
</script>

<style scoped>
.pending-banner { background: #fff4e2; border: 1px solid #f59e0b66; color: #9b540a; border-radius: 9px; padding: 9px 14px; font-size: 13px; margin-bottom: 12px; cursor: pointer; display: flex; justify-content: space-between; align-items: center; }
.lnk { color: var(--neon); font-weight: 600; }
.kb-card { padding: 15px 16px; display: flex; flex-direction: column; gap: 10px; cursor: pointer; transition: border-color .15s; }
.kb-card:hover { border-color: #9bbcf3; }
.kb-card.pending { border-color: #f59e0b99; }
.c-head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 14px; color: var(--text); }
.c-meta { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 12px; border-top: 1px solid var(--line); padding-top: 8px; margin-top: auto; }
.kb-tags { color: var(--neon); }
.kb-pager { display: flex; justify-content: flex-end; align-items: center; gap: 8px; margin-top: 14px; }
.kb-content { max-height: 68vh; font-family: inherit; font-size: 13.5px; line-height: 1.85; }
.cat { padding: 2px 7px; border-radius: 4px; font-size: 11px; white-space: nowrap; }
.cat.incident { background: #fdecea; color: #b4342d; }
.cat.howto { background: #ecf3ff; color: var(--neon); }
.cat.env { background: #e6f6ef; color: #08724f; }
.cat.general { background: #eef2f7; color: var(--text-dim); }
.ai-tag { background: #ecf3ff; color: var(--neon); font-size: 10.5px; padding: 2px 6px; border-radius: 4px; }
.warn-tag { background: #fff4e2; color: #a85a08; }
.ok-tag { background: #e6f6ef; color: #08724f; }
.active { border-color: var(--neon); color: var(--neon); background: var(--neon-dim); }
.mini { padding: 3px 9px; font-size: 11.5px; }
.mini.primary { background: var(--neon); border-color: var(--neon); color: #fff; }
.mini.danger { color: var(--red); }
.empty { text-align: center; padding: 34px; font-size: 13px; }
.small { font-size: 11.5px; }
.dlg h3 { margin: 0 0 12px; font-size: 16px; }
.dlg { display: flex; flex-direction: column; gap: 10px; }
.dlg label { display: flex; flex-direction: column; gap: 5px; font-size: 12.5px; color: var(--text-dim); }
.dlg input, .dlg textarea, .dlg select { width: 100%; background: var(--panel); border: 1px solid var(--control); color: var(--text); border-radius: 6px; padding: 7px 10px; font-size: 13px; box-sizing: border-box; }
.dlg .row { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.dlg-act { display: flex; justify-content: flex-end; gap: 8px; margin-top: 8px; }
@media (max-width: 600px) { .dlg .row { grid-template-columns: 1fr; } }
</style>
