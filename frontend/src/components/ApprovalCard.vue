<template>
  <div v-if="loadError" class="load-error" role="status">
    {{ loadError }}<span v-if="job">。当前显示上次成功加载的详情。</span>
    <button class="mini" @click="load" :disabled="refreshing || busy">重试</button>
  </div>
  <div v-else-if="!job" class="dim running" role="status">正在加载任务 #{{ jobId }}…</div>
  <div v-if="job" ref="card" class="approval-card" :class="job.risk_level">
    <div class="head">
      <span class="a-ico">⚡</span>
      <b>执行任务 #{{ job.id }}</b>
      <span :class="['tag', sourceTag]">{{ sourceLabel }}</span>
      <span :class="['tag', riskTag]">{{ riskLabel }}</span>
      <span :class="['tag', statusTag]">{{ statusLabel }}</span>
      <span v-if="job.approver && job.approver !== 'system' && job.status !== 'pending'"
            :class="['tag', approvalSourceTag]"
            :title="'审批来源: ' + (job.approval_source || 'web')">来源·{{ approvalSourceLabel }}</span>
      <button v-if="!loadError" class="mini" @click="load" :disabled="refreshing || busy">刷新</button>
    </div>
    <pre class="script mono">{{ job.script }}</pre>
<div class="track">
      <div><b>提交 · {{job.user_id || '—'}}</b><small>{{stamp(job.created_at)}}</small></div>
      <div><b>{{job.status==='rejected'?'已拒绝':job.approver==='system'?'自动放行':job.approved_at?'已批准':'等待审批'}}</b><small>{{stamp(job.approved_at || (job.status==='rejected' ? job.finished_at : null))}}</small></div>
      <div><b>{{job.completed || 0}} / {{job.total_hosts || 0}} 台已返回</b><small>{{job.failed || 0}} 台失败</small></div>
    </div>
    <section class="waves" v-if="plan">
      <div class="wave-head"><b>{{plan.parent?'回滚 #'+plan.parent:'灰度发布'}} · 已完成 {{plan.cursor}} / {{plan.batches.length}} 批</b>
        <small>{{plan.auto?'试点放行后自动推进':'逐批放行'}}</small></div>
      <div class="wave-list">
        <div v-for="(batch,i) in plan.batches" :key="i" :class="['wave',batch.status]">
          <strong>{{!i&&!plan.parent?'试点':'第 '+(i+1)+' 批'}}</strong>
          <span>{{names(batch.ids)}}</span>
          <b>{{waveLabels[batch.status]}}</b>
        </div>
      </div>
      <p role="status" v-if="plan.reason||plan.halt">{{plan.halt?'已请求暂停，本批结束后停止派发':plan.reason}}</p>
      <div v-if="plan.undo">
        <details><summary>查看预设回滚脚本</summary><pre class="script mono">{{plan.undo}}</pre></details>
        <p v-if="plan.child">回滚任务 #{{plan.child}} · {{states[plan.child_status]||plan.child_status}}</p>
        <p v-if="canUndo">回滚顺序 · {{plan.eligible.map(names).join(' → ')}}。仅包含退出码为 0 的主机。</p>
      </div>
      <div class="actions" v-if="job.status==='paused'&&can('exec_approve')">
        <template v-if="!plan.pilot_failed">
          <input class="opinion" v-model.trim="note" maxlength="200" :placeholder="needsNote?'请填写失败处置说明':'放行备注（选填）'" aria-label="放行备注">
          <input v-if="job.risk_level==='danger'" class="confirm" v-model="gateText" placeholder="输入 CONFIRM">
          <button class="primary" :disabled="disabledGate||(needsNote&&!note)||(job.risk_level==='danger'&&gateText!=='CONFIRM')" @click="operate('resume')">放行下一批</button>
        </template>
        <button :disabled="disabledGate" @click="operate('stop')">终止余下批次</button>
      </div>
      <button v-if="job.status==='running'&&!plan.halt&&plan.cursor+1<plan.batches.length&&can('exec_approve')" :disabled="disabledGate" @click="operate('pause')">本批结束后暂停</button>
      <button v-if="canUndo&&can('exec_submit')" :disabled="disabledGate" @click="operate('rollback')">申请回滚</button>
    </section>
    <div v-else class="meta">目标主机 · {{job.targets?.map(h=>h.name).join('、') || job.host_ids}}</div>
    <div class="meta" v-if="job.approval_note">{{job.status==='pending'||job.approver==='system'?'分级说明':'审批备注'}} · {{job.approval_note}}</div>
    <div class="meta" v-if="job.approver && job.approver!=='system'">审批人 · {{job.approver}} · {{approvalSourceLabel}} {{job.external_ref}}</div>
    <div v-if="job.failure" role="alert" class="load-error">{{job.failure}}</div>
    <div v-if="job.status==='pending' && !decisionSent && can('exec_approve')" class="actions">
      <input class="opinion" v-model.trim="opinion" aria-label="审批意见" maxlength="255" placeholder="审批意见（选填，最多 255 字）">
      <input v-if="job.risk_level==='danger'" v-model="confirmText" placeholder="输入 CONFIRM 确认" class="confirm">
      <button class="primary" @click="approve" :disabled="busy||!!loadError||(job.risk_level==='danger' && confirmText!=='CONFIRM')">批准执行</button>
      <button class="danger" @click="reject" :disabled="busy||!!loadError">拒绝</button>
    </div>
    <div v-else-if="job.status==='pending'" class="dim running">{{decisionSent?'正在同步审批结果…':'等待有审批权限的人员处理'}}</div>
    <div v-else-if="job.status==='approved'" class="dim running">已批准，等待执行…
      <button class="mini" v-if="can('exec_submit') || can('exec_approve')" @click="startApproved" :disabled="busy||!!loadError">启动已批准作业</button>
    </div>
    <div v-else-if="job.status==='running'" class="dim running">正在等待剩余主机返回结果，请勿重复提交。</div>
    <div class="meta" v-if="job.finished_at && job.status!=='rejected'">结束时间 · {{stamp(job.finished_at)}}</div>
    <div class="results" v-if="results.length">
      <label><input type="checkbox" v-model="onlyFailed"> 只看失败主机</label>
      <div v-for="r in visibleResults" :key="r.host_id" class="res">
        <div class="res-head"><b>{{r.host_name}}</b><span class="dim">{{r.host_ip}}</span>
          <span :class="['tag',r.rc===0?'green':'red']">{{r.rc===null?'无退出码':'rc='+r.rc}}</span>
          <small>{{duration(r.started_at,r.finished_at)}}</small>
        </div>
        <details :open="r.rc!==0 || results.length===1">
          <summary>执行输出 · {{stamp(r.finished_at)}}</summary>
          <div v-if="r.stdout">标准输出<pre class="out mono">{{r.stdout}}</pre></div>
          <div v-if="r.stderr">错误输出<pre class="out mono">{{r.stderr}}</pre></div>
          <small v-if="!r.stdout&&!r.stderr">没有输出</small>
        </details>
      </div>
      <small v-if="onlyFailed&&!visibleResults.length">已返回的主机中暂无失败记录。</small>
    </div>
  </div>
</template>


<script setup lang="ts">
import { ref, computed, watch, onMounted, onActivated, onDeactivated, onBeforeUnmount } from 'vue'
import { api, JobDetail } from '../api'
import { auth,can } from '../auth'
import { approvalSourceLabel as approvalSourceLabelOf, approvalSourceTag as approvalSourceTagOf } from '../approval'

const props = defineProps<{ jobId: number; listedStatus?: string }>()
const emit = defineEmits(['decided'])

const job = ref<JobDetail['job'] | null>(null)
const results = ref<JobDetail['results']>([])
const busy = ref(false)
const opinion=ref(''),onlyFailed=ref(false)
const visibleResults=computed(()=>onlyFailed.value?results.value.filter(r=>r.rc!==0):results.value)
const instant=(s:string)=>new Date(/(Z|[+-][0-9]{2}:?[0-9]{2})$/i.test(s)?s:s+'Z')
const stamp=(s?:string|null)=>s?instant(s).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false}):'—'
const duration=(a?:string,b?:string)=>a&&b?Math.max(0,(instant(b).getTime()-instant(a).getTime())/1000).toFixed(1)+' 秒':''
async function startApproved(){
 if(busy.value||job.value?.status!=='approved'||!confirm('确认启动已批准的作业 #'+props.jobId+'？'))return
 stopReading();busy.value=true
 try{await api.post('/api/exec/jobs/'+props.jobId+'/run',{});emit('decided')}
 catch(e:any){alert(e.message)}
 finally{busy.value=false;load()}
}
const confirmText = ref('')
const card = ref<HTMLElement>()
const refreshing = ref(false)
const loadError = ref('')
const plan=computed(()=>job.value?.rollout)
const note=ref(''),gateText=ref('')
const disabledGate=computed(()=>busy.value||refreshing.value||!!loadError.value)
const needsNote=computed(()=>plan.value?.batches[(plan.value?.cursor||0)-1]?.status==='failed')
const canUndo=computed(()=>!!plan.value?.eligible.length&&(!plan.value.child||plan.value.child_status==='rejected')&&['done','failed','paused','stopped'].includes(job.value?.status||''))
const waveLabels:Record<string,string>={waiting:'未派发',running:'执行中',ok:'成功',failed:'失败',unknown:'需核查'}
const states:Record<string,string>={pending:'待审批',running:'执行中',done:'已完成',paused:'已暂停',failed:'失败',stopped:'已终止',rejected:'已拒绝',approved:'已批准'}
function names(ids:number[]){return ids.map(id=>(job.value?.targets?.find(h=>h.id===id)?.name||'主机')+' #'+id).join('、')}
watch(()=>plan.value?.revision,()=>{note.value='';gateText.value=''})
async function operate(action:string){
 const a=plan.value
 if(!a||disabledGate.value)return
 const prompt:Record<string,string>={resume:'放行 '+names(a.batches[a.cursor]?.ids||[])+(a.auto?'，成功后将自动推进余下批次':'')+'？已执行的主机不会重跑。',
 pause:'当前批次将执行完毕，暂停后续批次？',stop:'永久终止余下批次？已经执行的变更会保留。',
 rollback:'停止余下批次，提交独立回滚审批？目标为 '+a.eligible.map(names).join(' → ')+'。失败主机需另行核查。'}
 if(!confirm(prompt[action]))return
 stopReading();busy.value=true
 try{
  const r=await api.post('/api/exec/jobs/'+props.jobId+'/rollout',{action,revision:a.revision,note:note.value,confirm_text:gateText.value})
  emit('decided');window.dispatchEvent(new Event('aibotops-jobs-updated'))
  if(r.child)alert('已生成回滚任务 #'+r.child+'，请在任务与审批中查看')
 }catch(e:any){alert(e.message)}
 finally{busy.value=false;load()}
}
const decisionSent = ref(false)

const riskLabel = computed(() => ({ read: '只读', change: '变更', danger: '危险' }[job.value?.risk_level || ''] || ''))
const SOURCE_META: any = {
  rollout:{label:'灰度发布',cls:'cyan'}, rollback:{label:'回滚',cls:'yellow'},
  ai: { label: 'AI 对话', cls: 'purple' }, vuln_fix: { label: '漏洞修复', cls: 'red' },
  anomaly: { label: '异常排查', cls: 'orange' }, remediation: { label: 'AI 处置', cls: 'purple' },
  cron: { label: '定时任务', cls: 'yellow' },
  manual: { label: '人工提交', cls: 'cyan' },
}
const sourceLabel = computed(() => {
  const j: any = job.value
  if (!j) return ''
  return SOURCE_META[j.source || (j.ai_session_id ? 'ai' : 'manual')]?.label || '人工'
})
const sourceTag = computed(() => {
  const j: any = job.value
  if (!j) return 'gray'
  return SOURCE_META[j.source || (j.ai_session_id ? 'ai' : 'manual')]?.cls || 'gray'
})
const riskTag = computed(() => ({ read: 'green', change: 'yellow', danger: 'red' }[job.value?.risk_level || ''] || 'gray'))
const statusLabel = computed(() => ({ pending: '待审批', approved: '已批准', paused:'已暂停',stopped:'已终止',running: '执行中', done: '完成', failed: '失败', rejected: '已拒绝' }[job.value?.status || ''] || ''))
const statusTag = computed(() => ({ pending: 'yellow', paused:'yellow',stopped:'gray',running: 'cyan', done: 'green', failed: 'red', rejected: 'gray', approved: 'cyan' }[job.value?.status || ''] || 'gray'))
// 审批来源渠道徽标（微信审批通道）：共享常量与取值见 approval.ts
const approvalSourceLabel = computed(() => job.value ? approvalSourceLabelOf(job.value) : '')
const approvalSourceTag = computed(() => job.value ? approvalSourceTagOf(job.value) : 'gray')

// 三个入口均按任务 ID 挂载卡片。只跟踪未结束的任务，切走后使在途读取失效。
let active = false
let disposed = false
let readSeq = 0
let timer: number | undefined
let fastUntil = 0
const unfinished = computed(() => !!job.value && ['pending', 'approved', 'running','paused'].includes(job.value.status))
// 其他人审批后，任务可能从当前筛选中消失。列表先发现时立即核对详情。
watch(() => props.listedStatus, status => {
  if (active && unfinished.value && status !== job.value?.status && !(decisionSent.value && !status)) load()
})
function schedule() {
  if (!active || !unfinished.value) return
  const fast = !loadError.value && Date.now() < fastUntil
  timer = window.setTimeout(() => {
    if (document.hidden || !card.value?.isConnected) schedule()
    else load()
  }, fast ? 2000 : 20000)
}
async function load() {
  if (!active || busy.value) return
  window.clearTimeout(timer)
  const seq = ++readSeq
  refreshing.value = true
  try {
    const d: JobDetail = await api.get(`/api/exec/jobs/${props.jobId}`)
    if (seq !== readSeq) return
    if (d?.job?.id !== props.jobId || !Array.isArray(d.results)) throw new Error('任务数据格式异常')
    const previous = job.value?.status
    job.value = d.job
    results.value = d.results
    loadError.value = ''
    if (previous !== d.job.status) {
      fastUntil = ['approved', 'running'].includes(d.job.status) ? Date.now() + 60000 : 0
      if (previous === 'pending' && !decisionSent.value && props.listedStatus === 'pending') emit('decided')
    }
  } catch (e: any) {
    if (seq === readSeq) loadError.value = '任务 #' + props.jobId + ' 详情刷新失败，' + (e?.message || '请稍后重试')
  } finally {
    if (seq === readSeq) {
      refreshing.value = false
      schedule()
    }
  }
}

function stopReading() {
  window.clearTimeout(timer)
  ++readSeq
  refreshing.value = false
}
async function decide(send: () => Promise<unknown>) {
  if (busy.value || decisionSent.value || job.value?.status !== 'pending') return
  const owner = auth.user
  stopReading()
  busy.value = true
  try {
    await send()
    if (owner !== auth.user) return
    window.dispatchEvent(new Event('aibotops-jobs-updated'))
    if (disposed) return
    decisionSent.value = true
    fastUntil = Date.now() + 60000
    emit('decided')
  } catch (e: any) {
    if (active && owner === auth.user) alert(e.message)
  } finally {
    busy.value = false
    if (active && owner === auth.user) load()
  }
}
function approve() {
  if (job.value?.risk_level === 'danger' && confirmText.value !== 'CONFIRM') {
    alert('危险级任务需输入 CONFIRM'); return
  }
  if(!confirm(plan.value?'仅执行首批 '+names(plan.value.batches[0].ids)+'，确认批准？':'批准后立即执行任务 #'+props.jobId+'，共 '+job.value?.total_hosts+' 台主机。确认继续？'))return
  return decide(() => api.post('/api/exec/jobs/'+props.jobId+'/approve', {
    decision: 'approve', note: opinion.value || '界面审批', confirm_text: confirmText.value,
    source: 'web',
  }))
}

function reject() {
  if(!confirm('确定拒绝任务 #'+props.jobId+'？'))return
  return decide(() => api.post(`/api/exec/jobs/${props.jobId}/approve`, { decision: 'reject', note: opinion.value || '界面拒绝', source: 'web' }))
}

function activate() {
  if (active) return
  active = true
  if (!job.value || unfinished.value || loadError.value) load()
}
function deactivate() {
  active = false
  stopReading()
}
onMounted(activate)
onActivated(activate)
onDeactivated(deactivate)
onBeforeUnmount(() => { disposed = true; deactivate() })
</script>

<style scoped>
.waves{margin:12px 0;padding:14px;border:1px solid var(--border);border-radius:10px;font-size:13px;line-height:1.6;overflow-wrap:anywhere}
.wave-head,.wave{display:flex;align-items:center;justify-content:space-between;gap:10px}.wave-head{flex-wrap:wrap}
.wave-head small,.wave b{color:var(--text-dim)}.wave-list{max-height:240px;overflow:auto;margin:8px 0}
.wave{display:grid;grid-template-columns:56px 1fr 46px;border-top:1px solid var(--border);padding:8px 0}
.wave b{text-align:right;font-size:12px}.wave.ok b{color:var(--green)}.wave.failed b{color:var(--red)}.waves p,.waves summary{margin:8px 0;color:var(--neon)}.waves summary{cursor:pointer}
.waves .actions{flex-wrap:wrap;margin:10px 0}.waves input{max-width:100%;box-sizing:border-box}

.approval-card {
  margin-top: 12px; background: var(--bg-soft); border: 1px solid var(--border);
  border-radius: 10px; padding: 12px 14px; min-width:0;overflow-wrap:anywhere;
}
.approval-card.danger { border-color: rgba(248,113,113,.4); }
.tag.orange { background: rgba(251,146,60,.15); color: var(--yellow); }
.tag.purple { background: rgba(83,101,181,.18); color: var(--purple); }
.tag.yellow { background: rgba(251,191,36,.15); color: var(--yellow); }
.approval-card.change { border-color: rgba(251,191,36,.3); }
.head { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 8px; font-size: 13px; }
.load-error { color: var(--red); margin-top: 10px; font-size: 13px; }
.a-ico { color: var(--neon); }
.script {
  background: var(--bg); border: 1px solid var(--border); border-radius: 8px;
  padding: 10px 12px; font-size: 12.5px; overflow-x: auto; white-space: pre-wrap;
  color: var(--text); margin-bottom: 8px;
}
.meta { font-size: 12px; margin-bottom: 8px; }
.actions { display: flex; gap: 8px; align-items: center; margin-top: 8px; }
.confirm { width: 170px; }
.results { margin-top: 10px; }
.res { border-top: 1px dashed var(--border); padding-top: 8px; margin-top: 8px; }
.res-head { display: flex; gap: 8px; align-items: center; font-size: 12.5px; margin-bottom: 6px; }
.out {
  background: var(--bg); border-radius: 8px; padding: 10px; font-size: 12px;
  max-height: 260px; overflow: auto; white-space: pre-wrap; color: var(--text);
}
.running { font-size: 12.5px; margin-top: 6px; }
.mini { padding: 2px 10px; font-size: 12px; margin-left: 8px; }
.track{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin:14px 0}
.track div{border-left:3px solid var(--neon);padding:8px;background:var(--panel);border-radius:4px;font-size:13px}
small{display:block;color:var(--text-dim);font-size:12px;margin:5px 0}.actions,.res-head{flex-wrap:wrap}
.opinion{flex-basis:100%}.results{font-size:13px}.meta{margin-top:8px}summary{cursor:pointer;color:var(--neon);margin:8px 0}
@media(max-width:600px){.track{grid-template-columns:1fr}.track div{display:flex;flex-wrap:wrap;gap:5px;align-items:center;justify-content:space-between}.track small{margin:0}.confirm{width:100%}}
</style>
