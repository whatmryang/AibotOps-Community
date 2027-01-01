<template>
  <div class="page">
    <div class="page-head">
      <h2>知识库</h2>
      <div class="head-act">
        <button class="btn" @click="seed" v-if="isAdmin">导入内置经验</button>
        <button v-if="canWrite" class="btn primary" @click="openForm()">＋新建经验卡</button>
      </div>
    </div>
    <p class="dim hint">AI 只引用已审核内容。打开待审卡片检查依据和适用范围，再决定是否通过。</p>
    <div class="kb-state"><b>{{total}} 张{{filterPending?'待审':''}}经验卡</b>
      <button :class="{active:filterPending}" @click="filterPending=!filterPending;load()">{{filterPending?'返回全部':'待审核 · '+pendingCount}}</button>
      <button :class="{active:popular}" @click="popular=!popular;load()">{{popular?'按引用量排序':'按最新排序'}}</button>
      <button @click="load(pageNo)">刷新</button>
    </div>
    <!-- 搜索 -->
    <div class="search-bar">
      <input v-model="query" placeholder="搜索标题、标签或正文" @keyup.enter="doSearch" />
      <button class="btn primary" @click="doSearch">搜索</button>
      <a v-if="lastQuery" class="lnk" @click="clearSearch">清除结果</a>
    </div>

    <div v-if="problem" class="warn-tag" role="alert">{{problem}}</div>
    <template v-else>
      <div class="cat-filter">
        <a v-for="c in ['', 'incident', 'howto', 'env', 'general']" :key="c"
           :class="{ on: filterCat === c }" @click="filterCat = c;load()">{{c?catName(c):'全部分类'}}</a>
      </div>
      <div v-if="loading" class="empty dim">正在加载…</div>
      <div v-for="k in items" :key="k.id" class="card" @click="view(k.id)">
        <div class="c-head">
          <span class="cat" :class="k.category">{{ catName(k.category) }}</span>
          <b>#{{k.id}}　{{ k.title }}</b>
          <span v-if="k.created_by === 'ai'" class="ai-tag">AI</span>
          <span v-if="!k.reviewed" class="ai-tag warn-tag">待审</span>
        </div>
        <div class="c-meta dim">引用 {{ k.usage_count }} 次 · 更新 {{ (k.updated_at || '').replace('T', ' ').slice(0, 16) }} · {{ (k.tags || '').split(',').filter(Boolean).map((t: string) => '#' + t).join(' ') }}</div>
      </div>
      <div v-if="!loading&&!items.length" class="dim empty">未找到经验卡</div>
      <div class="kb-state" v-if="total>20"><button :disabled="pageNo<=1" @click="load(pageNo-1)">上一页</button>{{pageNo}} / {{Math.ceil(total/20)}}<button :disabled="pageNo*20>=total" @click="load(pageNo+1)">下一页</button></div>
    </template>

    <!-- 详情弹窗 -->
    <div class="mask" v-if="detail" @click.self="detail = null">
      <div class="dlg">
        <h3>{{ detail.title }}
          <span class="cat" :class="detail.category">{{ catName(detail.category) }}</span>
          <span v-if="!detail.reviewed" class="ai-tag warn-tag">待审</span>
        </h3>
        <div class="dim meta">引用 {{ detail.usage_count }} 次 · {{ detail.created_by === 'ai' ? 'AI 沉淀' : '人工创建' }} · {{ (detail.updated_at || '').replace('T', ' ').slice(0, 16) }}</div>
        <pre class="content">{{ detail.content }}</pre>
        <div class="dlg-act">
          <button v-if="canWrite && !detail.reviewed" class="btn primary" @click="review(detail)">✓ 审核通过</button>
          <button v-if="canWrite" class="btn" @click="openForm(detail)">编辑</button>
          <button v-if="isAdmin" class="btn danger" @click="del(detail)">删除</button>
          <button class="btn" @click="detail = null">关闭</button>
        </div>
      </div>
    </div>

    <!-- 新建/编辑弹窗 -->
    <div class="mask" v-if="showForm" @click.self="showForm = false">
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
          <textarea v-model="form.content" rows="10" placeholder="现象 → 根因 → 解决步骤 → 预防建议"></textarea>
        </label>
        <div class="dlg-act">
          <button class="btn" @click="showForm = false">取消</button>
          <button class="btn primary" @click="save">保存</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onActivated, onMounted } from 'vue'
import { api } from '../api'
import { auth, can } from '../auth'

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
const canWrite=computed(()=>can('kb_write'))
const pageNo=ref(1),total=ref(0),pendingCount=ref(0),popular=ref(false),problem=ref(''),loading=ref(false)
let serial=0,viewSerial=0
async function load(page=1){
 const key=++serial
 loading.value=true;problem.value='';items.value=[]
 try{
  const q=new URLSearchParams({page:String(page),limit:'20',category:filterCat.value,q:lastQuery.value,popular:String(popular.value)})
  if(filterPending.value)q.set('reviewed','false')
  const data=await api.get('/api/kb/items?'+q)
  if(serial!==key)return
  if(!Array.isArray(data.items))throw Error('知识库响应异常')
  items.value=data.items;total.value=data.total;pendingCount.value=data.pending;pageNo.value=data.page
 }catch(e:any){if(key===serial)problem.value=e.message||'加载失败'}
 finally{if(key===serial)loading.value=false}
}
function doSearch(){lastQuery.value=query.value.trim();load()}
function clearSearch(){lastQuery.value=query.value='';load()}
async function view(id:number){
 const key=++viewSerial
 try{const r=await api.get('/api/kb/items/'+id);if(key===viewSerial)detail.value=r}
 catch(e:any){alert(e.message)}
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
    showForm.value = false
    load()
  } catch (e: any) { alert(e.message || '保存失败') }
}

async function review(k: any) {
  if(!confirm('确认审核通过？AI 将可以引用该卡片。'))return
  try{await api.put('/api/kb/items/'+k.id+'/review')}catch(e:any){alert(e.message);return}
  detail.value = null
  load()
}

async function del(k: any) {
  if (!confirm(`删除经验卡「${k.title}」？`)) return
  await api.del(`/api/kb/items/${k.id}`)
  detail.value = null
  load()
}

async function seed() {
  const r = await api.post('/api/kb/seed')
  alert(`内置经验导入完成：新增 ${r.added} 张，共 ${r.total} 张`)
  load()
}

onMounted(()=>load())
onActivated(()=>{if(!loading.value)load(pageNo.value)})
</script>

<style scoped>
.page-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; }
.head-act { display: flex; gap: 8px; }
.hint { font-size: 12px; margin-bottom: 14px; line-height: 1.7; }
.search-bar { display: flex; gap: 8px; align-items: center; margin-bottom: 14px; }
.search-bar input { flex: 1; background: var(--panel); border: 1px solid var(--control); color: var(--text); border-radius: 8px; padding: 9px 14px; font-size: 13px; }
.pending-banner { background: rgba(251,191,36,.1); border: 1px solid rgba(251,191,36,.35); color: var(--yellow); border-radius: 8px; padding: 8px 14px; font-size: 13px; margin-bottom: 12px; cursor: pointer; display: flex; justify-content: space-between; }
.cat-filter { display: flex; gap: 4px; margin-bottom: 12px; }
.cat-filter a { padding: 3px 12px; font-size: 12px; color: var(--text-dim); cursor: pointer; border-radius: 6px; border: 1px solid transparent; }
.cat-filter a.on { color: var(--neon); border-color: var(--control); background: var(--panel); }
.sec { font-size: 14px; margin: 14px 0 10px; }
.cnt { font-weight: 400; font-size: 12px; }
.card { background: var(--panel); border: 1px solid var(--border); border-radius: 10px; padding: 12px 16px; margin-bottom: 8px; cursor: pointer; transition: border-color .15s; }
.card:hover { border-color: #3b5a94; }
.c-head { display: flex; align-items: center; gap: 8px; font-size: 13.5px; color: var(--text); }
.cat { padding: 1px 8px; border-radius: 4px; font-size: 11px; flex-shrink: 0; }
.cat.incident { background: rgba(248,113,113,.15); color: var(--red); }
.cat.howto { background: rgba(96,165,250,.15); color: var(--neon); }
.cat.env { background: rgba(19,157,109,.15); color: var(--green); }
.cat.general { background: var(--border); color: var(--text-dim); }
.score { font-size: 11px; margin-left: auto; }
.ai-tag { background: rgba(96,165,250,.18); color: var(--neon); font-size: 10px; padding: 1px 6px; border-radius: 4px; }
.warn-tag { background: rgba(251,191,36,.18); color: var(--yellow); }
.c-snip { font-size: 12px; margin-top: 6px; line-height: 1.6; }
.c-meta { font-size: 11px; margin-top: 6px; }
.empty { text-align: center; padding: 24px; font-size: 13px; }
.mask { position: fixed; inset: 0; background: rgba(5,8,15,.7); display: flex; align-items: center; justify-content: center; z-index: 50; }
.dlg { background: var(--panel); border: 1px solid var(--control); border-radius: 12px; padding: 22px; width: 640px; max-width: 92vw; max-height: 88vh; overflow: auto; }
.dlg h3 { margin-bottom: 8px; font-size: 15px; display: flex; align-items: center; gap: 8px; }
.dlg .meta { font-size: 11px; margin-bottom: 12px; }
.dlg label { display: block; font-size: 12px; color: var(--text-dim); margin-bottom: 10px; }
.dlg input:not([type]), .dlg textarea, .dlg select {
  width: 100%; margin-top: 4px; background: var(--panel); border: 1px solid var(--control); color: var(--text);
  border-radius: 6px; padding: 7px 10px; font-size: 13px; box-sizing: border-box; }
.dlg textarea { resize: vertical; font-family: 'JetBrains Mono', monospace; font-size: 12px; }
.dlg .row { display: flex; gap: 10px; }
.dlg .row label { flex: 1; }
.content { background: var(--panel); border: 1px solid var(--border); border-radius: 8px; padding: 14px; font-size: 12.5px; line-height: 1.8; color: var(--text); white-space: pre-wrap; word-break: break-word; font-family: 'JetBrains Mono', monospace; max-height: 50vh; overflow: auto; }
.dlg-act { display: flex; justify-content: flex-end; gap: 8px; margin-top: 14px; }
.btn { background: var(--bg-soft); border: 1px solid var(--control); color: var(--text); padding: 6px 14px; border-radius: 7px; cursor: pointer; font-size: 13px; }
.btn.primary { background: linear-gradient(135deg, #2563eb, #1d4ed8); border-color: #3b82f6; }
.btn.danger { background: rgba(248,113,113,.12); border-color: rgba(248,113,113,.4); color: var(--red); }
.lnk { color: var(--neon); cursor: pointer; font-size: 12px; }
.kb-state,.page-head,.head-act,.cat-filter,.c-head,.dlg-act,.search-bar{display:flex;gap:8px;align-items:center;flex-wrap:wrap}.kb-state{margin:12px 0;font-size:13px}.kb-state b{margin-right:auto}.kb-state .active{color:var(--neon);background:var(--neon-dim)}.card,.dlg{overflow-wrap:anywhere}.search-bar input,.dlg input{min-width:0}.dlg{max-width:94vw}.row{flex-wrap:wrap}.head-act button{white-space:nowrap}
@media(max-width:650px){.cat-filter a{padding:5px}.card{padding:12px}.dlg{padding:14px}}
</style>
