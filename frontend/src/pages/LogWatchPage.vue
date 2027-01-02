<template>
  <div class="page">
    <div v-if="refreshFailed" class="card lw-err-banner" role="alert">数据更新异常，请稍后重试。 <button @click="refresh">重试</button></div>

    <div class="ws-head">
      <div class="ws-title">
        <h2>日志监控</h2>
        <span class="ws-pill" :class="errorTargetCount ? 'err' : (enabledCount ? 'ok' : '')">
          {{ enabledCount ? '启用 ' + enabledCount + ' 条规则' : '暂无启用规则' }}
        </span>
        <span class="ws-sub">按行数游标增量盯防主机日志，不拉全量、不重复告警；首轮采集建立基线，命中后按渠道通知。</span>
      </div>
      <div class="ws-acts">
        <button @click="load">刷新</button>
        <button class="primary" @click="showForm = true" v-if="canManage">＋ 新建盯防规则</button>
      </div>
    </div>

    <div class="ws-strip">
      <div><span>启用规则</span><b>{{ enabledCount }}</b></div>
      <div class="green"><span>采集正常</span><b>{{ okTargetCount }}</b></div>
      <div :class="{ red: errorTargetCount }"><span>采集异常</span><b>{{ errorTargetCount }}</b></div>
      <div :class="{ warn: hits.length }"><span>近期命中批次</span><b>{{ hits.length }}</b></div>
    </div>

    <div class="ws-tabs" role="tablist" aria-label="日志监控视图">
      <button type="button" role="tab" :class="{ on: view === 'hits' }" :aria-selected="view === 'hits'" @click="view = 'hits'">
        命中日志流<span v-if="hits.length" class="ws-cnt alert">{{ hits.length }}</span>
      </button>
      <button type="button" role="tab" :class="{ on: view === 'rules' }" :aria-selected="view === 'rules'" @click="view = 'rules'">
        盯防规则与常用模板<span class="ws-cnt">{{ rules.length }}</span>
      </button>
    </div>

    <!-- 命中日志流 -->
    <template v-if="view === 'hits'">
      <div class="ws-table-card" v-if="hits.length">
        <table>
          <thead>
            <tr><th>命中行数</th><th>主机</th><th>日志文件</th><th>内容摘要</th><th>时间</th><th>操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="h in hits" :key="h.id" class="ws-row-click" @click="activeHit = h">
              <td><span class="tag red">{{ h.hit_count + ' 行' }}</span></td>
              <td><b>{{ h.host_name }}</b></td>
              <td class="mono small dim">{{ h.log_path }}</td>
              <td class="mono small lw-preview">{{ firstLine(h.lines) }}</td>
              <td class="dim small">{{ fmt(h.ts) }}</td>
              <td @click.stop><button type="button" class="mini" @click="activeHit = h">查看上下文</button></td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-else class="card empty dim">目前没有匹配记录。请切换到「盯防规则与常用模板」核对各目标采集状态。</div>
    </template>

    <!-- 盯防规则与模板 -->
    <template v-else>
      <div class="card presets" v-if="canManage && presets.length">
        <b class="small">常用模板一键套用：</b>
        <button v-for="(p, i) in presets" :key="i" type="button" class="preset" :title="p.desc" @click="applyPreset(i)">
          <span class="sev" :class="p.severity">{{ sevName(p.severity) }}</span> {{ p.name }}
        </button>
      </div>

      <div class="ws-grid-2" v-if="rules.length">
        <div v-for="r in rules" :key="r.id" class="card rule" :class="{ off: !r.enabled }">
          <div class="r-head">
            <span class="sev" :class="r.severity">{{ sevName(r.severity) }}</span>
            <b>{{ r.name }}</b>
            <span :class="['tag', r.enabled ? 'green' : 'gray']">{{ r.enabled ? '启用' : '停用' }}</span>
          </div>
          <div class="dim small r-meta">
            <code class="lw-pat">{{ r.pattern }}</code>
            <span class="mono">{{ r.log_paths }}</span>
            <span>{{ '间隔 ' + r.interval + ' 秒 · ' + (r.ai_analyze ? 'AI 简析' : '无 AI') + (r.channels ? ' · 通知#' + r.channels : ' · 仅记录') }}</span>
          </div>
          <div class="lw-targets" v-if="r.targets?.length">
            <div v-for="t in r.targets" :key="t.host + '|' + t.path" class="watch-line">
              <span class="tag" :class="t.status === 'ok' ? 'green' : ['stale', 'error'].includes(t.status) ? 'red' : 'yellow'">{{ labels[t.status] || '未知' }}</span>
              <strong>{{ t.host }}</strong>
              <span class="dim">{{ '上次成功 ' + (t.last_ok ? fmt(t.last_ok) : '—') }}</span>
              <span v-if="t.backlog" class="dim">{{ '积压 ' + t.backlog + ' 行' }}</span>
              <span v-if="t.error" class="red">{{ t.error }}</span>
            </div>
          </div>
          <div v-else-if="r.enabled" class="watch-line dim">尚无可用的采集目标或状态</div>
          <div class="r-foot" v-if="canManage">
            <button class="mini" @click="checkNow(r)">立即检查</button>
            <button class="mini" @click="toggle(r)">{{ r.enabled ? '停用' : '启用' }}</button>
            <button class="mini danger" @click="delRule(r)">删除</button>
          </div>
        </div>
      </div>
      <div v-else class="card empty dim">暂无日志盯防规则。可套用上方常用模板或点击右上「新建盯防规则」</div>
    </template>

    <!-- 三级右侧宽抽屉：日志命中上下文与 AI 解读 -->
    <WsDrawer
      :open="!!activeHit"
      wide
      :title="activeHit ? '日志命中 · ' + activeHit.host_name : ''"
      :subtitle="activeHit ? activeHit.log_path + ' · ' + fmt(activeHit.ts) : ''"
      @close="activeHit = null"
    >
      <template #badge v-if="activeHit">
        <span class="tag red">{{ activeHit.hit_count + ' 行命中' }}</span>
      </template>
      <template v-if="activeHit">
        <div class="ws-kv">
          <div><small>来源主机</small><b>{{ activeHit.host_name }}</b></div>
          <div><small>命中时间</small><span>{{ fmt(activeHit.ts) }}</span></div>
          <div><small>日志文件</small><span class="mono">{{ activeHit.log_path }}</span></div>
          <div><small>通知状态</small><span>{{ activeHit.notified || '仅记录' }}</span></div>
        </div>
        <div class="ws-drawer-sec" v-if="activeHit.ai_analysis">
          <h4>AI 上下文简析</h4>
          <div class="h-ai">{{ activeHit.ai_analysis }}</div>
        </div>
        <div class="ws-drawer-sec">
          <h4>命中日志原文</h4>
          <pre class="ws-code-box wrap">{{ activeHit.lines }}</pre>
        </div>
      </template>
      <template #footer>
        <button @click="activeHit = null">关闭</button>
      </template>
    </WsDrawer>

    <!-- 新建弹窗 -->
    <div class="ws-modal-mask" v-if="showForm" @click.self="showForm = false">
      <div class="ws-modal">
        <div class="dlg">
          <h3>新建日志盯防规则</h3>
          <label>规则名称 <input v-model="form.name" placeholder="如：Nginx 5xx 激增" /></label>
          <label>主机
            <select v-model="form.hostSel" multiple size="4">
              <option value="">全部 Linux 主机</option>
              <option v-for="h in linuxHosts" :key="h.id" :value="String(h.id)">{{ h.name + ' (' + h.ip + ')' }}</option>
            </select>
            <em class="dim">不选 = 全部 Linux 主机；按住 Ctrl 多选</em>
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
              </select>
            </label>
            <label>检查间隔 (秒) <input v-model.number="form.interval" type="number" min="30" max="86400" /></label>
            <label>附带样本行数 <input v-model.number="form.max_hits_per_alert" type="number" min="1" max="100" /></label>
          </div>
          <label>通知渠道
            <span class="chan-pick">
              <label v-for="c in channels" :key="c.id" class="chk">
                <input type="checkbox" :value="String(c.id)" v-model="form.chanList" /> {{ c.name }}
              </label>
              <span v-if="!channels.length" class="dim small">（到监控中心 → 规则与静默添加渠道）</span>
            </span>
          </label>
          <label class="chk"><input type="checkbox" v-model="form.ai_analyze" /> 命中后 AI 简析日志上下文</label>
          <div v-if="err" class="err-msg">{{ err }}</div>
          <div class="dlg-act">
            <button @click="showForm = false">取消</button>
            <button class="primary" @click="save" :disabled="busy">保存并启用</button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { usePagePolling } from '../usePagePolling'
import { api } from '../api'
import { can } from '../auth'
import WsDrawer from '../components/WsDrawer.vue'

const view = ref<'hits' | 'rules'>('hits')
const rules = ref<any[]>([])
const hits = ref<any[]>([])
const activeHit = ref<any>(null)
const presets = ref<any[]>([])
const channels = ref<any[]>([])
const hosts = ref<any[]>([])
const showForm = ref(false)
const busy = ref(false)
const err = ref('')
const canManage = computed(() => can('monitor_manage'))
const linuxHosts = computed(() => hosts.value.filter((h: any) => (h.asset_type || 'linux') === 'linux'))
const enabledCount = computed(() => rules.value.filter(r => r.enabled).length)
const allTargets = computed(() => rules.value.flatMap(r => r.targets || []))
const okTargetCount = computed(() => allTargets.value.filter((t: any) => t.status === 'ok').length)
const errorTargetCount = computed(() => allTargets.value.filter((t: any) => ['stale', 'error'].includes(t.status)).length)

const emptyForm = () => ({ name: '', hostSel: [] as string[], log_paths: '', pattern: '', severity: 'high', interval: 120, max_hits_per_alert: 20, chanList: [] as string[], ai_analyze: true })
const form = ref<any>(emptyForm())

const sevName = (s: string) => ({ critical: '严重', high: '高', medium: '中', low: '低' }[s] || s)
const labels: Record<string, string> = { off: '已停用', ok: '采集正常', behind: '补采中', stale: '采集超时', pending: '等待首次采集', error: '采集异常' }
const fmt = (t: string) => t ? new Date(/(Z|[+-]\d\d:\d\d)$/i.test(t) ? t : t + 'Z').toLocaleString('zh-CN', { hour12: false, month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }) : '-'
const firstLine = (s: string) => (String(s || '').split('\n').find(x => x.trim()) || '—').slice(0, 96)

async function load() {
  const [rs, hs] = await Promise.all([api.get('/api/logwatch/rules'), api.get('/api/logwatch/hits?limit=40')])
  rules.value = Array.isArray(rs) ? rs : []
  hits.value = Array.isArray(hs) ? hs : []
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
.lw-err-banner { padding: 10px 14px; margin-bottom: 12px; color: var(--red); display: flex; align-items: center; gap: 10px; }
.lw-preview { max-width: 340px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.presets { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding: 12px 16px; margin-bottom: 14px; }
.preset { display: inline-flex; align-items: center; gap: 5px; font-size: 12px; padding: 4px 12px; border: 1px solid var(--border); border-radius: 999px; cursor: pointer; background: var(--bg-soft); color: var(--text-dim); }
.preset:hover { border-color: var(--neon); color: var(--neon); background: var(--neon-dim); }
.rule { padding: 15px 16px; display: flex; flex-direction: column; gap: 9px; }
.rule.off { opacity: .6; }
.r-head { display: flex; align-items: center; gap: 8px; font-size: 14px; flex-wrap: wrap; }
.r-meta { display: flex; flex-direction: column; gap: 3px; word-break: break-all; }
.lw-pat { display: inline-block; padding: 3px 8px; border-radius: 6px; background: #f1f5f9; color: #0f172a; font-family: Consolas, monospace; font-size: 12px; width: fit-content; max-width: 100%; overflow-wrap: anywhere; }
.lw-targets { display: flex; flex-direction: column; gap: 6px; }
.watch-line { display: flex; flex-wrap: wrap; gap: 6px 10px; align-items: center; font-size: 12px; padding: 7px 10px; background: #f8fafd; border: 1px solid var(--line); border-radius: 7px; overflow-wrap: anywhere; }
.r-foot { display: flex; justify-content: flex-end; gap: 6px; border-top: 1px solid var(--line); padding-top: 10px; }
.sev { font-size: 10.5px; padding: 2px 7px; border-radius: 4px; font-weight: 600; }
.sev.critical { background: #fdecea; color: #b4342d; }
.sev.high { background: #fff4e2; color: #a85a08; }
.sev.medium { background: #fef9c3; color: #854d0e; }
.sev.low { background: #ecf3ff; color: var(--neon); }
.tag { font-size: 11px; padding: 2px 7px; border-radius: 4px; white-space: nowrap; }
.tag.green { background: #e6f6ef; color: #08724f; }
.tag.red { background: #fdecea; color: #b4342d; }
.tag.yellow { background: #fff4e2; color: #a85a08; }
.tag.gray { background: #eef2f7; color: var(--text-dim); }
.h-ai { font-size: 13px; color: var(--text); background: #f2f6ff; border: 1px solid #d4e2fc; border-radius: 9px; padding: 11px 14px; line-height: 1.65; }
.empty { text-align: center; padding: 34px; font-size: 13px; }
.small { font-size: 11.5px; }
.mono { font-family: Consolas, monospace; }
.red { color: var(--red); }
.mini { padding: 3px 9px; font-size: 11.5px; }
.mini.danger { color: var(--red); }
.dlg h3 { margin: 0 0 12px; font-size: 16px; }
.dlg { display: flex; flex-direction: column; gap: 10px; }
.dlg label { display: flex; flex-direction: column; gap: 5px; font-size: 12.5px; color: var(--text-dim); }
.dlg input, .dlg select { background: var(--panel); border: 1px solid var(--control); color: var(--text); border-radius: 6px; padding: 7px 10px; font-size: 13px; }
.dlg em { font-style: normal; font-size: 11px; }
.grid3 { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 10px; }
.chk { flex-direction: row !important; align-items: center; gap: 6px !important; }
.chan-pick { display: flex; gap: 12px; flex-wrap: wrap; }
.dlg-act { display: flex; justify-content: flex-end; gap: 8px; margin-top: 8px; }
.err-msg { color: var(--red); font-size: 12px; }
@media (max-width: 760px) { .grid3 { grid-template-columns: 1fr; } .lw-preview { max-width: 180px; } }
</style>
