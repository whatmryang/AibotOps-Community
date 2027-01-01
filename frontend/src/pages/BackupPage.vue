<template>
  <div class="page">
    <div class="top">
      <h2>配置备份</h2>
      <button class="primary" @click="openPolicy" v-if="canManage">＋ 新备份策略</button>
    </div>
    <p class="hint dim">通过 SFTP 只读采集。快照超过两个策略周期视为逾期。下载前逐个文件校验，恢复由管理员手动执行。</p>
    <div class="bar9"><b>启用 {{ active.length }} 条</b><span>覆盖正常 {{ active.filter(p=>p.health?.state==='ok').length }} 条</span>
     <span class="problem9">需关注 {{ active.filter(p=>p.health?.state!=='ok').length }} 条</span>
     <button @click="reset">刷新记录</button></div>
    <p v-if="problem" class="problem9">{{problem}}</p>

    <!-- 快捷路径预设 -->
    <div class="card presets" v-if="canManage">
      <b class="small">常用路径：</b>
      <a v-for="(v, k) in presets" :key="k" class="preset" @click="makePolicy(k, v)">{{ presetName(k) }}</a>
    </div>

    <div class="cols">
      <!-- 策略列表 -->
      <div class="card">
        <div class="card-head"><b>备份策略</b></div>
        <div v-for="p in policies" :key="p.id" class="policy" :class="{ off: !p.enabled }">
          <div class="p-head">
            <b>#{{p.id}} {{ p.name }}</b>
            <span :class="['tag', p.enabled ? 'green' : 'gray']">{{ p.enabled ? '启用' : '停用' }}</span>
            <span class="right">
              <button class="mini" v-if="canManage" @click="editPolicy(p)" :disabled="p.health?.running">编辑</button>
              <button class="mini" @click="runNow(p)" v-if="canManage" :disabled="running!=null || !p.enabled || p.health?.running">{{ running === p.id || p.health?.running ? '备份中…' : '立即备份' }}</button>
              <button class="mini danger" @click="delPolicy(p)" v-if="canManage&&!p.enabled&&!p.health?.running">删除</button>
            </span>
          </div>
          <div class="bar9" v-if="p.health">
            <span class="dim">租户 #{{p.org_id}}</span>
            <b :class="{problem9:p.enabled&&p.health.state!=='ok'}">{{ states[p.health.state] }} · {{p.health.ok}}/{{p.health.targets}}</b>
            <span v-if="p.health.failed">失败 {{p.health.failed}}</span><span v-if="p.health.missing">缺失 {{p.health.missing}}</span><span v-if="p.health.late">逾期 {{p.health.late}}</span>
          </div>
          <div class="dim small p-meta mono">{{ p.paths }}</div>
          <div class="dim small p-meta">每 {{ p.interval_hours }}h · 保留 {{ p.keep }} 份 · {{ p.diff_notify ? '变更通知' : '不通知' }}{{ p.ai_review ? ' · AI审查' : '' }}<span v-if="p.last_run_at"> · 上次 {{ fmt(p.last_run_at) }}</span></div>
        </div>
        <div v-if="!policies.length" class="dim empty">暂无策略。点上方常用路径一键创建，或「＋ 新备份策略」自定义</div>
      </div>

      <!-- 快照记录 -->
      <div class="card">
        <div class="card-head">
          <b>快照记录 · {{total}}</b>
          <label class="chk small"><input type="checkbox" v-model="changedOnly" @change="reset" /> 只看有变更</label>
        </div>
        <div class="bar9">
          <select v-model="pid" @change="reset"><option :value="0">全部策略</option><option v-for="p in policies" :key="p.id" :value="p.id">{{ p.name }}</option></select>
          <select v-model="status" @change="reset"><option value="">所有状态</option><option value="failed">失败</option><option value="first">基线</option><option value="done">完成</option></select>
          <input v-model.trim="hid" placeholder="主机 ID" inputmode="numeric" style="width:100px" @change="reset" />
        </div>
        <div v-for="s in snapshots" :key="s.id" class="snap" :class="{ changed: s.changed, failed: s.status === 'failed' }" @click="openSnap(s)">
          <div class="s-head">
            <span class="s-st" :class="'st-' + s.status">{{ ({ first: '基线', done: '快照', failed: '失败' } as Record<string, string>)[s.status] || s.status }}</span>
            <b>{{ s.host_name }}</b>
            <span v-if="s.changed" class="tag orange">有变更</span>
            <span class="right dim small">{{ fmt(s.created_at) }}</span>
          </div>
          <div class="dim small">策略 #{{ s.policy_id }} · {{ s.file_count }} 个文件 · {{ fmtBytes(s.total_bytes) }}<span v-if="s.error" class="red"> · {{ s.error.slice(0, 60) }}</span></div>
        </div>
        <div v-if="!snapshots.length" class="dim empty">当前筛选下没有记录</div>
        <div class="bar9" v-if="total>10||page>1"><button :disabled="page<=1" @click="page--;load()">上一页</button>{{page}} / {{Math.max(1,Math.ceil(total/10))}}<button :disabled="page*10>=total" @click="page++;load()">下一页</button></div>
      </div>
    </div>

    <!-- 快照详情（diff） -->
    <div class="mask" v-if="detail" @click.self="detail = null">
      <div class="dlg wide">
        <h3>快照 #{{ detail.id }} · {{ detail.host_name }} <span class="dim small">{{ fmt(detail.created_at) }}</span></h3>
        <div class="bar9" v-if="canManage&&!detail.error&&detail.status!=='failed'">
          <button class="btn mini" @click="verify(detail)" :disabled="verifying">校验完整性</button>
          <b>{{ verified }}</b>
          <button class="btn mini" @click="download(detail)">打包下载（还原用）</button>
        </div>
        <div v-if="detail.ai_review" class="ai-box">AI 审查：{{ detail.ai_review }}</div>
        <pre class="diff mono">{{ detail.error || detail.diff_summary || '（首轮基线或无变更）' }}</pre>
        <div class="dlg-act"><button class="btn" @click="detail = null">关闭</button></div>
      </div>
    </div>

    <!-- 策略弹窗 -->
    <div class="mask" v-if="showForm" @click.self="showForm = false">
      <div class="dlg">
        <h3>{{ editing ? '编辑' : '新' }}备份策略</h3>
        <label class="chk-row"><input type="checkbox" v-model="form.enabled"/> 启用策略</label><label>策略名称 <input v-model="form.name" placeholder="如：生产机SSH与防火墙配置" /></label>
        <label>主机
          <select v-model="form.hostSel" multiple size="4">
            
            <option v-for="h in linuxHosts" :key="h.id" :value="String(h.id)">{{ h.name }} (#{{ h.id }})</option>
          </select>
          <em class="dim">不选时覆盖当前租户全部 Linux 主机，按 Ctrl 多选</em>
        </label>
        <label>备份路径（逗号分隔，文件或目录）
          <textarea v-model="form.paths" rows="2" class="mono" placeholder="/etc/ssh/sshd_config,/etc/firewalld,/etc/cron.d"></textarea>
          <em class="dim">配置快照按可用存储空间保存。大文件只展示哈希变化，校验覆盖全文。</em>
        </label>
        <div class="grid3">
          <label>间隔(小时) <input v-model.number="form.interval_hours" type="number" min="1" max="168" /></label>
          <label>保留份数 <input v-model.number="form.keep" type="number" min="1" max="90" /></label>
          <label class="chk-row"><input type="checkbox" v-model="form.ai_review" /> 变更AI审查</label>
        </div>
        <label class="chk-row"><input type="checkbox" v-model="form.diff_notify" /> 检测到变更时通知</label>
        <label v-if="form.diff_notify">通知渠道
          <span class="chan-pick">
            <label v-for="c in channels" :key="c.id" class="chk-row">
              <input type="checkbox" :value="String(c.id)" v-model="form.chanList" /> {{ c.name }}
            </label>
            <span v-if="!channels.length" class="dim small">（到监控中心→告警规则页添加）</span>
          </span>
        </label>
        <div class="dlg-act">
          <button class="btn" @click="showForm = false">取消</button>
          <button class="btn primary" @click="savePolicy" :disabled="busy">{{ editing ? '保存' : '创建' }}</button>
        </div>
        <div v-if="err" class="err-msg">{{ err }}</div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { api, API_BASE } from '../api'
import { can } from '../auth'

const canManage = computed(() => can('monitor_manage'))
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

const emptyForm = () => ({ enabled:true,name: '', hostSel: [] as string[], paths: '', interval_hours: 24, keep: 7, diff_notify: true, ai_review: false, chanList: [] as string[] })
const form = ref<any>(emptyForm())

const PRESET_NAMES: any = { ssh: 'SSH 配置', firewall: '防火墙', cron: '计划任务', nginx: 'Nginx', system: '账户与sudoers', services: 'systemd 服务' }
const presetName = (k: string) => PRESET_NAMES[k] || k

const fmt = (t: string) => t ? new Date(t + 'Z').toLocaleString('zh-CN', { hour12: false, month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }) : '-'
const fmtBytes = (n: number) => n == null ? '-' : n >= 1048576 ? (n / 1048576).toFixed(1) + 'MB' : n >= 1024 ? (n / 1024).toFixed(1) + 'KB' : n + 'B'

const states:Record<string,string>={disabled:'停用',empty:'无目标',missing:'缺少快照',ok:'正常',late:'逾期',failed:'失败'}
const active=computed(()=>policies.value.filter(x=>x.enabled))
const problem=ref(''),verified=ref(''),verifying=ref(false),pid=ref(0),hid=ref(''),status=ref(''),total=ref(0),page=ref(1),anchor=ref(0)
let seq=0
function reset(){page.value=1;anchor.value=0;load()}
async function load(){
 const request=++seq
 if(hid.value&&!Number.isInteger(+hid.value)){problem.value='主机 ID 需为数字';return}
 try{
   const [ps,data]=await Promise.all([api.get('/api/backup/policies'),api.get('/api/backup/snapshots?limit=10&page='+page.value+'&anchor='+(page.value>1?anchor.value:0)+'&policy_id='+pid.value+'&host_id='+(Number(hid.value)||0)+'&status='+status.value+'&changed_only='+changedOnly.value)])
   if(request!==seq)return
   policies.value=ps;snapshots.value=data.items;total.value=data.total;anchor.value=data.anchor;problem.value=''
 }catch(e:any){if(request===seq)problem.value='刷新失败，列表可能过时。'+e.message}
}
async function editPolicy(p:any,key='',paths=''){
 if(import.meta.env.MODE==='demo'){problem.value='体验站禁止执行备份，请在自己的部署中配置策略';return}
 try{
   hosts.value=await api.get('/api/backup/targets?org='+(p?.org_id||0))
   editing.value=p
   form.value=p?{...p,hostSel:(p.host_ids||'').split(',').filter(Boolean),chanList:(p.channels||'').split(',').filter(Boolean)}:{...emptyForm(),name:key?presetName(key)+'备份':'',paths}
   showForm.value=true;err.value=''
 }catch(e:any){problem.value=e.message}
}
function openPolicy(){editPolicy(null)}
function makePolicy(key:string,paths:string){editPolicy(null,key,paths)}
async function verify(s:any){
 verifying.value=true;verified.value=''
 try{const r=await api.get('/api/backup/snapshots/'+s.id+'/verify');if(detail.value?.id===s.id)verified.value=r.files+' 个文件校验通过'}
 catch(e:any){if(detail.value?.id===s.id)verified.value=e.message}
 finally{verifying.value=false}
}

async function savePolicy() {
  if(form.value.enabled&&!form.value.hostSel.length&&!confirm('确认覆盖本租户全部 Linux 主机，包括后续新增的主机？'))return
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
    // SFTP 拉取需要时间，轮询快照数
    for (let i = 0; i < 12; i++) {
      await new Promise(r => setTimeout(r, 5000))
      await load()
      if (!policies.value.find(x=>x.id===p.id)?.health?.running)break
    }
  } catch (e: any) { alert(e.message) }
  finally { running.value = null }
}

async function delPolicy(p: any) {
  if(!confirm('确认永久删除「'+p.name+'」和 '+p.health.snapshots+' 份快照？此操作不可撤销。'))return
  try{await api.del('/api/backup/policies/'+p.id+'?confirm_count='+p.health.snapshots);pid.value=0;reset()}catch(e:any){problem.value=e.message}
}
async function openSnap(s:any){
 if(!canManage.value)return
 try{detail.value=await api.get('/api/backup/snapshots/'+s.id);verified.value=''}catch(e:any){problem.value=e.message}
}

async function download(s: any) {
  const tok = localStorage.getItem('aibotops_token')
  try {
    const resp = await fetch(API_BASE + `/api/backup/snapshots/${s.id}/download`, { headers: { Authorization: 'Bearer ' + tok } })
    if (!resp.ok) { const e = await resp.json().catch(() => ({})); throw new Error(e.detail || ('HTTP ' + resp.status)) }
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
.top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; }
.hint { font-size: 12px; margin-bottom: 12px; line-height: 1.7; }
.presets { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding: 10px 14px; margin-bottom: 12px; }
.preset { font-size: 12px; padding: 4px 12px; border: 1px solid var(--border); border-radius: 14px; cursor: pointer; color: var(--text-dim); }
.preset:hover { border-color: var(--neon); color: var(--neon); background: var(--neon-dim); }
.cols { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; align-items: start; }
.card-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; }
.policy { border: 1px solid var(--border); border-radius: 9px; padding: 9px 12px; margin-bottom: 8px; }
.policy.off { opacity: .5; }
.p-head { display: flex; align-items: center; gap: 8px; font-size: 13px; flex-wrap: wrap; }
.p-head .right { margin-left: auto; display: flex; gap: 5px; }
.p-meta { margin-top: 5px; word-break: break-all; }
.snap { border: 1px solid var(--border); border-left: 3px solid var(--control); border-radius: 8px; padding: 8px 12px; margin-bottom: 6px; cursor: pointer; }
.snap:hover { border-color: rgba(36,91,205,.35); }
.snap.changed { border-left-color: var(--yellow); background: rgba(251,146,60,.05); }
.snap.failed { border-left-color: var(--red); opacity: .75; }
.s-head { display: flex; align-items: center; gap: 8px; font-size: 12.5px; }
.s-head .right { margin-left: auto; }
.s-st { font-size: 10px; padding: 1px 7px; border-radius: 4px; background: var(--border); color: var(--text-dim); }
.s-st.st-first { background: rgba(96,165,250,.15); color: var(--neon); }
.s-st.st-failed { background: rgba(248,113,113,.15); color: var(--red); }
.tag { font-size: 10px; padding: 1px 7px; border-radius: 4px; }
.tag.green { background: rgba(19,157,109,.15); color: var(--green); }
.tag.gray { background: var(--border); color: var(--text-dim); }
.tag.orange { background: rgba(251,146,60,.15); color: var(--yellow); }
.empty { text-align: center; padding: 24px; font-size: 12.5px; }
.small { font-size: 11px; }
.mono { font-family: Consolas, monospace; }
.red { color: var(--red); }
.mini { padding: 2px 9px; font-size: 11px; }
.mini.danger { color: var(--red); }
.chk { display: flex; align-items: center; gap: 5px; color: var(--text-dim); cursor: pointer; }
.chk-row { display: flex; align-items: center; gap: 6px; font-size: 12.5px; color: var(--text-dim); }
.mask { position: fixed; inset: 0; background: rgba(5,8,15,.75); display: flex; align-items: center; justify-content: center; z-index: 50; }
.dlg { background: var(--panel); border: 1px solid var(--control); border-radius: 12px; padding: 22px; width: 560px; max-width: 92vw; max-height: 88vh; overflow-y: auto; }
.dlg.wide { width: 760px; }
.dlg h3 { margin-bottom: 12px; font-size: 15px; }
.dlg label { display: flex; flex-direction: column; gap: 5px; font-size: 12.5px; color: var(--text-dim); margin-bottom: 11px; }
.dlg input, .dlg select, .dlg textarea { background: var(--panel); border: 1px solid var(--control); color: var(--text); border-radius: 6px; padding: 7px 10px; font-size: 13px; }
.dlg select[multiple] option { padding: 3px 6px; }
.dlg em { font-style: normal; font-size: 10.5px; }
.grid3 { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 10px; }
.grid3 .chk-row { align-self: end; padding-bottom: 8px; }
.chan-pick { display: flex; gap: 12px; flex-wrap: wrap; }
.dlg-act { display: flex; justify-content: flex-end; gap: 8px; margin-top: 14px; }
.dlg-acts-top { display: flex; justify-content: flex-end; margin-bottom: 8px; }
.btn { background: var(--bg-soft); border: 1px solid var(--control); color: var(--text); padding: 6px 14px; border-radius: 7px; cursor: pointer; font-size: 13px; }
.btn.primary { background: linear-gradient(135deg, #2563eb, #1d4ed8); border-color: #3b82f6; }
.btn:disabled { opacity: .45; cursor: not-allowed; }
.err-msg { color: var(--red); font-size: 12px; margin-top: 9px; }
.diff { background: var(--panel); border: 1px solid var(--border); border-radius: 8px; padding: 12px; font-size: 11.5px;
  color: var(--green); white-space: pre-wrap; word-break: break-all; max-height: 420px; overflow: auto; margin: 0; }
.ai-box { background: rgba(83,101,181,.08); border: 1px solid rgba(83,101,181,.3); border-radius: 8px;
  padding: 9px 12px; font-size: 12.5px; margin-bottom: 10px; line-height: 1.7; }

.bar9{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:10px 0;font-size:13px}
.bar9 select,.bar9 input{max-width:100%;width:auto;min-width:0}
.bar9 b{font-variant-numeric:tabular-nums}
.problem9{color:#cb7636}
.top,.card-head{flex-wrap:wrap;gap:10px}
.card,.page{min-width:0;overflow-wrap:anywhere}
@media(max-width:700px){.bar9 input{width:100%}.bar9 select{max-width:100%}.top h2{font-size:18px}}

.p-head,.p-head .right,.s-head{flex-wrap:wrap;gap:6px}.p-meta{white-space:normal;overflow-wrap:anywhere}.cols>*{min-width:0}
.dlg{max-width:94vw;max-height:90vh;overflow:auto}
@media(max-width:950px){.cols{grid-template-columns:minmax(0,1fr)}.grid3{grid-template-columns:1fr}}

</style>
