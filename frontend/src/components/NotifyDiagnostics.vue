<template>
  <section class="diagnostics" aria-label="通知诊断">
    <div class="card">
      <header>
        <div><h3>渠道健康</h3><p>按北京时间统计已记录的投递。渠道接受后，仍需在收件端确认。</p></div>
        <div class="tools">
          <select :value="hours" aria-label="诊断范围" @change="changeHours">
            <option value="24">近 24 小时</option><option value="168">近 7 天</option><option value="720">近 30 天</option>
          </select>
          <button :disabled="busy" @click="load">刷新诊断</button>
        </div>
      </header>
      <div v-if="busy" class="empty" role="status">正在读取渠道状态…</div>
      <div v-else-if="failed" class="empty" role="alert">诊断加载失败，暂时无法判断渠道状态。 <button @click="load">重试</button></div>
      <div v-else-if="!channels.length" class="empty">{{manage?'尚未配置通知渠道。':'该时段没有可见的投递记录。'}}</div>
      <template v-else>
        <article v-for="c in channels" :key="c.id" class="health-row">
          <div class="identity">
            <b>{{safe(c.name) || '渠道 #' + c.id}}</b>
            <span v-if="manage && !c.enabled" class="tag gray">停用</span>
            <p>{{channelType(c)}}<template v-if="manage"> · 关联 {{c.rule_count}} 条规则</template></p>
            <small>受理率 {{c.total ? (100*c.accepted/c.total).toFixed(1)+'%' : '暂无数据'}}</small>
          </div>
          <div class="metrics">
            <div><small>投递总数</small><strong>{{c.total}}</strong></div>
            <div class="good"><small>已接受</small><strong>{{c.accepted}}</strong></div>
            <div :class="{bad:c.failed}"><small>失败</small><strong>{{c.failed}}</strong></div>
            <div :class="{warn:c.retrying}"><small>重试中</small><strong>{{c.retrying}}</strong></div>
            <div :class="{bad:c.overdue}"><small>其中逾期</small><strong>{{c.overdue}}</strong></div>
            <div v-if="c.total" class="meter" aria-hidden="true">
              <i :style="{width:pct(c.accepted,c.total)}"></i>
              <i :style="{width:pct(c.failed,c.total)}"></i>
              <i :style="{width:pct(c.retrying,c.total)}"></i>
            </div>
          </div>
          <div class="last">
            <small>{{c.last_at ? '最近投递 ' + localTime(c.last_at) : '该时段暂无投递'}}</small>
            <p v-if="c.last_error" class="bad">最近异常 · {{safe(c.last_error)}}</p>
          </div>
          <button class="detail-btn" :disabled="!c.total" @click="emit('details',c.id,safe(c.name))">投递明细</button>
        </article>
      </template>
    </div>
    <div v-if="manage && data" class="card rule-preview">
      <header>
        <div><h3>规则通知预览</h3><p>只读检查首发和升级配置，不发送消息。维护窗口、静默和值班安排可能影响实际投递。</p></div>
        <div class="tools" v-if="data.rules.length">
          <input v-model.trim="query" type="search" aria-label="搜索告警规则" placeholder="搜索规则名称" maxlength="100">
          <button :aria-pressed="onlyIssues" @click="onlyIssues=!onlyIssues">只看异常 {{issueCount}}</button>
        </div>
      </header>
      <p v-if="!data.escalation_enabled" class="warn">平台未启用升级通知，下方仅展示规则设置。</p>
      <div v-if="!routes.length" class="empty">{{data.rules.length?'未找到匹配规则。':'暂无告警规则。'}}</div>
      <article v-for="r in routes" :key="r.id" class="route-row">
        <div>
          <b>{{safe(r.name)}}</b> <span v-if="!r.enabled" class="tag gray">规则停用</span>
          <p v-for="issue in r.issues" :key="issue" class="bad">{{safe(issue)}}</p>
        </div>
        <div v-for="phase in phases" :key="phase">
          <small>{{phase==='primary'?'首发渠道':'升级渠道'}}</small>
          <template v-if="phase==='escalation'">
            <p v-if="!r.escalate_minutes || !r.escalate_max">未开启升级</p>
            <p v-else>{{r.escalate_minutes}} 分钟后 · 最多 {{r.escalate_max}} 次{{r.inherits?' · 复用首发渠道':''}}</p>
          </template>
          <div v-if="phase==='primary'||(r.escalate_minutes && r.escalate_max)" class="chips">
            <span v-for="ch in (phase==='escalation' && r.inherits ? r.primary : r[phase])" :key="ch.id"
              class="chip" :class="ch.state">{{safe(ch.name) || '#'+ch.id}} · {{labels[ch.state]}}</span>
            <small v-if="!(phase==='escalation' && r.inherits ? r.primary : r[phase]).length">未指定渠道</small>
          </div>
        </div>
      </article>
    </div>
  </section>
</template>

<script setup lang="ts">
import {computed, onActivated, onBeforeUnmount, onDeactivated, onMounted, ref, watch} from 'vue'
import {api} from '../api'
import {channelType, notificationText as safe} from '../notificationText'

const props = defineProps<{hours:number, canConfigure:boolean}>()
const emit = defineEmits<{(e:'details',id:number,name:string):void,(e:'update:hours',hours:number):void}>()
const phases = ['primary','escalation'] as const
const labels = {ready:'已启用',disabled:'停用',missing:'缺失',invalid:'配置无效'}
type Route = {id:number,name:string,state:keyof typeof labels}
type Rule = {id:number,name:string,enabled:boolean,primary:Route[],escalation:Route[],inherits:boolean,
  escalate_minutes:number,escalate_max:number,issues:string[]}
type Channel = {id:number,name:string,kind:string,msg_type:string,enabled:boolean,rule_count:number,
  total:number,accepted:number,failed:number,retrying:number,overdue:number,last_at:string|null,last_error:string}
type Result = {hours:number,manage:boolean,channels:Channel[],rules:Rule[],escalation_enabled:boolean}
const data = ref<Result|null>(null)
const query = ref(''), onlyIssues = ref(false), busy = ref(true), failed = ref(false)
const manage = computed(()=>props.canConfigure && data.value?.manage === true)
const channels = computed(()=>(data.value?.channels || []).filter(c=>manage.value || c.total>0))
const issueCount = computed(()=>data.value?.rules.filter(r=>r.issues.length>0).length || 0)
const routes = computed(()=>(data.value?.rules || []).filter(r=>
  (!onlyIssues.value || r.issues.length) && safe(r.name).toLowerCase().includes(query.value.toLowerCase())))
const pct = (v:number,n:number)=>100*v/n+'%'
const localTime = (s:string)=>new Date(/(Z|[+-]\d\d:\d\d)$/.test(s)?s:s+'Z')
  .toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false})
function changeHours(e:Event){emit('update:hours',Number((e.target as HTMLSelectElement).value))}

let seq=0, active=true
async function load(){
  if(!active)return
  const key=++seq
  busy.value=true
  failed.value=false
  data.value=null
  try {
    const result:Result = await api.get('/api/monitor/notify-diagnostics?hours='+props.hours)
    if(key!==seq)return
    if(!Array.isArray(result?.channels) || (result.manage && !Array.isArray(result.rules))) throw Error()
    data.value=result
  } catch {if(key===seq)failed.value=true}
  finally {if(key===seq)busy.value=false}
}
function pause(){seq++;active=false;data.value=null}
onMounted(load)
watch(()=>[props.hours,props.canConfigure],load)
onDeactivated(pause)
onBeforeUnmount(pause)
onActivated(()=>{if(!active){active=true;load()}})
</script>
<style scoped>
.diagnostics{display:grid;gap:16px;min-width:0;font-size:13px;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
.card{min-width:0;padding:22px}
header,.tools,.chips{display:flex;align-items:center;flex-wrap:wrap;gap:8px}
header{justify-content:space-between;gap:12px;padding-bottom:12px}
h3{font-size:17px;margin:0}
select,input{width:auto;min-width:0}
.tools{max-width:100%}
.tools input{width:170px;flex:1}
button[aria-pressed=true]{border-color:var(--neon);background:var(--neon-dim);color:var(--neon)}
small,p{display:block;font-size:12px;color:var(--text-dim);line-height:1.6;margin:4px 0}
article{display:grid;align-items:center;gap:20px;padding:17px 0;border-top:1px solid var(--border)}
article:last-child{padding-bottom:0}
.health-row{grid-template-columns:minmax(0,1fr) minmax(310px,2fr) minmax(0,1.25fr) auto}
.route-row{grid-template-columns:1fr 1.2fr 1.2fr;align-items:start}
.metrics{display:grid;grid-template-columns:repeat(5,1fr);gap:8px 4px}
.metrics strong{font-size:20px;font-weight:600}
.meter{grid-column:1/-1;display:flex;height:4px;border-radius:4px;overflow:hidden;background:var(--bg)}
.meter i{background:var(--green)}.meter i+i{background:var(--red)}.meter i+i+i{background:var(--yellow)}
.good,.ready{color:var(--green)}
.bad,.missing,.invalid{color:var(--red)}
.warn,.disabled{color:var(--yellow)}
.empty{background:var(--bg);border-radius:8px;padding:24px;text-align:center;color:var(--text-dim)}
.chip{border-radius:6px;padding:4px 8px;font-size:12px;background:var(--bg)}
.chips{gap:6px}
@media(max-width:1060px){
.health-row{grid-template-columns:minmax(0,1fr) auto;gap:10px}
.metrics{grid-column:1/-1;grid-row:2}
.last{grid-column:1/-1}
.detail-btn{grid-column:2;grid-row:1}
}
@media(max-width:760px){
.route-row{grid-template-columns:1fr;gap:8px}
.metrics strong{font-size:17px}
.metrics small{font-size:11px}
.diagnostics{gap:10px}
}
</style>
