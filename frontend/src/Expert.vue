<script setup>
import {ref, computed, onMounted, nextTick} from 'vue'
defineEmits(['notice'])
const props=defineProps({request:Function,initial:String})
const items=ref([]), enabled=ref(false), ready=ref(false), busy=ref(false), error=ref('')
const selection=ref(props.initial||'incident'), name=ref(''), contact=ref(''), detail=ref('')
const estimate=ref(null), agreed=ref(false), result=ref(''), panel=ref(null)
const selected=computed(()=>items.value.find(s=>s.id===selection.value))
const draft=computed(()=>({service:selection.value,name:name.value.trim(),contact:contact.value.trim(),detail:detail.value.trim()}))
const results={
 received:['询价已提交','官网已接收。工程师会通过你留下的联系方式核对范围和费用。'],
 recorded:['询价已登记，通知转发异常','官网已保存，无需重复提交。紧急情况请通过官网客服核对。'],
 unknown:['提交结果待核对','未获得明确的官网回执。请先向官网客服确认，再决定是否重试。'],
 limited:['官网提交次数已达上限','请稍后再试，或联系官网客服。'],
 rejected:['官网暂未受理','请核对联系方式及问题描述，或联系官网客服。']
}
async function load(){
 try{
  const res=await props.request('expert')
  items.value=res.items;enabled.value=res.enabled;ready.value=true;error.value=''
  if(!selected.value)selection.value='incident'
 }catch(e){error.value=e.message}
}
onMounted(load)
function reset(clear=false){
 if(busy.value)return
 if(clear){contact.value='';name.value='';detail.value=''}
 estimate.value=null;agreed.value=false;result.value='';error.value=''
}
async function choose(id){
 reset(!!result.value&&['received','recorded'].includes(result.value))
 selection.value=id
 await nextTick()
 if(window.innerWidth<=880) panel.value?.scrollIntoView({block:'start'})
}
async function preview(){
 if(busy.value||!enabled.value)return
 error.value='';busy.value=true
 try{estimate.value=await props.request('expert/preview','POST',draft.value);agreed.value=false}
 catch(e){error.value=e.message}
 finally{busy.value=false}
}
async function submit(){
 if(busy.value||!agreed.value||!estimate.value)return
 busy.value=true;error.value=''
 try{
  const r=await props.request('expert/confirm','POST',{ticket:estimate.value.ticket,draft:draft.value,consent:true})
  result.value=results[r.state]?r.state:'unknown'
  if(['received','recorded'].includes(result.value)){name.value='';detail.value='';contact.value=''}
 }catch(e){
  if([403,409,422,429].includes(e.status))error.value=e.message
  else result.value='unknown'
 }finally{busy.value=false;estimate.value=null;agreed.value=false}
}
</script>
<template>
<div class="assistance">
 <div class="heading"><div><h1>专家运维服务</h1><span>晋元网络 · 人工服务独立报价，确认方案后再安排实施</span></div>
 <a href="https://www.jyops.cn/products/aibotops.html#expert" target="_blank" rel="noopener noreferrer">查看官网服务 ↗</a></div>
 <p v-if="!ready">{{error||'正在加载服务清单…'}} <button v-if="error" @click="load">重新加载</button></p>
 <div v-else class="columns">
  <section class="list"><h2>选择服务</h2>
   <button v-for="(s,i) in items" class="type" :aria-pressed="s.id===selection" :disabled="busy||!!estimate" :key="s.id" @click="choose(s.id)">
    <span class="index">{{String(i+1).padStart(2,'0')}}</span>
    <span class="topic"><b>{{s.title}}</b><small>{{s.desc}}</small></span>
    <span class="cost">{{s.billing}}</span>
   </button>
  </section>
  <section ref="panel" class="panel">
   <h2>{{selected?.title}} <span>{{selected?.billing}}</span></h2>
   <p v-if="!enabled">此部署已关闭在线询价。需要人工服务时，可自行联系官网客服。</p>
   <template v-else-if="result">
    <div class="receipt" role="status"><b>{{results[result][0]}}</b><p>{{results[result][1]}}</p></div>
    <button @click="reset(['received','recorded'].includes(result))">{{['received','recorded'].includes(result)?'填写新询价':'返回表单'}}</button>
   </template>
   <form v-else-if="estimate" @submit.prevent="submit">
    <h3>核对发送内容</h3>
    <dl><dt>称呼</dt><dd>{{estimate.preview.name||'未填写'}}</dd>
    <dt>联系方式</dt><dd>{{estimate.preview.contact}}</dd>
    <dt>询价内容</dt><dd>{{estimate.preview.message}}</dd>
    <dt>来源页面</dt><dd>{{estimate.preview.page}}</dd></dl>
    <p>接收方为晋元网络官网（www.jyops.cn），官网保存咨询记录和请求来源 IP，并向飞书客服转发。预览 5 分钟有效。</p>
    <button type="button" @click="$emit('notice','terms')">用户协议</button> <button type="button" @click="$emit('notice','privacy')">隐私说明</button>
    <label class="agree"><input type="checkbox" v-model="agreed" :disabled="busy">我已阅读用户协议与隐私说明，同意发送以上信息，用于回复本次询价</label>
    <footer><button type="button" :disabled="busy" @click="reset()">返回修改</button><button class="primary" :disabled="!agreed||busy">{{busy?'正在提交…':'确认提交询价'}}</button></footer>
   </form>
   <form v-else @submit.prevent="preview" autocomplete="off">
    <label>称呼（可选）<input v-model="name" maxlength="32" placeholder="如何称呼你"></label>
    <label>联系方式<input v-model="contact" required minlength="3" maxlength="80" placeholder="微信、电话或邮箱"></label>
    <label>问题描述<textarea v-model="detail" rows="5" required minlength="5" maxlength="600" placeholder="描述故障现象、影响范围、发生时间和期望处理时间"></textarea></label>
    <small>请勿填写密码、密钥、IP 地址、客户资料或原始日志。</small>
    <p v-if="error" role="alert">{{error}}</p>
    <footer><button class="primary" :disabled="busy||draft.contact.length<3||draft.detail.length<5">预览询价</button><small>当前仅在本机预览</small></footer>
   </form>
   <div class="scope">询价不会产生费用，也不会建立远程连接。仅在确认提交时联系官网，不自动附带资产、监控数据或故障日志。</div>
  </section>
 </div>
</div>
</template>
<style scoped>
.heading a{font-weight:600;color:#165bbb;text-decoration:none}
.columns{display:grid;grid-template-columns:1.17fr 1fr;gap:20px;align-items:start}
.list{padding:20px 12px 12px}.list h2{margin:0 10px 12px}
.type{display:grid;width:100%;align-items:center;grid-template-columns:32px 1fr auto;gap:10px;text-align:left;padding:12px;border-color:transparent}
.type+.type{margin-top:2px}.type:hover{background:#f5f8fc}.type[aria-pressed=true]{background:#f0f6ff;border-color:#abcafa;opacity:1}
.topic b{display:block;color:#10274a;font-size:15px}.topic small{display:block;margin-top:2px}
.index{font:600 13px monospace;color:#5681b5}.cost,.panel h2 span{font-size:12px;color:#145ab2;white-space:nowrap}
.panel h2 span{margin-left:6px;font-weight:400}
.panel{scroll-margin:12px}.panel form{padding:0;margin:0;border:none}.panel label{display:block;color:#263f63;margin-top:16px}
.panel input,.panel textarea{margin:5px 0 0;padding:9px 11px;background:#fbfdff}
textarea{display:block;resize:vertical;color:inherit;font:inherit;width:100%;border:1px solid #d6e1ee;border-radius:7px}
.scope,.panel p{color:#536987;font-size:13px}.scope{border-top:1px solid #e1eaf5;padding-top:15px;margin-top:22px}
.panel .agree{display:flex;gap:8px;align-items:flex-start}.agree input{width:auto}
dt{color:#536987;font-size:13px}dd{margin:2px 0 10px;white-space:pre-wrap}dl,.receipt{background:#f5f8fd;padding:15px;border-radius:9px;margin:15px 0}
@media(max-width:880px){.columns{grid-template-columns:minmax(0,1fr);gap:0}.list{margin-bottom:0}.type{grid-template-columns:1fr auto;padding:9px}.index{display:none}.topic small{font-size:12px}.type[aria-pressed=false]:disabled{display:none}.cost{white-space:normal;max-width:88px}}
</style>
