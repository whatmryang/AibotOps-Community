<template>
  <div class="chat-page">
    <!-- 历史会话侧栏 -->
    <div v-if="showHistory" class="hist-panel">
      <div class="hist-head">
        <b>对话历史</b>
        <button class="hist-close" @click="showHistory = false" aria-label="收起对话历史" title="收起">✕</button>
      </div>
      <input type="search" aria-label="搜索会话" placeholder="筛选最近 50 个会话" v-model="historyQuery"><div class="hist-list"><div v-if="historyErr">{{historyErr}}</div>
        <div v-if="!historyErr&&!sessions.length" class="hist-empty dim">暂无历史会话</div>
        <div v-for="s in sessions.filter(x=>x.title?.toLowerCase().includes(historyQuery.trim().toLowerCase()))" :key="s.id"
             :class="['hist-item', { active: s.id === sessionId }]"
             @click="loadSession(s.id)">
          <div class="hi-title">{{ s.title || ('会话 #' + s.id) }}</div>
          <div class="hi-time dim">{{ fmtTime(s.updated_at) }}</div>
          <span class="hi-del" role="button" tabindex="0" @keydown.enter.stop="delSession(s.id)" title="删除会话" @click.stop="delSession(s.id)">删除</span>
        </div>
      </div>
    </div>
    <!-- 主对话区 -->
    <div class="chat-main">
    <div class="chat-top">
      <div class="ws-seg" role="group" aria-label="AI 运行模式">
        <button type="button" :aria-pressed="mode === 'diagnose'" :class="{ on: mode === 'diagnose' }" :disabled="loading" @click="mode = 'diagnose'">只读诊断</button>
        <button type="button" :aria-pressed="mode === 'agent'" :class="{ on: mode === 'agent' }" :disabled="loading" @click="mode = 'agent'">运维协作</button>
      </div>
      <span class="chat-mode-hint dim small">{{ mode === 'diagnose' ? '只查已有记录，不连接主机或下发任务' : '按账号权限调用工具，部分只读任务会立即执行' }}</span>
      <div class="chat-top-acts">
        <button type="button" class="mini" @click="toggleHistory" title="对话历史">对话历史</button>
        <button type="button" class="mini primary" @click="newSession" :disabled="loading" title="新会话">＋ 新对话</button>
      </div>
    </div>
    <!-- Token 配额提示（仅限额租户显示） -->
    <div v-if="quota && !quota.unlimited" class="quota-tip"
         :class="quota.percent >= 90 ? 'red' : quota.percent >= 70 ? 'yellow' : ''">
      <span>本月 AI Token：{{ fmtTok(quota.used) }} / {{ fmtTok(quota.quota) }}（{{ quota.percent }}%）</span>
      <span v-if="quota.percent >= 90" class="qw">即将用尽，超限后对话停用至下月</span>
    </div>
    <!-- 官方 Token 充值入口（运营方启用后显示） -->
    <div v-if="shop.enabled && shop.shop_url" class="shop-tip">
      <span>{{ shop.shop_name || 'Token 商店' }}：{{ shop.help_text || '购买 Token / API Key' }}</span>
      <a :href="shop.shop_url" target="_blank" rel="noopener noreferrer" class="shop-go">去购买 ↗</a>
    </div>
    <!-- 消息流 -->
    <div class="stream" ref="streamEl">
      <div v-if="!msgs.length" class="welcome">
        <div class="w-logo">◈</div>
        <h1>Aibot<em>Ops</em> AI 运维助手</h1>
        <p class="dim">先选一个排查方向，补充主机和时间范围后发送。</p>
        <div class="quick">
          <div class="q-card" v-for="q in quicks" :key="q" @click="input=q">
            <span class="q-ico">✦</span>{{ q }}
          </div>
        </div>
      </div>

      <div v-for="(m, i) in msgs" :key="i" :class="['msg', m.role]">
        <div class="avatar">{{ m.role === 'user' ? '你' : 'AI' }}</div>
        <div class="bubble">
          <!-- 工具轨迹时间线 -->
          <div v-if="m.trace && m.trace.length" class="trace">
            <div v-for="(t, j) in m.trace" :key="j" class="trace-item">
              <span class="t-ico">⚙</span>
              <span class="t-name mono">{{ labels[t.tool]||t.tool }}</span>
              <span v-if="t.result?.error||t.result?.ok===false" class="tag red">未成功</span>
              <details v-for="ref in references(t)" :key="ref.id" class="cite"><summary>#{{ref.id}} {{ref.title}}</summary>{{ref.snippet||ref.content}}</details>
              <span v-if="t.result && t.result.job_id" class="tag cyan">job#{{ t.result.job_id }}</span>
              <span v-if="t.result && t.result.rejected" class="tag red">已拦截</span>
              <span v-if="t.result && t.result.status === 'pending'" class="tag yellow">待审批</span>
            </div>
          </div>
          <div class="content" v-html="render(m.content)"></div>
          <!-- 审批卡 -->
          <div v-for="jid in (m.job_ids || [])" :key="jid">
            <ApprovalCard :job-id="jid" @decided="onDecided" />
          </div>
        </div>
      </div>

      <div v-if="loading" class="msg assistant">
        <div class="avatar">AI</div>
        <div class="bubble typing">
          <span></span><span></span><span></span>
          <em v-if="loadingHint" class="dim">{{ loadingHint }}</em>
        </div>
      </div>
    </div>

    <!-- 输入区 -->
    <div class="input-bar">
      <textarea
        v-model="input" rows="2" placeholder="输入现象、主机编号和时间范围，Shift + Enter 换行"
        @keydown.enter.exact.prevent="send()" :disabled="demo || loading"></textarea>
      <button class="primary send" @click="send()" :disabled="demo || loading || !input.trim()">发送 ➤</button>
    </div>
    <div v-if="err" class="err-bar">{{ err }}</div>
    </div><!-- /chat-main -->
  </div>
</template>

<script setup lang="ts">
const demo=import.meta.env.MODE==='demo'
import { ref, nextTick, onMounted } from 'vue'
import { api, ChatResp } from '../api'
import ApprovalCard from '../components/ApprovalCard.vue'

// Token 配额（限额租户才显示提示条）
const quota = ref<any>(null)
function fmtTok(n: number) {
  n = Number(n || 0)
  if (n >= 1e8) return (n / 1e8).toFixed(2) + '亿'
  if (n >= 1e4) return (n / 1e4).toFixed(1) + '万'
  return String(n)
}
async function loadQuota() {
  try {
    const q = await api.get('/api/orgs/my/quota')
    quota.value = q.quota > 0 ? q : null
  } catch { quota.value = null }
}
// Token 充值入口（运营方在系统设置里配置）
const shop = ref<any>({ enabled: false })
async function loadShop() {
  if(demo)return
  try { shop.value = await api.get('/api/token-shop') } catch { shop.value = { enabled: false } }
}
const mode=ref('diagnose')
const historyQuery=ref('')
const historyErr=ref('')
let epoch=0
onMounted(() => { loadQuota();loadShop();loadSessions() })
// ---- 对话历史 ----
const showHistory = ref(false)
const sessions = ref<any[]>([])

async function loadSessions() {
  try { sessions.value = await api.get('/api/ai/sessions') || [];historyErr.value='' } catch { historyErr.value='加载失败，请重新打开历史' }
}
function toggleHistory() {
  showHistory.value = !showHistory.value
  if (showHistory.value) loadSessions()
}
function fmtTime(iso: string) {
  if (!iso) return ''
  try {
    const d = new Date(iso.endsWith('Z') ? iso : iso + 'Z')  // 后端存UTC
    const now = new Date()
    const sameDay = d.toDateString() === now.toDateString()
    const p = (n: number) => String(n).padStart(2, '0')
    return sameDay
      ? `${p(d.getHours())}:${p(d.getMinutes())}`
      : `${d.getMonth() + 1}/${d.getDate()} ${p(d.getHours())}:${p(d.getMinutes())}`
  } catch { return '' }
}
async function loadSession(sid: number) {
  if (loading.value) return
  try {
    const key=++epoch
    const rows: any[] = await api.get(`/api/ai/sessions/${sid}/messages`)
    const out: Msg[] = []
    if(key!==epoch)return
    let calls:any[]=[]
    let ids:number[]=[]
    const names:Record<string,string>=Object.create(null)
    function flush(text=''){
      if(text||ids.length||calls.length)out.push({role:'assistant',content:text,trace:calls,job_ids:[...new Set(ids)]})
      calls=[];ids=[]
    }
    for(const r of rows){
      if(r.role==='user'){flush();out.push({role:'user',content:r.content});continue}
      if(r.job_id)ids.push(r.job_id)
      if(r.role==='tool'){
        let result:any={}
        try{result=JSON.parse(r.content)}catch{}
        const tool=names[r.tool_name]||'工具记录'
        if(tool==='cmd_submit'&&result?.job_id)ids.push(result.job_id)
        calls.push({tool,args:{},result})
      }else if(r.tool_calls?.length){
        for(const t of r.tool_calls)names[t.id]=t.function?.name
      }else flush(r.content||'')
    }
    flush()
    err.value='';showHistory.value=false
    msgs.value = out
    sessionId.value = sid
    scrollBottom()
  } catch (e: any) {
    err.value = '加载会话失败: ' + (e.message || e)
  }
}
async function delSession(sid: number) {
  if(loading.value||!confirm('删除这段会话？关联任务记录仍保留。'))return
  ++epoch
  try {
    await api.del(`/api/ai/sessions/${sid}`)
    sessions.value = sessions.value.filter(s => s.id !== sid)
    if (sessionId.value === sid) newSession()
  } catch (e: any) {
    err.value = '删除失败: ' + (e.message || e)
  }
}

interface Msg {
  role: 'user' | 'assistant'
  content: string
  trace?: { tool: string; args: any; result: any }[]
  job_ids?: number[]
}

const msgs = ref<Msg[]>([])
const input = ref('')
const loading = ref(false)
const loadingHint = ref('')
const sessionId = ref<number | null>(null)
const err = ref('')
const streamEl = ref<HTMLElement>()

const quicks = [
  '列出离线资产及最近一次检测时间',
  '对比磁盘使用率，标出缺少采样的主机',
  '汇总活跃告警，按影响范围给出排查顺序',
  '查找相关已审核经验卡，列出适用条件',
]
const labels:Record<string,string>={monitor_query:'监控采样',monitor_overview:'监控概览',alert_list:'告警记录',host_list:'主机清单',kb_search:'知识检索',kb_read:'经验引用',cmd_submit:'提交任务',job_status:'任务进度',anomaly_result:'排查报告'}
function references(t:any):any[]{
 if(t.tool==='kb_read'&&t.result?.reviewed)return [t.result]
 return t.tool==='kb_search'&&Array.isArray(t.result?.hits)?t.result.hits.filter((h:any)=>h.reviewed):[]
}
function scrollBottom() {
  nextTick(() => {
    if (streamEl.value) streamEl.value.scrollTop = streamEl.value.scrollHeight
  })
}

function render(md: string): string {
  // 轻量 markdown：转义 + 粗体/代码/换行
  let s = (md || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
  s = s.replace(/```([\s\S]*?)```/g, (_, c) => `<pre class="code">${c}</pre>`)
  s = s.replace(/`([^`]+)`/g, '<code>$1</code>')
  s = s.replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>')
  s = s.replace(/\n/g, '<br/>')
  return s
}

async function send(preset?: string) {
  if(demo)return
  const text = (preset || input.value).trim()
  if (!text || loading.value) return
  err.value = ''
  ++epoch
  input.value = ''
  msgs.value.push({ role: 'user', content: text })
  loading.value = true
  loadingHint.value = '思考中…'
  scrollBottom()
  try {
    const r: ChatResp = await api.post('/api/ai/chat', {
      session_id: sessionId.value, message: text,mode:mode.value,
    })
    sessionId.value = r.session_id
    msgs.value.push({
      role: 'assistant', content: r.reply,
      trace: r.trace, job_ids: r.job_ids,
    })
    loadQuota()   // 刷新配额进度
    if (showHistory.value) loadSessions()
  } catch (e: any) {
    input.value=text
    err.value = e.message || '请求失败'
    msgs.value.push({ role: 'assistant', content: '⚠️ 出错了：' + err.value })
    loadQuota()
  } finally {
    loading.value = false
    loadingHint.value = ''
    scrollBottom()
  }
}

function onDecided() { /* 审批卡内部已刷新 */ }

function newSession() {
  ++epoch;err.value='';input.value='';showHistory.value=false;mode.value='diagnose'
  sessionId.value = null
  msgs.value = []
}
</script>

<style scoped>
.chat-page { display: flex; flex-direction: row; height: 100%; }
.chat-main { flex: 1; min-width: 0; display: flex; flex-direction: column; height: 100%; }
.hist-panel { width: 240px; flex-shrink: 0; display: flex; flex-direction: column;
  border-right: 1px solid rgba(148,163,184,.15); background: var(--bg-soft); }
.hist-head { display: flex; justify-content: space-between; align-items: center;
  padding: 12px 14px; border-bottom: 1px solid rgba(148,163,184,.12); font-size: 13px; }
.hist-close { cursor: pointer; opacity: .6; font-size: 12px; }
.hist-close:hover { opacity: 1; }
.hist-list { flex: 1; overflow-y: auto; padding: 8px; }
.hist-empty { text-align: center; padding: 24px 0; font-size: 12px; }
.hist-item { position: relative; padding: 9px 30px 9px 10px; border-radius: 8px;
  cursor: pointer; margin-bottom: 4px; transition: background .15s; }
.hist-item:hover { background: rgba(148,163,184,.1); }
.hist-item.active { background: rgba(37,99,235,.18); }
.hi-title { font-size: 12.5px; line-height: 1.4; white-space: nowrap;
  overflow: hidden; text-overflow: ellipsis; }
.hi-time { font-size: 11px; margin-top: 2px; }
.hi-del { position: absolute; right: 8px; top: 50%; transform: translateY(-50%);
  font-size: 12px; opacity: 0; transition: opacity .15s; }
.hist-item:hover .hi-del { opacity: .55; }
.hi-del:hover { opacity: 1 !important; }
.quota-tip { flex-shrink: 0; display: flex; justify-content: space-between; align-items: center;
  padding: 6px 14px; font-size: 12px; color: var(--text-dim); background: rgba(37,99,235,.08);
  border-bottom: 1px solid rgba(37,99,235,.25); }
.quota-tip.yellow { background: rgba(250,204,21,.08); border-color: rgba(250,204,21,.3); color: var(--yellow); }
.quota-tip.red { background: rgba(248,113,113,.1); border-color: rgba(248,113,113,.35); color: var(--red); }
.quota-tip .qw { font-size: 11px; opacity: .85; }
.shop-tip { flex-shrink: 0; display: flex; justify-content: space-between; align-items: center;
  padding: 6px 14px; font-size: 12px; color: var(--green); background: rgba(74,222,128,.06);
  border-bottom: 1px solid rgba(74,222,128,.2); }
.shop-go { color: var(--neon); font-weight: 600; text-decoration: none; white-space: nowrap; }
.shop-go:hover { text-decoration: underline; }
.official-tip { flex-shrink: 0; padding: 8px 14px; font-size: 12.5px; line-height: 1.7;
  color: var(--yellow); background: rgba(251,191,36,.07); border-bottom: 1px solid rgba(251,191,36,.22); }
.official-tip a { color: var(--neon); }
.stream { flex: 1; overflow-y: auto; padding: 28px 32px; }

.welcome { text-align: center; margin-top: 8vh; }
.w-logo { font-size: 44px; color: var(--neon); text-shadow: 0 0 30px var(--neon); }
.welcome h1 { font-size: 26px; margin: 14px 0 8px; }
.welcome h1 em { font-style: normal; color: var(--neon); }
.quick { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; max-width: 560px; margin: 30px auto 0; }
.q-card {
  padding: 14px 16px; background: var(--panel); border: 1px solid var(--border);
  border-radius: 12px; cursor: pointer; text-align: left; color: var(--text-dim);
  transition: all .15s; font-size: 13px;
}
.q-card:hover { border-color: var(--neon); color: var(--text); box-shadow:none; }
.q-ico { color: var(--purple); margin-right: 8px; }

.msg { display: flex; gap: 12px; margin-bottom: 20px; }
.msg.user { flex-direction: row-reverse; }
.avatar {
  width: 34px; height: 34px; border-radius: 10px; flex-shrink: 0;
  display: flex; align-items: center; justify-content: center; font-size: 12px;
  background: var(--purple-dim); color: var(--purple); border: 1px solid rgba(83,101,181,.3);
}
.msg.user .avatar { background: var(--neon-dim); color: var(--neon); border-color: rgba(36,91,205,.3); }
.bubble {
  max-width: 72%; background: var(--panel); border: 1px solid var(--border);
  border-radius: 14px; padding: 14px 18px; line-height: 1.65;
}
.msg.user .bubble { background: var(--panel-2); border-color: rgba(36,91,205,.2); }
.bubble :deep(.content b) { color: var(--neon); }
.bubble :deep(code) {
  background: var(--bg); padding: 1px 6px; border-radius: 4px;
  font-family: Consolas, monospace; font-size: 12.5px; color: var(--purple);
}
.bubble :deep(pre.code) {
  background: var(--bg); border: 1px solid var(--border); border-radius: 8px;
  padding: 12px; margin: 8px 0; overflow-x: auto; font-size: 12.5px; line-height: 1.5;
}

.trace { margin-bottom: 10px; border-left: 2px solid var(--border); padding-left: 10px; }
.trace-item { display: flex; align-items: center; gap: 8px; padding: 3px 0; font-size: 12px; color: var(--text-dim); }
.t-ico { color: var(--purple); }
.t-name { color: var(--purple); }

.typing { display: flex; align-items: center; gap: 5px; }
.typing span {
  width: 7px; height: 7px; border-radius: 50%; background: var(--neon);
  animation: blink 1.2s infinite;
}
.typing span:nth-child(2) { animation-delay: .2s; }
.typing span:nth-child(3) { animation-delay: .4s; }
.typing em { margin-left: 8px; font-size: 12px; font-style: normal; }
@keyframes blink { 0%, 80%, 100% { opacity: .25; } 40% { opacity: 1; } }

.input-bar { display: flex; gap: 10px; padding: 16px 32px 20px; border-top: 1px solid var(--border); background: var(--bg-soft); }
.input-bar textarea { flex: 1; resize: none; line-height: 1.5; }
.send { align-self: flex-end; }
.newchat { align-self: flex-end; width: 40px; font-size: 18px; }
.err-bar { padding: 8px 32px; background: rgba(248,113,113,.1); color: var(--red); font-size: 12.5px; }
.chat-top{display:flex;align-items:center;flex-wrap:wrap;gap:8px 12px;padding:10px 20px;border-bottom:1px solid var(--border);background:var(--panel)}
.chat-top .ws-seg{margin:0}
.chat-mode-hint{font-size:12px}
.chat-top-acts{margin-left:auto;display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.chat-top-acts .mini{padding:5px 12px;font-size:12.5px}
.hist-panel input{margin:8px;min-width:0}.trace-item{flex-wrap:wrap}.cite{width:100%;white-space:pre-wrap;max-height:200px;overflow:auto}.cite summary{cursor:pointer;color:var(--neon)}
.bubble,.chat-page,.stream{min-width:0;overflow-wrap:anywhere}.q-card{text-align:left}
@media(max-width:760px){.chat-page{position:relative}.hist-panel{position:absolute;inset:0;z-index:5;width:100%;background:var(--panel)}.stream,.chat-top,.input-bar{padding:10px}.chat-top-acts{margin-left:0}.input-bar{gap:6px;flex-wrap:wrap}.input-bar textarea{flex:1 0 100%}.welcome{margin-top:10px}.quick{grid-template-columns:1fr;margin:14px 0;gap:6px}.welcome h1{font-size:20px}.q-card{padding:10px}.avatar{display:none}.bubble{max-width:100%}}
.hist-panel .hist-close{border:0;background:transparent;padding:4px 8px}.hist-panel .hi-del{font-size:12px}.hist-panel .hi-del:focus-visible{opacity:1}.chat-main .newchat[title="对话历史"]{width:auto;white-space:nowrap;min-width:48px;font-size:13px}
</style>
