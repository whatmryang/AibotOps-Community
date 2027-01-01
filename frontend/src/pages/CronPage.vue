<template>
  <div class="page">
    <div class="page-head">
      <h2>定时任务</h2>
      <button class="btn primary" @click="openForm()" v-if="isAdmin">＋新建任务</button>
    </div>
    <p class="dim hint">cron 表达式为 5 段（分 时 日 月 周）。安全模型与人工任务一致：只读脚本自动执行；变更/危险脚本到点后生成审批任务，<b class="warn">需人工批准才会真正执行</b>；黑名单命令直接拒绝。</p>

    <p role="alert" v-if="loadError">{{loadError}} <button @click="load()">重试</button></p>
    <div class="table-box"><table class="tbl">
      <thead><tr><th>名称</th><th>cron</th><th>脚本</th><th>主机</th><th>风险</th><th>上次运行</th><th>状态</th><th></th></tr></thead>
      <tbody>
        <tr v-for="t in tasks" :key="t.id" :class="{ off: !t.enabled }">
          <td>{{ t.name }}</td>
          <td class="mono">{{ t.cron_expr }}</td>
          <td class="mono pat" :title="t.script">{{ t.script }}</td>
          <td class="dim">{{ (t.host_names || []).join(', ') }}</td>
          <td><span class="risk" :class="t.risk_level">{{ t.risk_level }}</span></td>
          <td class="dim nowrap">{{ stamp(t.last_run_at) }}</td>
          <td>
            <span :class="t.enabled ? 'ok' : 'dim'">{{ t.enabled ? '启用' : '停用' }}</span>
            <span v-if="t.last_status" class="last" :class="t.last_status">{{ statusName(t.last_status) }}</span>
          </td>
          <td class="acts"><button class="btn" @click="showRuns(t)">历史</button>
            <template v-if="isAdmin">
            <button class="btn" :disabled="running!==null" @click="runNow(t)">立即执行</button>
            <a class="lnk" @click="openForm(t)">编辑</a>
            <a class="lnk" @click="toggle(t)">{{ t.enabled ? '停用' : '启用' }}</a>

            <a class="lnk danger" @click="del(t)">删除</a></template>
          </td>
        </tr>
        <tr v-if="!tasks.length"><td colspan="8" class="dim empty">{{loadError?'暂时无法读取计划':loading?'加载中…':'暂无定时任务'}}</td></tr>
      </tbody>
    </table></div>

    <!-- 运行历史弹窗 -->
    <div class="mask" v-if="runsOf" @click.self="runsOf = null">
      <div class="dlg history">
        <h3>运行历史 · {{ runsOf.name }}</h3>
        <div class="dim">北京时间 · 最近 20 次运行</div>
        <div v-if="runError" role="alert">历史读取失败 <button @click="readRuns()">重试</button></div>
        <div class="table-box"><table class="tbl"><thead><tr><th>时间</th><th>结果</th><th>关联任务</th><th>说明</th></tr></thead>
          <tbody>
            <tr v-for="r in runs" :key="r.id">
              <td class="dim nowrap">{{ stamp(r.ts) }}</td>
              <td><span class="last" :class="r.status">{{ statusName(r.status) }}</span></td>
              <td class="mono"><button v-if="r.job_id" class="btn" @click="selectedJob=r.job_id">查看 #{{r.job_id}}</button><span v-else>—</span></td>
              <td class="dim">{{ r.summary }}</td>
            </tr>
            <tr v-if="!runs.length"><td colspan="4" class="dim empty">{{runError?'加载失败':reading?'加载中…':'暂无运行记录'}}</td></tr>
          </tbody>
        </table></div>
        <ApprovalCard v-if="selectedJob" :key="selectedJob" :job-id="selectedJob" @decided="refreshRuns" />
        <div class="dlg-act"><button class="btn" @click="runsOf = null">关闭</button></div>
      </div>
    </div>

    <!-- 新建/编辑弹窗 -->
    <div class="mask" v-if="showForm" @click.self="showForm = false">
      <div class="dlg">
        <h3>{{ form.id ? '编辑任务' : '新建定时任务' }}</h3>
        <p class="dim hint" v-if="form.id">保存不会更改计划的启停状态。</p>
        <label>名称<input v-model="form.name" placeholder="如：每日日志清理" /></label>
        <label>cron 表达式<input v-model="form.cron_expr" class="mono" placeholder="*/10 * * * *　（每10分钟）" />
          <span class="dim cron-help">常用：* * * * * 每分钟 · */5 * * * * 每5分钟 · 0 2 * * * 每天凌晨2点 · 0 9 * * mon 每周一9点（调度器时区）</span>
        </label>
        <label>执行脚本<textarea v-model="form.script" @input="preRisk=null" rows="4" class="mono" placeholder="df -h"></textarea></label>
        <label>目标主机（多选）
          <div class="host-pick">
            <label v-for="h in hosts" :key="h.id" class="hp">
              <input type="checkbox" :value="h.id" v-model="form.host_ids" /> {{ h.name }}
              <span class="dim mono small">{{ h.ip }}</span>
            </label>
          </div>
        </label>
        <div v-if="preRisk" class="risk-box" :class="preRisk.risk">
          风险预检：<b>{{ preRisk.risk }}</b> — {{ preRisk.reason }}
          <span v-if="preRisk.blocked" class="warn">（黑名单命中，禁止创建）</span>
          <span v-else-if="preRisk.risk !== 'read'" class="warn">（到点后将进入人工审批）</span>
        </div>
        <div class="dlg-act">
          <button class="btn" @click="precheck" :disabled="!form.script">风险预检</button>
          <button class="btn" @click="showForm = false">取消</button>
          <button class="btn primary" @click="save" :disabled="saving">保存</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import ApprovalCard from '../components/ApprovalCard.vue'
import { ref,computed,onMounted,onActivated,onDeactivated,onBeforeUnmount } from 'vue'
import { api } from '../api'
import { can } from '../auth'

const isAdmin = computed(() => can('cron_manage'))
const tasks = ref<any[]>([])
const hosts = ref<any[]>([])
const showForm = ref(false)
const runsOf = ref<any>(null)
const runs = ref<any[]>([])
const preRisk = ref<any>(null)
const emptyForm = () => ({ id: 0, name: '', script: '', cron_expr: '', host_ids: [] as number[] })
const form = ref<any>(emptyForm())

const statusName = (s: string) => ({ ok: '成功',running:'执行中',queued:'已排队',rejected:'已拒绝',unknown:'结果未知', failed: '失败', pending_approval: '待审批', blocked: '已拦截' }[s] || s)

const running=ref<number|null>(null),saving=ref(false),selectedJob=ref<number|null>(null)
const reading=ref(false),runError=ref(false),loadError=ref(''),loading=ref(false)
const stamp=(t:string)=>t?new Date(t.endsWith('Z')?t:t+'Z').toLocaleString('zh-CN',{hour12:false,timeZone:'Asia/Shanghai'}):'—'
let seq=0,rseq=0,timer:number|undefined
async function load(){
 const key=++seq
 loading.value=true
 try{
   const r=await api.get('/api/phase4/cron-tasks')
   if(!Array.isArray(r))throw Error()
   if(key===seq){tasks.value=r;loadError.value=''}
 }catch{if(key===seq)loadError.value='计划读取失败，请刷新后再操作。'}
 finally{if(key===seq)loading.value=false}
}
async function fetchHosts(){
  try{hosts.value=await api.get('/api/hosts')}catch{alert('主机列表加载失败，请重新打开编辑框')}
}

function openForm(t?: any) {
  preRisk.value = null
  form.value = t ? { id: t.id, name: t.name, script: t.script, cron_expr: t.cron_expr,
    host_ids: t.host_ids.split(',').map(Number).filter(Boolean) } : emptyForm()
  showForm.value = true;fetchHosts()
}

async function precheck() {
  const value=form.value.script
  try {const r = await api.post('/api/exec/classify', {
    script: form.value.script, host_ids: form.value.host_ids.length ? form.value.host_ids : [0] })
  if(value===form.value.script)preRisk.value=r
  }catch{alert('风险预检失败，请稍后重试')}
}

async function save() {
  const f = form.value
  if (!f.name || !f.script || !f.cron_expr || !f.host_ids.length) return alert('名称/脚本/cron/主机必填')
  const body = { name: f.name, script: f.script, cron_expr: f.cron_expr,
    host_ids: f.host_ids.join(',') }
  if(saving.value)return
  saving.value=true
  try {
    if (f.id) await api.put(`/api/phase4/cron-tasks/${f.id}`, body)
    else await api.post('/api/phase4/cron-tasks', body)
    showForm.value = false
    load()
  } catch (e: any) { alert(e.message || '保存失败') } finally{saving.value=false}
}

async function runNow(t:any){
  if(running.value!==null||!confirm('确认立即触发「'+t.name+'」？目标 '+t.host_names.join('、')+'。只读作业将直接执行，变更作业仍需审批。'))return
  running.value=t.id
  try{
    const r=await api.post('/api/phase4/cron-tasks/'+t.id+'/run-now')
    window.dispatchEvent(new Event('aibotops-jobs-updated'))
    showRuns(t,r.run?.job_id)
    load()
  }catch(e:any){alert(e.message || '触发失败')}
  finally{running.value=null}
}

async function toggle(t: any) { await api.put(`/api/phase4/cron-tasks/${t.id}/toggle`); load() }

async function del(t: any) {
  if (!confirm(`删除定时任务「${t.name}」？`)) return
  await api.del(`/api/phase4/cron-tasks/${t.id}`); load()
}

function showRuns(t:any,id?:number){
  runsOf.value=t;selectedJob.value=id||null;runs.value=[];readRuns()
}
async function readRuns(){
  const id=runsOf.value?.id
  if(!id)return
  const key=++rseq
  reading.value=true
  try{
   const result=await api.get('/api/phase4/cron-tasks/'+id+'/runs')
   if(!Array.isArray(result))throw Error()
   if(key===rseq){runs.value=result;runError.value=false}
  }catch{if(key===rseq)runError.value=true}
  finally{if(key===rseq)reading.value=false}
}
function refreshRuns(){readRuns();load()}
function start(){
 if(timer!==undefined)return
 load()
 timer=window.setInterval(()=>{
  if(document.hidden||showForm.value||loading.value)return
  if(runsOf.value&&!reading.value)readRuns()
  if(tasks.value.some(t=>['pending_approval','queued','running'].includes(t.last_status)))load()
 },8000)
}
function stop(){window.clearInterval(timer);timer=undefined;seq++;rseq++;reading.value=false;runsOf.value=null}
onMounted(start);onActivated(start);onDeactivated(stop);onBeforeUnmount(stop)
</script>

<style scoped>
.page-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }
.hint { font-size: 12px; margin-bottom: 14px; line-height: 1.7; }
.warn { color: var(--yellow); }
.tbl { width: 100%; border-collapse: collapse; font-size: 12.5px; background: var(--panel); border-radius: 10px; overflow: hidden; }
.tbl th { text-align: left; padding: 8px 10px; color: var(--text-dim); font-weight: 500; background: var(--panel); border-bottom: 1px solid var(--border); }
.tbl td { padding: 7px 10px; border-bottom: 1px solid var(--bg-soft); vertical-align: top; }
.tbl tr.off td { opacity: 0.45; }
.mono { font-family: 'JetBrains Mono', monospace; }
.small { font-size: 11px; }
.pat { max-width: 200px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.nowrap { white-space: nowrap; }
.empty { text-align: center; padding: 18px; }
.risk { padding: 1px 8px; border-radius: 4px; font-size: 11px; }
.risk.read { background: rgba(19,157,109,.15); color: var(--green); }
.risk.change { background: rgba(251,191,36,.15); color: var(--yellow); }
.risk.danger { background: rgba(248,113,113,.15); color: var(--red); }
.last { margin-left: 6px; font-size: 11px; padding: 1px 6px; border-radius: 4px; background: var(--bg-soft); }
.last.ok { color: var(--green); }
.last.pending_approval { color: var(--yellow); }
.last.failed, .last.blocked { color: var(--red); }
.ok { color: var(--green); }
.acts { white-space: nowrap; }
.lnk { color: var(--neon); cursor: pointer; margin-right: 8px; font-size: 12px; }
.lnk.danger { color: var(--red); }
.mask { position: fixed; inset: 0; background: rgba(5,8,15,.7); display: flex; align-items: center; justify-content: center; z-index: 50; }
.dlg { background: var(--panel); border: 1px solid var(--control); border-radius: 12px; padding: 22px; width: 540px; max-width: 92vw; max-height: 88vh; overflow: auto; }
.dlg h3 { margin-bottom: 14px; font-size: 15px; }
.dlg label { display: block; font-size: 12px; color: var(--text-dim); margin-bottom: 10px; }
.dlg input:not([type]), .dlg input[type=text], .dlg textarea, .dlg select {
  width: 100%; margin-top: 4px; background: var(--panel); border: 1px solid var(--control); color: var(--text);
  border-radius: 6px; padding: 7px 10px; font-size: 13px; box-sizing: border-box; }
.dlg textarea { resize: vertical; }
.cron-help { display: block; font-size: 11px; margin-top: 4px; }
.host-pick { display: flex; flex-direction: column; gap: 4px; margin-top: 4px; max-height: 120px; overflow: auto; }
.hp { display: flex; align-items: center; gap: 6px; color: var(--text) !important; font-size: 12.5px; }
.hp input { width: auto !important; margin: 0 !important; }
.risk-box { font-size: 12px; padding: 8px 12px; border-radius: 8px; background: var(--panel); border: 1px solid var(--control); margin-bottom: 10px; }
.risk-box.danger { border-color: rgba(248,113,113,.4); }
.risk-box.change { border-color: rgba(251,191,36,.4); }
.dlg-act { display: flex; justify-content: flex-end; gap: 8px; margin-top: 14px; }
.btn { background: var(--bg-soft); border: 1px solid var(--control); color: var(--text); padding: 6px 14px; border-radius: 7px; cursor: pointer; font-size: 13px; }
.btn:disabled { opacity: 0.5; }
.btn.primary { background: linear-gradient(135deg, #2563eb, #1d4ed8); border-color: #3b82f6; }
.history{width:780px}.table-box{max-width:100%;overflow:auto}.acts .btn{margin-right:5px}.btn.primary{color:white}
.last.running,.last.queued{color:var(--neon)}.dlg .tbl{min-width:440px}
@media(max-width:780px){
.page>.table-box .tbl,.page>.table-box tbody,.page>.table-box tr,.page>.table-box td{display:block}
.page>.table-box thead{display:none}.page>.table-box tr{padding:12px;border-bottom:1px solid var(--border)}
.page>.table-box td{white-space:normal;max-width:100%;border:0;padding:4px;overflow-wrap:anywhere}
.page>.table-box td:first-child{font-weight:600;font-size:14px}.dlg{padding:12px}.acts{line-height:30px}}
</style>
