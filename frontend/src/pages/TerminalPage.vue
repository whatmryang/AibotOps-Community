<template>
  <div class="page term-page">
    <div class="ws-head term-head">
      <div class="ws-title">
        <h2>Web 终端</h2>
        <span class="ws-pill" :class="tabs.length ? 'ok' : ''">{{ tabs.length ? tabs.length + ' 个活跃会话' : '待连接' }}</span>
      </div>
      <div class="ws-acts term-acts">
        <select v-model="selectedHost" class="hostsel" aria-label="选择终端主机" :disabled="hostLoading || hostError">
          <option disabled :value="null">{{ hostLoading ? '正在更新主机…' : '请选择主机' }}</option>
          <option v-for="h in onlineHosts" :key="h.id" :value="h.id">{{ h.name }} ({{ h.ip }})</option>
        </select>
        <button class="primary" @click="termView = 'live'; openTab()" :disabled="demo || connecting || !selectedHost || hostError || hostLoading">＋ 打开终端</button>
        <button v-if="hostError" @click="loadHosts">重新加载主机</button>
        <div class="fs-ctrl" title="终端字体大小（也可 Ctrl+滚轮 / Ctrl±）">
          <button class="fs-btn" @click="setFontSize(fontSize - 1)">A−</button>
          <span class="fs-val">{{ fontSize }}px</span>
          <button class="fs-btn" @click="setFontSize(fontSize + 1)">A＋</button>
        </div>
        <button v-if="tabs.length" class="ai-btn" :class="{ on: showAi }" @click="showAi = !showAi">AI 伴随</button>
      </div>
    </div>

    <div v-if="featEnabled('term_record')" class="ws-tabs term-ws-tabs" role="tablist" aria-label="Web 终端视图">
      <button type="button" role="tab" :class="{ on: termView === 'live' }" :aria-selected="termView === 'live'" @click="termView = 'live'; nextTick(resizeHandler)">
        实时终端会话<span v-if="tabs.length" class="ws-cnt">{{ tabs.length }}</span>
      </button>
      <button type="button" role="tab" :class="{ on: termView === 'sessions' }" :aria-selected="termView === 'sessions'" @click="termView = 'sessions'; showSessions = true; loadSessions()">
        会话录制与审计<span v-if="sessions.length" class="ws-cnt">{{ sessions.length }}</span>
      </button>
    </div>

    <!-- 会话录制列表（v-show 切换保证活动 xterm WebSocket 连接不断开） -->
    <div v-show="featEnabled('term_record') && termView === 'sessions'" class="card sess-panel">
      <div class="card-head">
        <b>终端会话录制与审计</b>
        <span class="dim small">每次 Web 终端会话全程录制，支持倍速回放与导出</span>
        <button class="mini" style="margin-left:auto" @click="loadSessions" :disabled="loadingSessions">{{ loadingSessions ? '读取中…' : '刷新' }}</button>
      </div>
      <div v-if="sessionError" class="sess-error" role="alert">会话列表读取失败。{{ sessions.length ? '保留上次结果，请刷新后核对。' : '请点击刷新重试。' }}</div>
      <div class="ws-table-card" v-if="sessions.length">
        <table>
          <thead><tr><th>#</th><th>主机</th><th>操作人</th><th>开始时间</th><th>时长</th><th>事件</th><th>流量(入/出)</th><th>状态</th><th></th></tr></thead>
          <tbody>
            <tr v-for="s in sessions" :key="s.id">
              <td class="mono">{{ s.id }}</td>
              <td>{{ s.host_name }} <span class="dim small mono">{{ s.host_ip }}</span></td>
              <td>{{ s.actor }}</td>
              <td class="mono small">{{ fmtT(s.started_at) }}</td>
              <td class="mono small">{{ fmtDur(s.duration_s) }}</td>
              <td class="mono small">{{ s.events }}</td>
              <td class="mono small">{{ fmtB(s.bytes_in) }} / {{ fmtB(s.bytes_out) }}</td>
              <td><span :class="['tag', s.status === 'open' ? 'blue' : s.status === 'truncated' ? 'yellow' : 'gray']">
                {{ ({ open: '进行中', closed: '已结束', truncated: '已截断', error: '异常' } as Record<string, string>)[s.status] || s.status }}</span></td>
              <td>
                <button class="mini" @click="playback(s)" :disabled="s.status === 'open' && !s.events">▶ 回放</button>
                <button class="mini" @click="exportSess(s)">导出</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-else-if="!sessionError && !loadingSessions" class="dim empty">暂无终端会话记录。打开 Web 终端操作后，会话会自动出现在这里</div>
    </div>

    <!-- 回放弹窗 -->
    <div v-if="playSess" class="mask" @click.self="stopPlayback">
      <div class="play-modal">
        <div class="play-head">
          <b>▶ 回放 sess#{{ playSess.id }}</b>
          <span class="dim small">{{ playSess.host_name }} ({{ playSess.host_ip }}) · {{ playSess.actor }} · {{ fmtT(playSess.started_at) }}</span>
          <span class="right">
            <select v-model.number="playSpeed" class="speed-sel">
              <option :value="0.5">0.5×</option><option :value="1">1×</option>
              <option :value="2">2×</option><option :value="4">4×</option>
              <option :value="8">8×</option><option :value="16">16×</option>
            </select>
            <button class="mini" @click="togglePlay" :disabled="playTotal===0">{{ played===playTotal ? '重新播放' : playPaused ? '继续' : '暂停' }}</button>
            <button class="mini" @click="skipEnd">跳到结尾</button>
            <button class="mini" @click="stopPlayback">✕ 关闭</button>
          </span>
        </div>
        <div ref="playEl" class="play-term"></div>
        <div class="play-foot dim small">
          <span>进度 {{ played }} / {{ playTotal }} · </span>
          <span v-if="playTruncated">⚠ 录制超上限已截断，仅显示前 {{ playTotal }} 个事件</span>
          <span v-else>共 {{ playTotal }} 个事件 · 只读回放，不影响真实主机</span>
        </div>
      </div>
    </div>

    <div v-show="termView === 'live'" class="live-shell">
    <div v-if="tabs.length" class="tabbar">
      <div v-for="t in tabs" :key="t.id" :class="['tab', { active: activeTab === t.id }]" @click="focusTab(t.id)">
        <span class="dot" :class="{ on: t.connected }"></span>
        {{ t.title }}
        <span class="close" @click.stop="closeTab(t.id)">×</span>
      </div>
    </div>

    <div v-if="currentTab" class="conn-state" :class="currentTab.phase" role="status">
      <b>{{currentTab.title}}</b><span>{{currentTab.endpoint}}</span><span>{{currentTab.message}}</span>
      <template v-if="currentTab.phase==='closed'">
        <button class="mini" :disabled="hostLoading" @click="reopen(currentTab)">重新连接</button>
        <small>新建会话，保留原屏幕，不重发命令</small>
      </template>
    </div>
    <div class="main-row">
      <div class="term-wrap card" v-show="tabs.length">
        <div v-for="t in tabs" :key="t.id" :ref="el => setTermEl(t.id, el)" class="term-host" v-show="activeTab === t.id"></div>
        <!-- 选中文本后的悬浮问AI按钮 -->
        <div v-if="selText && !showAi" class="sel-float" :style="selPos" @mousedown.prevent="askSelection">
          问 AI：{{ selText.slice(0, 24) }}{{ selText.length > 24 ? '…' : '' }}
        </div>
      </div>

      <!-- AI 伴随抽屉 -->
      <aside v-if="showAi" class="ai-panel card">
        <div class="ai-head">
          <b>AI 伴随</b>
          <span class="dim small">可引用选区，发送前请核对内容</span>
          <span class="right">
            <button class="mini" @click="aiMsgs = []; quote = ''; selText = ''" title="清空对话">清空</button>
            <button class="mini" @click="showAi = false">×</button>
          </span>
        </div>
        <div class="ai-body" ref="aiBodyEl">
          <div v-if="!aiMsgs.length" class="dim empty small">
            在终端里选中一段报错/输出，点浮现的「问 AI」按钮；<br/>或直接在下方提问。<br/><br/>
            AI 只解答与分析，不会替你执行任何命令。
          </div>
          <div v-for="(m, i) in aiMsgs" :key="i" :class="['ai-msg', m.role]">
            <div v-if="m.ctx" class="ai-ctx mono">{{ m.ctx.slice(0, 200) }}{{ m.ctx.length > 200 ? '…' : '' }}</div>
            <div class="ai-text" v-html="renderMd(m.text)"></div>
          </div>
          <div v-if="aiBusy" class="ai-msg a"><div class="ai-text dim blink">思考中…</div></div>
        </div>
        <div v-if="quote || selText" class="ai-quote">
          <template v-if="quote">
            <div>待发送的引用 · {{ quote.length }} 字 <button class="mini" @click="quote=''">移除</button></div>
            <textarea v-model="quote" maxlength="3000" class="mono" rows="3" aria-label="编辑引用内容"></textarea>
            <small>仅引用前 3000 字。发送前请移除密码、密钥等敏感信息。</small>
          </template>
          <button v-else class="mini" @mousedown.prevent @click="askSelection">引用选中内容</button>
        </div>
        <div class="ai-input">
          <textarea ref="questionEl" v-model="aiQuestion" rows="2" placeholder="问点什么…（Ctrl+Enter 发送）"
            @keydown.ctrl.enter.prevent="sendAsk()"></textarea>
          <button class="primary mini" @click="sendAsk()" :disabled="aiBusy || !aiQuestion.trim()">发送</button>
        </div>
      </aside>
    </div>

    <div v-if="!tabs.length" class="empty-hint card">
      <p class="dim">选择上方主机后点"打开终端"，即可在浏览器里直接操作服务器。</p>
      <p class="dim">会话全程计入审计日志（term.open / term.close）。选中终端文本可唤起 AI 伴随解答报错。</p>
    </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { featEnabled } from '../features'
const demo=import.meta.env.MODE==='demo'
import { ref, computed, markRaw, onActivated, onDeactivated, onBeforeUnmount, nextTick, watch } from 'vue'
import { Terminal } from '@xterm/xterm'
import { FitAddon } from '@xterm/addon-fit'
import '@xterm/xterm/css/xterm.css'
import { api, API_BASE, Host } from '../api'

interface Tab {
  id: number
  hostId: number
  title: string
  term: Terminal
  fit: FitAddon
  ws: WebSocket
  connected:boolean
  endpoint:string
  phase:'connecting'|'ready'|'closed'
  message:string
  deadline?:number
}

const hosts = ref<Host[]>([])
const onlineHosts = ref<Host[]>([])
const selectedHost = ref<number | null>(null)
const tabs = ref<Tab[]>([])
const activeTab = ref<number | null>(null)
const currentTab=computed(()=>tabs.value.find(t=>t.id===activeTab.value))
const connecting=computed(()=>tabs.value.some(t=>t.hostId===selectedHost.value && t.phase==='connecting'))
const termEls: Record<number, HTMLElement> = {}
let tabSeq = 1

// ---- 字体大小（持久化, 对所有已开终端即时生效）----
const FS_KEY = 'aibotops_term_font_size'
const FS_MIN = 10, FS_MAX = 24, FS_DEF = 13
const fontSize = ref(clampFs(parseInt(localStorage.getItem(FS_KEY) || '') || FS_DEF))
function clampFs(n: number) { return Math.min(FS_MAX, Math.max(FS_MIN, n | 0)) }
function applyFontSize() {
  for (const t of tabs.value) {
    t.term.options.fontSize = fontSize.value
    try { t.fit.fit(); sendResize(t) } catch { /* 未 open 的终端忽略 */ }
  }
  if (playTerm) playTerm.options.fontSize = fontSize.value
}
function setFontSize(n: number) {
  const v = clampFs(n)
  if (v === fontSize.value) return
  fontSize.value = v
  localStorage.setItem(FS_KEY, String(v))
  applyFontSize()
}
// Ctrl +/-/0 快捷键（仅有终端标签时拦截, 不影响浏览器其它页面缩放）
function onFsKey(ev: KeyboardEvent) {
  if (!ev.ctrlKey || !tabs.value.length) return
  const k = ev.key
  if (k === '+' || k === '=') { ev.preventDefault(); setFontSize(fontSize.value + 1) }
  else if (k === '-' || k === '_') { ev.preventDefault(); setFontSize(fontSize.value - 1) }
  else if (k === '0') { ev.preventDefault(); setFontSize(FS_DEF) }
}

// ---- AI 伴随 ----
const showAi = ref(false)
const aiMsgs = ref<{ role: 'u' | 'a'; text: string; ctx?: string }[]>([])
const aiQuestion = ref('')
const aiBusy = ref(false)
const aiBodyEl = ref<HTMLElement | null>(null)
const selText = ref('')
const quote = ref('')
const questionEl = ref<HTMLTextAreaElement>()
watch(activeTab, () => { selText.value = ''; quote.value = '' }, { flush:'sync' })
watch(showAi, open => { if (!open) quote.value = '';nextTick(resizeHandler) }, { flush:'sync' })
const selPos = ref<Record<string, string>>({})

// ---- 会话录制与回放 ----
const termView = ref<'live' | 'sessions'>('live')
const showSessions = ref(false)
const sessions = ref<any[]>([])
const loadingSessions = ref(false)
const sessionError = ref(false)
const playSess = ref<any>(null)
const playEl = ref<HTMLElement | null>(null)
const playSpeed = ref(4)
const playPaused = ref(false)
const playTotal = ref(0)
const playTruncated = ref(false)
let playTerm: Terminal | null = null
const played = ref(0)
let playTimer: number | undefined
let playRequest = 0
let recording: {t:number; x:string}[] = []
let delayLeft = 0
let started = 0

const fmtT = (t: string) => t ? new Date(t + (t.endsWith('Z') ? '' : 'Z')).toLocaleString('zh-CN', { hour12: false }) : '-'
const fmtDur = (s: number) => s >= 3600 ? `${Math.floor(s / 3600)}h${Math.floor((s % 3600) / 60)}m`
  : s >= 60 ? `${Math.floor(s / 60)}m${s % 60}s` : `${s}s`
const fmtB = (n: number) => n > 1048576 ? (n / 1048576).toFixed(1) + 'MB'
  : n > 1024 ? (n / 1024).toFixed(1) + 'KB' : n + 'B'

async function toggleSessions() {
  showSessions.value = !showSessions.value
  if (showSessions.value) await loadSessions()
}
async function loadSessions() {
  if (loadingSessions.value) return
  loadingSessions.value = true
  try {
    const rows = await api.get('/api/term/sessions?limit=100')
    if (!Array.isArray(rows)) throw Error('会话记录格式异常')
    sessions.value = rows
    sessionError.value = false
  } catch {
    sessionError.value = true
  } finally {
    loadingSessions.value = false
  }
}
async function exportSess(s: any) {
  const tok = localStorage.getItem('aibotops_token') || ''
  const resp = await fetch(API_BASE + `/api/term/sessions/${s.id}/export`, { headers: { Authorization: 'Bearer ' + tok } })
  if (!resp.ok) { alert('导出失败: ' + resp.status); return }
  const blob = await resp.blob()
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = `term_sess_${s.id}_${s.host_ip}.txt`
  a.click()
  URL.revokeObjectURL(a.href)
}
async function playback(s: any) {
  const request = ++playRequest
  let data: any
  try {
    data = await api.get(`/api/term/sessions/${s.id}/events`)
    if (!Array.isArray(data?.events)) throw Error('录制数据格式异常')
  } catch (e: any) {
    if (request === playRequest) alert('加载录制失败: ' + (e.message || e))
    return
  }
  if (request !== playRequest) return
  playSess.value = s
  recording = data.events
  played.value = 0
  playTotal.value = recording.length
  playTruncated.value = data.truncated
  playPaused.value = false
  delayLeft = 0
  await nextTick()
  if (!playEl.value || request !== playRequest) return
  playTerm = new Terminal({ disableStdin: true, convertEol: false, fontSize: fontSize.value,
    theme: { background: '#0b1220' }, scrollback: 5000 })
  playTerm.open(playEl.value)
  scheduleFrame()
}
// 每次只排下一批事件。暂停或调速时，保留未播出的录制时间。
function scheduleFrame() {
  if (!playTerm || playPaused.value || played.value >= recording.length) return
  started = performance.now()
  playTimer = window.setTimeout(() => {
    playTimer = undefined
    if (!playTerm || playPaused.value) return
    let batch = ''
    do {
      const e = recording[played.value++]
      batch += e.x
      const next = recording[played.value]
      delayLeft = next ? Math.max(0, next.t - e.t) : 0
    } while (played.value < recording.length && delayLeft === 0 && batch.length < 32768)
    playTerm.write(batch)
    scheduleFrame()
  }, Math.min(delayLeft / playSpeed.value, 2000))
}
function pauseFrame(speed = playSpeed.value) {
  if (playTimer !== undefined) {
    window.clearTimeout(playTimer)
    playTimer = undefined
    delayLeft = Math.max(0, delayLeft - (performance.now()-started)*speed)
  }
}
watch(playSpeed, (_, old) => { pauseFrame(old); scheduleFrame() })
function togglePlay() {
  if (!playTerm) return
  if (played.value === recording.length) {
    playTerm.reset()
    played.value = 0
    delayLeft = 0
    playPaused.value = false
    scheduleFrame()
  } else if (playPaused.value) {
    playPaused.value = false
    scheduleFrame()
  } else {
    pauseFrame()
    playPaused.value = true
  }
}
function skipEnd() {
  if (!playTerm) return
  pauseFrame()
  for (const e of recording.slice(played.value)) playTerm.write(e.x)
  played.value = recording.length
  delayLeft = 0
  playPaused.value = false
}
function stopPlayback() {
  ++playRequest
  pauseFrame()
  if (playTerm) { playTerm.dispose(); playTerm = null }
  playSess.value = null
  recording = []
  played.value = 0
}

function setTermEl(id: number, el: any) { if (el) termEls[id] = el as HTMLElement; else delete termEls[id] }

let hostSeq = 0
let firstList = true
const hostLoading = ref(false)
const hostError = ref(false)
async function loadHosts() {
  const seq = ++hostSeq
  hostLoading.value = true
  try {
    const data = await api.get('/api/hosts')
    if (seq !== hostSeq) return
    if (!Array.isArray(data)) throw Error('主机列表不可用')
    hosts.value = data
    onlineHosts.value = data.filter(h=>h.status!=='offline'&&(!h.asset_type||h.asset_type==='linux'||(h.asset_type==='network'&&h.net_mode==='ssh')))
    if (firstList) selectedHost.value = onlineHosts.value[0]?.id ?? null
    else if (!onlineHosts.value.some(h => h.id === selectedHost.value)) selectedHost.value = null
    firstList = false
    hostError.value = false
  } catch {
    if (seq === hostSeq) hostError.value = true
  } finally {
    if (seq === hostSeq) hostLoading.value = false
  }
}

function openTab() {
  if(demo)return
  if (!selectedHost.value || hostLoading.value || hostError.value) return
  const host = onlineHosts.value.find(h => h.id === selectedHost.value)
  if (!host) return
  if(connecting.value)return
  const id = tabSeq++

  const term = new Terminal({
    cursorBlink: true, disableStdin:true,
    fontSize: fontSize.value,
    fontFamily: 'Consolas, "JetBrains Mono", monospace',
    theme: {
      background: '#0a0e17', foreground: '#dbe4f3', cursor: '#22d3ee',
      selectionBackground: 'rgba(34,211,238,.25)',
      black: '#1f2c47', red: '#f87171', green: '#34d399', yellow: '#fbbf24',
      blue: '#60a5fa', magenta: '#a78bfa', cyan: '#22d3ee', white: '#dbe4f3',
    },
  })
  const fit = new FitAddon()
  term.loadAddon(fit)

  const wsBase = API_BASE || location.origin
  const proto = wsBase.startsWith('https') ? 'wss' : 'ws'
  const tok = localStorage.getItem('aibotops_token') || ''
  const qs = '?tok' + 'en=' + encodeURIComponent(tok)
  const ws = new WebSocket(proto + '://' + wsBase.replace(/^https?:\/\//, '') + '/api/term/' + host.id + '/ws' + qs + '&ready=1')

const tab:Tab={id,hostId:host.id,title:host.name,endpoint:host.ip+':'+host.port,term:markRaw(term),fit:markRaw(fit),ws:markRaw(ws),connected:false,phase:'connecting',message:'正在连接 SSH…'}
  tabs.value.push(tab)
  activeTab.value=id
  const get=()=>tabs.value.find(t=>t.id===id)
  const stop=(message:string)=>{
    const current=get()
    if(!current||current.phase==='closed')return
    window.clearTimeout(current.deadline)
    current.phase='closed';current.connected=false;current.message=message
    term.options.disableStdin=true
    term.write('\r\n\x1b[33m['+message+']\x1b[0m\r\n')
  }
  nextTick(()=>{
    const el=termEls[id]
    if(el&&get()){term.open(el);fit.fit()}
  })
  tab.deadline=window.setTimeout(()=>{
    if(get()?.phase==='connecting'){stop('SSH 连接超时');ws.close()}
  },30000)
  ws.binaryType='arraybuffer'
  ws.onmessage=e=>{
    const current=get()
    if(!current||current.phase==='closed')return
    if(e.data instanceof ArrayBuffer){
      if(new TextDecoder().decode(e.data)!=='ready'||current.connected)return
      window.clearTimeout(current.deadline)
      current.connected=true;current.phase='ready';current.message='SSH 已就绪'
      term.options.disableStdin=false
      if(activeTab.value===id)focusTab(id)
      return
    }
    if(typeof e.data==='string')term.write(e.data)
  }
  ws.onerror=()=>stop('终端连接异常，请核对网络和登录状态')
  ws.onclose=(e)=>stop(e?.code===4401?'登录已失效':e?.code===4403?'没有终端权限':e?.code===4404?'主机不可用':get()?.connected?(e?.code===1000?'远端会话已结束':'连接已断开'):'SSH 未连接，请核对主机状态')
  term.onData(d=>{if(get()?.connected&&ws.readyState===1)ws.send(d)})
  term.onResize(()=>{const t=get();if(t?.connected)sendResize(t)})

  // 选中文本 → 浮现「问 AI」按钮（位置跟随鼠标）
  term.onSelectionChange(() => {
    if (id !== activeTab.value) return
    const sel = term.getSelection().trim()
    selText.value = sel.slice(0, 3000)
  })
  nextTick(() => {
    const el = termEls[id]
    if (!el) return
    // Ctrl+滚轮 调整字体
    el.addEventListener('wheel', (ev: WheelEvent) => {
      if (ev.ctrlKey) { ev.preventDefault(); setFontSize(fontSize.value + (ev.deltaY < 0 ? 1 : -1)) }
    }, { passive: false })
    el.addEventListener('mouseup', (ev: MouseEvent) => {
      const sel = term.getSelection().trim()
      if (sel && !showAi.value) {
        const wrap = (el.closest('.term-wrap') as HTMLElement) || el
        const wr = wrap.getBoundingClientRect()
        selPos.value = {
          left: Math.max(0, Math.min(ev.clientX - wr.left + 8, wr.width - 260)) + 'px',
          top: Math.max(0, Math.min(ev.clientY - wr.top + 10, wr.height - 36)) + 'px',
        }
      }
    })
  })
}

function askSelection() {
  if (!selText.value) return
  showAi.value = true
  quote.value = selText.value
  nextTick(() => questionEl.value?.focus())
  selText.value = ''
}

async function sendAsk() {
  const question = aiQuestion.value.trim()
  if (!question || aiBusy.value) return
  const context = quote.value.slice(0, 3000)
  quote.value = ''
  aiMsgs.value.push({ role: 'u', text: question, ctx: context || undefined })
  aiQuestion.value = ''
  aiBusy.value = true
  scrollAi()
  try {
    const r = await api.post('/api/ai/ask', { question, context })
    aiMsgs.value.push({ role: 'a', text: r.answer || '(空回复)' })
  } catch (e: any) {
    aiMsgs.value.push({ role: 'a', text: '❌ ' + (e.message || '请求失败') })
  } finally {
    aiBusy.value = false
    scrollAi()
  }
}

function scrollAi() {
  nextTick(() => { if (aiBodyEl.value) aiBodyEl.value.scrollTop = aiBodyEl.value.scrollHeight })
}

function esc(s: string) { return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;') }
function renderMd(text: string): string {
  // 代码块 → pre；行内 code/粗体；换行
  let html = ''
  const parts = text.split('```')
  parts.forEach((seg, i) => {
    if (i % 2 === 1) {
      const body = seg.replace(/^[a-z]*\n/i, '')
      html += '<pre class="ai-code">' + esc(body) + '<span class="cp" data-code="' + encodeURIComponent(body) + '">复制</span></pre>'
    } else {
      html += seg.split('\n').map(line => {
        let l = esc(line)
        l = l.replace(/\*\*(.+?)\*\*/g, '<b>$1</b>').replace(/`([^`]+)`/g, '<code>$1</code>')
        if (/^\s*[-*]\s+/.test(line)) return '<li>' + l.replace(/^\s*[-*]\s+/, '') + '</li>'
        if (/^\s*\d+[.、]\s?/.test(line)) return '<li>' + l.replace(/^\s*\d+[.、]\s?/, '') + '</li>'
        return l ? '<p>' + l + '</p>' : ''
      }).join('')
    }
  })
  return html
}

// 代码块「复制」按钮（事件委托）
function onAiClick(ev: MouseEvent) {
  const cp = (ev.target as HTMLElement)?.closest?.('.cp') as HTMLElement | null
  if (cp) {
    const code = decodeURIComponent(cp.getAttribute('data-code') || '')
    navigator.clipboard?.writeText(code).then(() => { cp.textContent = '✔'; setTimeout(() => cp.textContent = '复制', 1200) })
  }
}

function sendResize(tab: Tab) {
  if (tab.connected && tab.ws.readyState === 1) {
    tab.ws.send(`\x01resize:${tab.term.cols},${tab.term.rows}`)
  }
}

function focusTab(id: number) {
  activeTab.value = id
  const t = tabs.value.find(x => x.id === id)
  if (t?.connected) nextTick(() => { t.fit.fit(); t.term.focus(); sendResize(t) })
}

function disposeTab(t: Tab) {
  window.clearTimeout(t.deadline)
  t.ws.onerror = t.ws.onopen = t.ws.onclose = t.ws.onmessage = null
  t.ws.close()
  t.term.dispose()
  delete termEls[t.id]
}

async function reopen(t:Tab){
 if(hostLoading.value||t.phase!=='closed')return
 await loadHosts()
 if(hostLoading.value||hostError.value||activeTab.value!==t.id)return
 const h=onlineHosts.value.find(h=>h.id===t.hostId)
 if(!h||h.ip+':'+h.port!==t.endpoint||h.name!==t.title){
   t.message='目标已变化或不可用，请重新选择主机';return
 }
 selectedHost.value=t.hostId
 openTab()
}
function closeTab(id: number) {
  const i = tabs.value.findIndex(t => t.id === id)
  if (i < 0) return
  if(tabs.value[i].connected&&!confirm('关闭 '+tabs.value[i].title+' 的活动终端？未完成的前台任务可能中断。'))return
  disposeTab(tabs.value[i])
  tabs.value.splice(i, 1)
  if (activeTab.value === id) {
    if(tabs.value.length)focusTab(tabs.value[Math.max(0,i-1)].id)
    else activeTab.value=null
  }
}

function resizeHandler() {
  const t = tabs.value.find(x => x.id === activeTab.value)
  if (t?.connected && termEls[t.id]?.isConnected) { t.fit.fit(); sendResize(t) }
}
onActivated(() => {
  void loadHosts()
  nextTick(resizeHandler)
  window.addEventListener('resize', resizeHandler)
  document.addEventListener('click', onAiClick)
  window.addEventListener('keydown', onFsKey)
})
function detachUi() {
  ++hostSeq
  if (!playTerm) { ++playRequest; playSess.value = null }
  if (playTerm && !playPaused.value && played.value < playTotal.value) togglePlay()
  window.removeEventListener('resize', resizeHandler)
  document.removeEventListener('click', onAiClick)
  window.removeEventListener('keydown', onFsKey)
}
onDeactivated(detachUi)
onBeforeUnmount(() => {
  detachUi()
  tabs.value.forEach(disposeTab)
  stopPlayback()
})
</script>

<style scoped>
.term-page { display: flex; flex-direction: column; padding: var(--page-pad); }
.term-head { margin-bottom: 10px; }
.term-ws-tabs { margin-bottom: 12px; }
.live-shell { display: flex; flex-direction: column; flex: 1; min-height: 0; }
.hostsel { min-width: 220px; min-height: 34px; }
.sess-panel { flex: 1; overflow: auto; max-height: none; }
@media(max-width:800px){.term-acts{width:100%}.hostsel{flex:1 1 100%;max-width:100%}.main-row{flex-direction:column;min-height:420px}.term-wrap{height:55vh;min-height:340px}.ai-panel{width:100%;max-width:100%}}
.sess-error { color: var(--red); padding: 12px; }
.ai-btn { border-color: rgba(83,101,181,.4); color: var(--purple); }
.ai-btn.on { background: rgba(83,101,181,.15); border-color: var(--purple); }
.tabbar { display: flex; gap: 6px; margin-bottom: 10px; flex-wrap: wrap; }
.tab {
  display: flex; align-items: center; gap: 7px;
  padding: 6px 12px; border-radius: 8px 8px 0 0; cursor: pointer;
  background: var(--panel); border: 1px solid var(--border); border-bottom: none;
  font-size: 12.5px; color: var(--text-dim);
}
.tab.active { color: var(--neon); background: var(--panel-2); border-color: rgba(36,91,205,.3); }
.dot { width: 7px; height: 7px; border-radius: 50%; background: var(--red); }
.dot.on { background: var(--green); box-shadow:none; }
.close { margin-left: 4px; color: var(--text-dim); font-size: 14px; }
.close:hover { color: var(--red); }
.main-row { display: flex; gap: 12px; flex: 1; min-height: 0; }
.term-wrap { flex: 1; padding: 8px; min-height: 420px; background: #0a0e17; position: relative; }
.term-host { height: 100%; }
.sel-float { position: absolute; z-index: 20; background: rgba(83,101,181,.95); color: #fff;
  font-size: 11.5px; padding: 4px 10px; border-radius: 14px; cursor: pointer; max-width: 260px;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap; box-shadow: 0 3px 12px rgba(0,0,0,.5); }
.sel-float:hover { background: var(--purple); }
/* AI 抽屉 */
.ai-panel { width: 380px; flex-shrink: 0; display: flex; flex-direction: column; padding: 0; overflow: hidden; }
.ai-head { display: flex; align-items: center; gap: 8px; padding: 10px 12px; border-bottom: 1px solid var(--border); flex-wrap: wrap; }
.ai-head b { font-size: 13px; }
.ai-head .right { margin-left: auto; display: flex; gap: 5px; }
.ai-body { flex: 1; overflow-y: auto; padding: 10px 12px; display: flex; flex-direction: column; gap: 9px; }
.ai-msg { max-width: 100%; }
.ai-msg.u .ai-text { background: var(--neon-dim); border: 1px solid rgba(36,91,205,.25); border-radius: 9px 9px 2px 9px; padding: 7px 10px; font-size: 12.5px; }
.ai-msg.a .ai-text { font-size: 12.5px; line-height: 1.75; }
.ai-ctx { background: var(--panel); border: 1px dashed var(--control); border-radius: 6px; padding: 5px 8px;
  font-size: 10.5px; color: var(--text-dim); margin-bottom: 4px; white-space: pre-wrap; word-break: break-all; max-height: 70px; overflow: hidden; }
.ai-text :deep(p) { margin: 3px 0; }
.ai-text :deep(li) { margin-left: 18px; list-style: disc; }
.ai-text :deep(code) { background: var(--panel); padding: 0 5px; border-radius: 4px; color: var(--green); font-size: 11.5px; }
.ai-code { position: relative; background: var(--panel); border: 1px solid var(--border); border-radius: 7px;
  padding: 8px 10px; font-size: 11.5px; color: var(--green); white-space: pre-wrap; word-break: break-all;
  margin: 5px 0; font-family: Consolas, monospace; }
.ai-code .cp { position: absolute; top: 4px; right: 6px; font-size: 10px; color: var(--neon); cursor: pointer;
  background: var(--panel); padding: 1px 7px; border-radius: 4px; border: 1px solid var(--control); }
.ai-code .cp:hover { color: var(--neon); border-color: var(--neon); }
.ai-quote { background:var(--bg-soft); padding:10px 12px; color:var(--text-dim); font-size:12px; }
.ai-quote>div { display:flex; align-items:center; justify-content:space-between; }
.ai-quote textarea { width:100%; margin:6px 0; font-size:12px; resize:vertical; }
.ai-input { display: flex; gap: 8px; padding: 10px 12px; border-top: 1px solid var(--border); align-items: flex-end; }
.ai-input textarea { flex: 1; background: var(--panel); border: 1px solid var(--control); color: var(--text);
  border-radius: 7px; padding: 7px 10px; font-size: 12.5px; resize: none; }
.empty-hint { padding: 40px; text-align: center; line-height: 2; }
.blink { animation: bk 1.2s infinite; }
@keyframes bk { 50% { opacity: .45; } }
.mini { padding: 2px 9px; font-size: 11px; }
.small { font-size: 10.5px; }
.empty { text-align: center; padding: 24px 10px; line-height: 2; }
.rec-btn { border-color: rgba(251,191,36,.4); color: var(--yellow); }
.fs-ctrl { display: flex; align-items: center; gap: 4px; border: 1px solid var(--border); border-radius: 8px; padding: 2px 6px; }
.fs-btn { background: transparent; border: none; color: var(--text-dim); cursor: pointer; font-size: 12px; padding: 2px 5px; border-radius: 5px; }
.fs-btn:hover { background: var(--neon-dim, rgba(36,91,205,.12)); color: var(--neon); }
.fs-val { font-size: 11.5px; color: var(--text-dim); min-width: 34px; text-align: center; font-family: Consolas, monospace; }
.rec-btn.on { background: rgba(251,191,36,.15); border-color: var(--yellow); }
.sess-panel { margin-bottom: 12px; max-height: 320px; overflow-y: auto; }
.card-head { display: flex; align-items: center; gap: 10px; margin-bottom: 10px; }
table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
th { text-align: left; color: var(--text-dim); font-weight: 500; padding: 5px 8px; border-bottom: 1px solid var(--border); font-size: 11px; }
td { padding: 5px 8px; border-bottom: 1px solid var(--bg-soft); }
.mask { position: fixed; inset: 0; background: rgba(0,0,0,.55); z-index: 100;
  display: flex; align-items: center; justify-content: center; }
.play-modal { width: min(960px, 94vw); background: var(--panel); border: 1px solid var(--border);
  border-radius: 12px; overflow: hidden; display: flex; flex-direction: column; }
.play-head { display: flex; align-items: center; gap: 10px; padding: 10px 14px;
  border-bottom: 1px solid var(--border); font-size: 13px; flex-wrap: wrap; }
.play-head .right { margin-left: auto; display: flex; gap: 8px; align-items: center; }
.speed-sel { background: var(--bg-soft); border: 1px solid var(--border); color: var(--text);
  border-radius: 6px; padding: 3px 6px; font-size: 12px; }
.play-term { height: 55vh; padding: 8px; background: #0b1220; }
.play-foot { padding: 8px 14px; border-top: 1px solid var(--border); }
.conn-state{display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:10px 14px;background:var(--panel);border:1px solid var(--border);border-radius:9px;margin-bottom:10px;font-size:13px;overflow-wrap:anywhere}
.conn-state.ready span:last-child{color:var(--green)}.conn-state.closed span:nth-child(3){color:var(--red)}
.term-wrap,.main-row{min-width:0}.term-wrap.card,.term-host{overflow:hidden}.top{flex-wrap:wrap}.sess-panel{overflow:auto}
@media(max-width:800px){.top h2,.hostsel{flex-basis:100%;max-width:100%}.main-row{flex-direction:column;min-height:420px}.term-wrap{height:55vh;min-height:340px}.ai-panel{width:100%;max-width:100%}}
</style>
