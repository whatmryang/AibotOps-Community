<template>
  <div v-if="show" class="mask" @click.self="!submitting && $emit('close')">
    <div class="card modal">
      <h3>⚡ 批量执行命令 <span class="dim small">（人工通道，与 AI 提交走同一审批流）</span></h3>

      <template v-if="!submittedJobId">
      <div class="scope-line">本次范围 {{hosts.length}} 台 · 将提交 {{selected.length}} 台 · 离线 {{hosts.filter(h=>selected.includes(h.id)&&h.status==='offline').length}} 台</div>
      <div class="hosts-pick">
        <label v-for="h in hosts" :key="h.id" class="host-chk">
          <input type="checkbox" :value="h.id" v-model="selected" :disabled="submitting" />
          <span :class="['dot', h.status === 'online' ? 'on' : h.status === 'offline' ? 'off' : '']"></span>
          {{ h.name }} <em class="dim mono">{{ h.ip }}</em>
        </label>
      </div>

      <section class="pilot" v-if="selected.length>1||staged">
        <label><input type="checkbox" v-model="staged" :disabled="submitting"> 灰度发布</label>
        <span v-if="!staged" class="dim">先验证一台，再分批变更</span>
        <fieldset v-else :disabled="submitting">
          <div class="choice">
            <label>试点主机 <select v-model="pilot" aria-label="试点主机">
              <option :value="0">请选择</option>
              <option v-for="h in hosts.filter(h=>selected.includes(h.id))" :key="h.id" :value="h.id">{{h.name}} · {{h.ip}}</option>
            </select></label>
            <label>每批台数 <input type="number" min="1" max="20" v-model.number="size"></label>
          </div>
          <label><input type="checkbox" v-model="auto"> 试点人工放行后，成功批次自动继续</label>
          <div class="sequence" v-if="valid">
            <span v-for="(g,i) in waves" :key="i"><b>{{i?'第 '+(i+1)+' 批':'试点'}}</b> {{g.map(id=>hosts.find(h=>h.id===id)?.name).join('、')}}</span>
          </div>
          <small v-else>至少选择两台主机，指定试点，每批 1 至 20 台。</small>
          <textarea rows="2" v-model="undo" class="script-input mono" aria-label="回滚脚本" maxlength="32000" placeholder="回滚脚本（选填），请勿填写密码、密钥或令牌"></textarea>
          <small>试点需审批。任一主机失败即暂停后续批次。回滚单独审批，仅针对成功主机。</small>
        </fieldset>
      </section>
      <textarea v-model="script"  rows="7" :disabled="submitting" class="mono script-input"
        placeholder="输入 shell 脚本，支持多行。例如：&#10;df -h&#10;free -m" @input="debouncedClassify"></textarea>

      <!-- 风险预检结果 -->
      <div v-if="risk" class="risk-line">
        风险预检：
        <span :class="['tag', riskTag]">{{ riskLabel }}</span>
        <span class="dim">{{ risk.reason }}</span>
        <span v-if="risk.blocked" class="blocked-note">该命令被安全策略禁止，无法提交</span>
      </div>

      <div class="modal-actions">
        <button @click="$emit('close')" :disabled="submitting">取消</button>
        <button class="primary" @click="submit" :disabled="!canSubmit || submitting">
          {{ submitting ? '提交中…' : staged ? '提交灰度审批' : risk && risk.risk === 'read' ? '提交并执行（只读自动放行）' : '提交任务' }}
        </button>
      </div>
      </template>
      <div v-if="err" class="err">{{ err }} <button v-if="!submittedJobId&&!risk" @click="debouncedClassify">重新预检</button></div>

      <!-- 提交成功后：任务状态 + 审批卡（change/danger 在此批准） -->
      <div v-if="submittedJobId" class="submitted">
        <ApprovalCard :job-id="submittedJobId" :key="submittedJobId" />
        <div class="done-hint">
          <button @click="$emit('close')">关闭</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed,onBeforeUnmount } from 'vue'
import { api, Host } from '../api'
import ApprovalCard from './ApprovalCard.vue'

const props = defineProps<{ show: boolean; hosts: Host[]; presetHostIds?: number[] }>()
const emit = defineEmits(['close'])

const selected = ref<number[]>([...(props.presetHostIds || [])])
const staged=ref(false),pilot=ref(0),size=ref(2),auto=ref(false),undo=ref('')
const valid=computed(()=>selected.value.length>1&&selected.value.includes(pilot.value)&&Number.isInteger(size.value)&&size.value>=1&&size.value<=20)
const waves=computed(()=>{
 if(!valid.value)return []
 const rest=selected.value.filter(id=>id!==pilot.value)
 const groups=[[pilot.value]]
 for(let i=0;i<rest.length;i+=size.value)groups.push(rest.slice(i,i+size.value))
 return groups
})
const script = ref('')
const risk = ref<any>(null)
const err = ref('')
const submitting = ref(false)
const submittedJobId = ref<number | null>(null)

const canSubmit = computed(() => (!staged.value||valid.value)&&risk.value && selected.value.length > 0 && script.value.trim() && !(risk.value && risk.value.blocked))
const riskLabel = computed(() => risk.value ? ({ read: '只读', change: '变更', danger: '危险' }[risk.value.risk as string] || '') : '')
const riskTag = computed(() => risk.value ? ({ read: 'green', change: 'yellow', danger: 'red' }[risk.value.risk as string] || 'gray') : 'gray')

let classifyTimer:number|undefined,seq=0
onBeforeUnmount(()=>{seq++;window.clearTimeout(classifyTimer)})
function debouncedClassify(){
 window.clearTimeout(classifyTimer)
 const key=++seq
 risk.value=null;err.value=''
 if(!script.value.trim())return
 classifyTimer=window.setTimeout(async()=>{
   try{
    const r=await api.post('/api/exec/classify',{script:script.value,host_ids:selected.value})
    if(key===seq)risk.value=r
   }catch{if(key===seq)err.value='预检失败，请重试'}
 },350)
}
async function submit() {
  if(submitting.value||submittedJobId.value||!canSubmit.value)return
  if(selected.value.length>1 && !confirm('确认提交给 '+selected.value.length+' 台主机？\n'+props.hosts.filter(h=>selected.value.includes(h.id)).map(h=>h.name+' · '+h.ip).join('\n')))return
  submitting.value = true; err.value = ''
  try {
    const r = await api.post('/api/exec/jobs', { script: script.value, host_ids: selected.value,rollout: staged.value?{pilot:pilot.value,size:size.value,auto:auto.value,rollback:undo.value}:undefined })
    submittedJobId.value = r.id
    window.dispatchEvent(new Event('aibotops-jobs-updated'))
    // 只读级已自动放行，ApprovalCard 会轮询显示结果
    if (r.status === 'approved') {
      await api.post(`/api/exec/jobs/${r.id}/run`)
    }
  } catch (e: any) { err.value = e.message }
  finally { submitting.value = false }
}
</script>

<style scoped>
.pilot{background:var(--bg-soft);border:1px solid var(--border);padding:12px;border-radius:10px;font-size:13px;margin-bottom:12px}
.pilot label{display:inline-flex;gap:6px;align-items:center;max-width:100%}.pilot .dim{margin-left:12px}
.pilot fieldset{display:grid;gap:12px;min-width:0;border:0;padding:12px 0 0;margin:0}
.choice{display:flex;gap:10px;flex-wrap:wrap}.choice input{width:72px}.choice select{max-width:min(245px,52vw)}
.sequence{display:grid;gap:5px;overflow:auto;max-height:105px;overflow-wrap:anywhere}.sequence b{display:inline-block;min-width:64px;color:var(--neon)}
.pilot small{color:var(--text-dim);line-height:1.6}.pilot textarea{box-sizing:border-box}

.mask {
  position: fixed; inset: 0; background: rgba(5,8,15,.7); backdrop-filter: blur(3px);
  display: flex; align-items: center; justify-content: center; z-index: 60;
}
.modal { width: min(680px,95vw);box-sizing:border-box; max-height: 88vh; overflow-y: auto; }
.modal h3 { margin-bottom: 14px; color: var(--neon); }
.small { font-size: 12px; font-weight: normal; }
.hosts-pick {
  display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 12px;
  max-height: 120px; overflow-y: auto;
}
.host-chk {
  display: flex; align-items: center; gap: 6px; padding: 6px 12px;
  background: var(--bg-soft); border: 1px solid var(--border); border-radius: 8px;
  cursor: pointer; font-size: 12.5px;
}
.host-chk:has(input:checked) { border-color: var(--neon); background: var(--neon-dim); }
.host-chk em { font-style: normal; font-size: 11px; }
.dot { width: 7px; height: 7px; border-radius: 50%; background: var(--text-dim); display: inline-block; }
.dot.on { background: var(--green); }
.dot.off { background: var(--red); }
.script-input { width: 100%; resize: vertical; font-size: 13px; line-height: 1.5; }
.risk-line { margin-top: 10px; font-size: 12.5px; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.blocked-note { color: var(--red); }
.modal-actions { display: flex; justify-content: flex-end; gap: 10px; margin-top: 14px; }
.err { color: var(--red); font-size: 12.5px; margin-top: 8px; }
.submitted { margin-top: 14px; }
.done-hint { display: flex; justify-content: flex-end; margin-top: 10px; }
.scope-line{padding:10px;background:var(--neon-dim);border-radius:7px;font-size:13px;margin-bottom:10px}
</style>
