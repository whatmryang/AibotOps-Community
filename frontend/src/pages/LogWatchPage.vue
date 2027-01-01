<template>
  <div class="page">
    <div v-if="refreshFailed" class="card" role="alert">数据更新失败，请稍后重试。 <button @click="refresh">重试</button></div>
    <div class="top">
      <h2>日志监控</h2>
      <button class="primary" @click="showForm = true" v-if="canManage">＋ 新盯防规则</button>
    </div>
    <p class="hint dim">增量盯防主机日志：每隔一段时间只读取新增行（行数游标，不拉全量、不重复告警），命中后按已配置渠道通知。首次采集建立基线，积压日志分批读取。</p>

    <!-- 内置模板 -->
    <div class="card presets" v-if="canManage && presets.length">
      <b class="small">一键套用：</b>
      <a v-for="(p, i) in presets" :key="i" class="preset" :title="p.desc" @click="applyPreset(i)">
        <span class="sev" :class="p.severity">{{sevName(p.severity)}}</span> {{ p.name }}
      </a>
    </div>

    <div class="cols">
      <!-- 规则列表 -->
      <div class="card">
        <div class="card-head"><b>盯防规则</b><span class="dim small">{{ rules.length }} 条</span></div>
        <div v-for="r in rules" :key="r.id" class="rule" :class="{ off: !r.enabled }">
          <div class="r-head">
            <span class="sev" :class="r.severity">{{ sevName(r.severity) }}</span>
            <b>{{ r.name }}</b>
            <span :class="['tag', r.enabled ? 'green' : 'gray']">{{ r.enabled ? '启用' : '停用' }}</span>
            <span class="right">
              <button class="mini" @click="checkNow(r)" v-if="canManage">立即检查</button>
              <button class="mini" @click="toggle(r)" v-if="canManage">{{ r.enabled ? '停用' : '启用' }}</button>
              <button class="mini danger" @click="delRule(r)" v-if="canManage">删除</button>
            </span>
          </div>
          <div v-if="r.enabled && !r.targets?.length" class="watch-line">尚无可用的采集目标或状态</div>
          <div v-for="t in r.targets" :key="t.host+'|'+t.path" class="watch-line">
            <span class="tag" :class="t.status==='ok'?'green':['stale','error'].includes(t.status)?'red':'yellow'">{{ labels[t.status] || '未知' }}</span>
            <strong>{{ t.host }}</strong>
            <span>上次成功 {{ t.last_ok ? fmt(t.last_ok) : '—' }}</span>
            <span v-if="t.backlog">积压 {{ t.backlog }} 行</span>
            <span v-if="t.error" class="red">{{ t.error }} · {{ fmt(t.attempt) }}</span>
            <small v-if="r.targets.length>1">{{ t.path }}</small>
          </div>
          <div class="dim small r-meta">
            <code>{{ r.pattern }}</code>
            <span>{{ r.log_paths }}</span>
            <span>间隔 {{ r.interval }} 秒 · {{ r.ai_analyze ? 'AI简析' : '无AI' }}{{ r.channels ? ' · 通知#' + r.channels : ' · 仅记录，未配置通知' }}</span>
          </div>
        </div>
        <div v-if="!rules.length" class="dim empty">暂无监控规则</div>
      </div>

      <!-- 命中记录 -->
      <div class="card">
        <div class="card-head"><b>命中记录</b><button class="mini" @click="load">刷新</button></div>
        <div v-for="h in hits" :key="h.id" class="hit">
          <div class="h-head">
            <span class="tag red">{{ h.hit_count }} 行</span>
            <b>{{ h.host_name }}</b>
            <span class="dim small mono">{{ h.log_path }}</span>
            <span class="dim small right">{{ fmt(h.ts) }}</span>
          </div>
          <pre class="h-lines mono">{{ h.lines }}</pre>
          <div v-if="h.ai_analysis" class="h-ai">{{ h.ai_analysis }}</div>
          <div v-if="h.notified" class="dim small">通知：{{ h.notified }}</div>
        </div>
        <div v-if="!hits.length" class="dim empty">目前没有匹配记录。请结合规则的采集状态判断。</div>
      </div>
    </div>

    <!-- 新建/编辑弹窗 -->
    <div class="mask" v-if="showForm" @click.self="showForm = false">
      <div class="dlg">
        <h3>新盯防规则</h3>
        <label>规则名称 <input v-model="form.name" placeholder="如：nginx 5xx 激增" /></label>
        <label>主机
          <select v-model="form.hostSel" multiple size="4">
            <option value="">全部 Linux 主机</option>
            <option v-for="h in linuxHosts" :key="h.id" :value="String(h.id)">{{ h.name }} ({{ h.ip }})</option>
          </select>
          <em class="dim">不选=全部 Linux 主机；按住 Ctrl 多选</em>
        </label>
        <label>日志路径（逗号分隔，不存在的自动跳过）
          <input v-model="form.log_paths" class="mono" placeholder="/var/log/messages,/var/log/nginx/error.log" /></label>
        <label>关键字正则（egrep 语法，忽略大小写）
          <input v-model="form.pattern" class="mono" placeholder="如：oom-kill|Out of memory" /></label>
        <div class="grid3">
          <label>严重度
            <select v-model="form.severity">
              <option value="critical">严重</option><option value="high">高</option>
              <option value="medium">中</option><option value="low">低</option>
            </select></label>
          <label>检查间隔(秒) <input v-model.number="form.interval" type="number" min="30" max="86400" /></label>
          <label>通知附样本行数 <input v-model.number="form.max_hits_per_alert" type="number" min="1" max="100" /></label>
        </div>
        <label>通知渠道
          <span class="chan-pick">
            <label v-for="c in channels" :key="c.id" class="chk">
              <input type="checkbox" :value="String(c.id)" v-model="form.chanList" /> {{ c.name }}
            </label>
            <span v-if="!channels.length" class="dim small">（到监控中心→告警规则页添加渠道）</span>
          </span>
        </label>
        <label class="chk"><input type="checkbox" v-model="form.ai_analyze" /> 命中后 AI 简析日志上下文</label>
        <div class="dlg-act">
          <button class="btn" @click="showForm = false">取消</button>
          <button class="btn primary" @click="save" :disabled="busy">保存并启用</button>
        </div>
        <div v-if="err" class="err-msg">{{ err }}</div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { usePagePolling } from '../usePagePolling'
import { api } from '../api'
import { can } from '../auth'

const rules = ref<any[]>([])
const hits = ref<any[]>([])
const presets = ref<any[]>([])
const channels = ref<any[]>([])
const hosts = ref<any[]>([])
const showForm = ref(false)
const busy = ref(false)
const err = ref('')
const canManage = computed(() => can('monitor_manage'))
const linuxHosts = computed(() => hosts.value.filter((h: any) => (h.asset_type || 'linux') === 'linux'))

const emptyForm = () => ({ name: '', hostSel: [] as string[], log_paths: '', pattern: '', severity: 'high', interval: 120, max_hits_per_alert: 20, chanList: [] as string[], ai_analyze: true })
const form = ref<any>(emptyForm())

const sevName = (s: string) => ({ critical: '严重', high: '高', medium: '中', low: '低' }[s] || s)
const labels:Record<string,string>={off:'已停用',ok:'采集正常',behind:'补采中',stale:'采集超时',pending:'等待首次采集',error:'采集失败'}
const fmt = (t: string) => t ? new Date(t.endsWith('Z')? t : t + 'Z').toLocaleString('zh-CN', { hour12: false, month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }) : '-'

async function load() {
  rules.value = await api.get('/api/logwatch/rules')
  hits.value = await api.get('/api/logwatch/hits?limit=40')
}

async function save() {
  busy.value = true; err.value = ''
  try {
    await api.post('/api/logwatch/rules', {
      name: form.value.name, host_ids: form.value.hostSel.filter((x: string) => x).join(','),
      log_paths: form.value.log_paths, pattern: form.value.pattern,
      severity: form.value.severity, interval: form.value.interval,
      max_hits_per_alert: form.value.max_hits_per_alert,
      channels: form.value.chanList.join(','), ai_analyze: form.value.ai_analyze, enabled: true,
    })
    showForm.value = false
    form.value = emptyForm()
    await load()
  } catch (e: any) { err.value = e.message || '保存失败' }
  finally { busy.value = false }
}

async function applyPreset(i: number) {
  if (!confirm(`套用模板「${presets.value[i].name}」？\n${presets.value[i].desc}\n\n首轮只记录基线不告警，之后新增命中才通知。`)) return
  await api.post(`/api/logwatch/presets/${i}/apply`, {})
  await load()
}

async function toggle(r: any) {
  await api.put(`/api/logwatch/rules/${r.id}`, { ...r, enabled: !r.enabled })
  await load()
}

async function checkNow(r: any) {
  await api.post(`/api/logwatch/rules/${r.id}/check-now`, {})
  setTimeout(load, 5000)
}

async function delRule(r: any) {
  if (!confirm(`删除规则「${r.name}」？`)) return
  await api.del(`/api/logwatch/rules/${r.id}`)
  await load()
}

const { refreshFailed, refresh } = usePagePolling(load, 15000)
onMounted(async () => {
  try { presets.value = await api.get('/api/logwatch/presets') } catch { /* */ }
  try { channels.value = await api.get('/api/monitor/channels') } catch { channels.value = [] }
  try { hosts.value = await api.get('/api/hosts') } catch { hosts.value = [] }
})

</script>

<style scoped>
.top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; }
.hint { font-size: 12px; margin-bottom: 12px; line-height: 1.7; }
.presets { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding: 10px 14px; margin-bottom: 12px; }
.preset { font-size: 12px; padding: 4px 12px; border: 1px solid var(--border); border-radius: 14px; cursor: pointer; color: var(--text-dim); }
.preset:hover { border-color: var(--neon); color: var(--neon); background: var(--neon-dim); }
.cols { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; align-items: start; }
.card-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; }
.rule { border: 1px solid var(--border); border-radius: 9px; padding: 9px 12px; margin-bottom: 8px; }
.rule.off { opacity: .5; }
.r-head { display: flex; align-items: center; gap: 8px; font-size: 13px; flex-wrap: wrap; }
.r-head .right { margin-left: auto; display: flex; gap: 5px; }
.sev { font-size: 10px; padding: 1px 7px; border-radius: 4px; }
.sev.critical { background: rgba(220,38,38,.2); color: var(--red); }
.sev.high { background: rgba(251,146,60,.15); color: var(--yellow); }
.sev.medium { background: rgba(251,191,36,.15); color: var(--yellow); }
.sev.low { background: rgba(96,165,250,.15); color: var(--neon); }
.r-meta { display: flex; flex-direction: column; gap: 2px; margin-top: 6px; }
.r-meta code { color: var(--green); font-size: 11px; font-family: Consolas, monospace; word-break: break-all; }
.tag { font-size: 10px; padding: 1px 8px; border-radius: 4px; }
.tag.green { background: rgba(19,157,109,.15); color: var(--green); }
.tag.red { background: rgba(248,113,113,.15); color: var(--red); }
.tag.gray { background: var(--border); color: var(--text-dim); }
.hit { border: 1px solid rgba(248,113,113,.3); border-left: 3px solid var(--red); border-radius: 8px; padding: 9px 12px; margin-bottom: 8px; }
.h-head { display: flex; align-items: center; gap: 8px; font-size: 12.5px; flex-wrap: wrap; }
.h-head .right { margin-left: auto; }
.h-lines { background: var(--panel); border-radius: 6px; padding: 8px 10px; font-size: 11px; color: var(--red);
  white-space: pre-wrap; word-break: break-all; max-height: 130px; overflow: auto; margin: 7px 0 0; }
.h-ai { font-size: 12px; margin-top: 7px; color: var(--text); background: var(--bg-soft); border-radius: 6px; padding: 7px 10px; line-height: 1.6; }
.empty { text-align: center; padding: 28px; font-size: 12.5px; }
.small { font-size: 11px; }
.mono { font-family: Consolas, monospace; }
.mini { padding: 2px 9px; font-size: 11px; }
.mini.danger { color: var(--red); }
.mask { position: fixed; inset: 0; background: rgba(5,8,15,.75); display: flex; align-items: center; justify-content: center; z-index: 50; }
.dlg { background: var(--panel); border: 1px solid var(--control); border-radius: 12px; padding: 22px; width: 560px; max-width: 92vw; max-height: 88vh; overflow-y: auto; }
.dlg h3 { margin-bottom: 14px; font-size: 15px; }
.dlg label { display: flex; flex-direction: column; gap: 5px; font-size: 12.5px; color: var(--text-dim); margin-bottom: 11px; }
.dlg input, .dlg select { background: var(--panel); border: 1px solid var(--control); color: var(--text); border-radius: 6px; padding: 7px 10px; font-size: 13px; }
.dlg select[multiple] option { padding: 3px 6px; }
.dlg em { font-style: normal; font-size: 10.5px; }
.grid3 { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 10px; }
.chk { flex-direction: row !important; align-items: center; gap: 6px !important; }
.chan-pick { display: flex; gap: 12px; flex-wrap: wrap; }
.dlg-act { display: flex; justify-content: flex-end; gap: 8px; margin-top: 14px; }
.btn { background: var(--bg-soft); border: 1px solid var(--control); color: var(--text); padding: 6px 14px; border-radius: 7px; cursor: pointer; font-size: 13px; }
.btn.primary { background: linear-gradient(135deg, #2563eb, #1d4ed8); border-color: #3b82f6; }
.btn:disabled { opacity: .45; cursor: not-allowed; }
.err-msg { color: var(--red); font-size: 12px; margin-top: 9px; }
.watch-line{display:flex;flex-wrap:wrap;gap:6px 10px;align-items:center;font-size:12px;margin:10px 0;padding:9px 10px;background:var(--bg);border-radius:6px;overflow-wrap:anywhere}
.cols{grid-template-columns:repeat(2,minmax(0,1fr))}
.cols .card,.rule,.r-meta{min-width:0;overflow-wrap:anywhere}
.r-head,.h-head{flex-wrap:wrap}.r-meta code,.r-meta span,.h-head span{white-space:normal;overflow-wrap:anywhere}
@media(max-width:980px){.cols{grid-template-columns:minmax(0,1fr)}}
</style>
