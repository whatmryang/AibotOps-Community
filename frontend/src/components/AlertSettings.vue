<script setup lang="ts">
import {computed,ref,onMounted,onActivated,onDeactivated,watch} from 'vue'
import {api} from '../api'
import {featEnabled} from '../features'
const demo=import.meta.env.MODE==='demo'
const rows=ref<any[]>([]),rules=ref<any[]>([]),editing=ref<any>(null),rule=ref<any>(),picked=ref<number[]>([])
const busy=ref(false),error=ref(''),note=ref(''),search=ref('')
const kinds:Record<string,string>={feishu:'飞书',wecom:'企业微信',dingtalk:'钉钉',raw:'通用 Webhook',email:'邮件',aliyun:'阿里云短信',tencent:'腾讯云短信'}
const supported=computed(()=>['feishu','wecom','dingtalk',...(featEnabled('advanced_channels')?['raw','email']:[]),...(featEnabled('sms_alert')?['aliyun','tencent']:[])])
const kind=(k:string)=>k==='email'?'email':['aliyun','tencent'].includes(k)?'sms':'webhook'
const provider=(c:any)=>c.kind==='email'?'email':c.msg_type
const matches=computed(()=>rows.value.filter(c=>[c.name,c.recipient?.name,c.recipient?.phone,c.recipient?.email,kinds[provider(c)]].join(' ').toLowerCase().includes(search.value.trim().toLowerCase())))
const ids=(s:string)=>(s||'').split(',').map(Number).filter(i=>i>0)
const receivers=(s:string)=>ids(s).map(i=>rows.value.find(c=>c.id===i)?.name||'渠道已移除').join('、')||'未设置'
const enabled=computed(()=>rows.value.filter(c=>c.enabled))
const type=computed(()=>kind(editing.value?.provider))
const blank=()=>({ak:'',sk:'',sign_name:'',template_code:'',sdk_app_id:'',param_key:'content',param_mode:'title'})
let seq=0,active=false
async function load(){
 const n=++seq
 error.value=''
 if(demo){
  rows.value=[{id:1,name:'一线值班群',kind:'webhook',msg_type:'feishu',enabled:true,recipient:{name:'值班运维',phone:'138 **** 0000',email:'ops@example.invalid'}},{id:2,name:'数据库组',kind:'webhook',msg_type:'wecom',enabled:true,recipient:{name:'数据库值班',email:'db@example.invalid'}}]
  rules.value=[{id:1,name:'磁盘空间不足',channels:'1',enabled:true},{id:2,name:'数据库连接异常',channels:'1,2',enabled:true}]
  return
 }
 try{
  const [a,b]=await Promise.all([api.get('/api/monitor/channels'),api.get('/api/monitor/rules')])
  if(n===seq){rows.value=a;rules.value=b}
 }catch{if(n===seq)error.value='无法读取渠道或告警规则，请刷新。'}
}
function clear(){editing.value=null;rule.value=null;error.value='';note.value=''}
function edit(c?:any){
 if(demo||busy.value)return
 clear()
 editing.value={id:c?.id,name:c?.name||'',enabled:c?.enabled??true,provider:c?provider(c):'feishu',target:'',secret:'',
   recipient:{name:'',phone:'',email:'',...c?.recipient},extra:{...blank(),...c?.extra}}
}
function bind(r:any){
 if(demo||busy.value)return
 clear();rule.value=r;picked.value=ids(r.channels).filter(i=>enabled.value.some(c=>c.id===i))
}
watch(()=>editing.value?.provider,(x,y)=>{
 const f=editing.value
 if(f&&x&&y&&x!==y){f.target='';f.secret='';f.extra=blank()}
})
async function perform(fn:()=>Promise<any>,text:string){
 if(demo||busy.value)return
 busy.value=true;error.value=note.value=''
 try{await fn();clear();note.value=text;await load()}
 catch(e:any){error.value=e.message||'操作失败，请刷新核对'}
 finally{busy.value=false}
}
function save(){
 const f=editing.value
 if(!f||!f.name.trim())return
 if(f.id && !f.enabled&&rows.value.find(c=>c.id===f.id)?.enabled&&!confirm('停用后，所有关联规则将停止通过该渠道通知。确定停用？'))return
 const data={kind:type.value,name:f.name.trim(),msg_type:f.provider==='email'?'wecom':f.provider,target:f.target.trim(),secret:f.secret,enabled:f.enabled,
   extra:{...(type.value==='sms'?f.extra:{}),recipient:f.recipient}}
 perform(()=>f.id?api.put('/api/monitor/channels/'+f.id,data):api.post('/api/monitor/channels',data),'已保存通知渠道。请核对下方规则的收件范围。')
}
function assign(){
 const r=rule.value
 if(!picked.value.length&&!confirm('清空后，此规则不会通过主渠道通知。确认继续？'))return
 perform(()=>api.put('/api/monitor/rules/'+r.id+'/recipients',{expected:r.channels||'',channel_ids:picked.value}),'已更新该规则的主通知渠道。')
}
function remove(c:any){if(confirm('删除「'+c.name+'」？已关联的渠道需要先解除绑定。'))perform(()=>api.del('/api/monitor/channels/'+c.id),'已删除渠道。')}
function test(c:any){
 if(!confirm('确认向「'+c.name+'」发送一条真实测试消息？'+(c.kind==='sms'?'短信可能计费。':'')))return
 perform(async()=>{const out=await api.post('/api/monitor/channels/'+c.id+'/test',{});if(!out.ok)throw Error('测试失败，请到通知诊断查看原因。')},'渠道已接受测试，请向收件人确认。')
}
function start(){if(!active){active=true;load()}}
onMounted(start);onActivated(start);onDeactivated(()=>{active=false;seq++;clear();rows.value=[];rules.value=[]})
</script>
<template>
<div class="notify">
 <p class="notice" v-if="demo">只读样例 · 可查看收件人和告警规则的关联，体验站不发送消息。</p>
 <section>
  <header><div><h3>通知人与联系方式</h3><p>每条记录对应一个通知渠道。群机器人向群里发送消息，联系信息仅供值班人员联络。</p></div>
   <div class="actions"><input v-model="search" aria-label="搜索通知人" placeholder="搜索通知人或渠道"><button v-if="!demo" class="primary" :disabled="busy" @click="edit()">添加通知人</button></div>
  </header>
  <p v-if="note" role="status">{{note}}</p>
  <p v-if="error" role="alert">{{error}} <button @click="load">刷新</button></p>
  <form v-if="editing&&!demo" @submit.prevent="save">
   <fieldset :disabled="busy">
   <label>渠道名称<input v-model.trim="editing.name" maxlength="64" required placeholder="如一线值班群"></label>
   <label>通知方式<select v-model="editing.provider" :disabled="!!editing.id"><option v-for="k in supported" :key="k" :value="k">{{kinds[k]}}</option></select></label>
   <label>通知人或团队<input v-model.trim="editing.recipient.name" maxlength="48" placeholder="联系人姓名或班组"></label>
   <label>联系电话<input v-model.trim="editing.recipient.phone" type="tel" maxlength="30"></label>
   <label>联系邮箱<input v-model.trim="editing.recipient.email" type="email" maxlength="160"></label>
   <label>{{type==='webhook'?'机器人 Webhook 地址':type==='sms'?'实际收件号码（逗号分隔）':'实际收件邮箱'}}
    <input v-model="editing.target" maxlength="512" :type="type==='webhook'?'password':type==='email'?'email':'text'" autocomplete="off" :required="!editing.id" :placeholder="editing.id?'留空保留原目标':type==='webhook'?'https://…':'请填写实际投递地址'"></label>
   <label v-if="['feishu','dingtalk'].includes(editing.provider)">加签密钥<input type="password" autocomplete="new-password" v-model="editing.secret" placeholder="更换地址时请重新填写"></label>
   <template v-if="type==='sms'">
    <label v-for="key in ['ak','sk','sign_name','template_code',...(editing.provider==='tencent'?['sdk_app_id']:['param_key'])]" :key="key">{{({ak:'AccessKey ID',sk:'AccessKey Secret',sign_name:'短信签名',template_code:'模板编号',sdk_app_id:'应用 ID',param_key:'参数名称'} as any)[key]}}
     <input :type="['ak','sk'].includes(key)?'password':'text'" autocomplete="off" v-model="editing.extra[key]" :required="!editing.id||!['ak','sk'].includes(key)" :placeholder="editing.id&&['ak','sk'].includes(key)?'留空保留原凭据':''"></label>
   </template>
   <label class="check"><input type="checkbox" v-model="editing.enabled">启用渠道</label>
   </fieldset>
   <div class="actions"><button class="primary" :disabled="busy">保存渠道</button><button type="button" @click="clear" :disabled="busy">取消</button></div>
  </form>
  <article v-for="c in matches" :key="c.id">
   <div><strong>{{c.name}}</strong><p>{{kinds[provider(c)]}} · {{c.enabled?'启用':'已停用'}}</p></div>
   <div><strong>{{c.recipient?.name||'未填联系人'}}</strong><p>{{[c.recipient?.phone,c.recipient?.email].filter(Boolean).join(' · ')||'未填联系方式'}}</p></div>
   <div class="actions" v-if="!demo&&!editing&&!rule"><button :disabled="busy" @click="edit(c)">编辑</button><button :disabled="busy||!c.enabled" @click="test(c)">测试</button><button :disabled="busy" @click="remove(c)">删除</button></div>
  </article>
  <p class="empty" v-if="!matches.length">{{search?'没有匹配的通知人':'还没有通知渠道，先添加通知人，再关联告警规则。'}}</p>
 </section>
 <section>
  <h3>告警规则与收件范围</h3>
  <p>选择触发告警时使用的主渠道。阈值、静默和升级通知在监控中心管理。</p>
  <p v-if="!rules.length" class="empty">请先在监控中心创建告警规则。</p>
  <template v-for="r in rules" :key="r.id">
   <article><strong>{{r.name}} {{r.enabled?'':'（停用）'}}</strong><div>{{receivers(r.channels)}}<p v-if="r.escalate_channels">升级通知 · {{receivers(r.escalate_channels)}}</p></div>
    <button v-if="!demo&&!rule&&!editing" @click="bind(r)" :disabled="busy||!rows.length">设置收件人</button></article>
   <form v-if="rule?.id===r.id&&!demo" @submit.prevent="assign">
    <p>仅启用的渠道可以接收通知。保存后会移除已停用的主渠道。</p>
    <div class="actions"><label class="check" v-for="c in enabled" :key="c.id"><input type="checkbox" v-model="picked" :value="c.id">{{c.name}} · {{c.recipient?.name||kinds[provider(c)]}}</label></div>
    <div class="actions"><button class="primary" :disabled="busy">保存收件范围</button><button type="button" @click="clear" :disabled="busy">取消</button></div>
   </form>
  </template>
 </section>
</div>
</template>
<style scoped>
.notify{line-height:1.6;font-size:14px;color:var(--text);overflow-wrap:anywhere}
section{background:var(--panel,#fff);border:1px solid var(--border);border-radius:12px;padding:22px;margin:14px 0}
h3{font-size:17px;margin:0 0 4px}p{color:#546881;margin:4px 0 12px}
header,.actions,.check{display:flex;align-items:center;gap:9px;flex-wrap:wrap}header{justify-content:space-between;gap:12px;margin-bottom:14px}
input:not([type=checkbox]),select,button{box-sizing:border-box;background:var(--panel,#fff);font-size:14px;color:inherit;border:1px solid #cddbea;border-radius:7px;padding:8px 11px;max-width:100%}
button{cursor:pointer;color:#194576}button:hover{border-color:#4374cd}button:disabled{opacity:.55;cursor:default}
.primary{background:#175cce;border-color:#175cce;color:white}
article{display:grid;grid-template-columns:minmax(130px,1fr) minmax(160px,1.6fr) auto;align-items:center;gap:12px;padding:15px 0;border-top:1px solid var(--border)}
article p{margin:2px 0 0;font-size:13px}
form,.notice,.empty,p[role]{background:#f3f7fc;padding:16px;border-radius:10px;margin:12px 0}
fieldset{margin:0;padding:0;border:0;min-width:0;display:grid;grid-template-columns:repeat(auto-fit,minmax(min(210px,100%),1fr));gap:14px}
label:not(.check){display:grid;gap:5px;min-width:0}form .actions{margin-top:12px}
p[role=alert]{background:#fff0ea;color:#a1371c}p[role=status]{background:#edfaf4;color:#086041}
@media(max-width:760px){section{padding:15px}article{grid-template-columns:1fr;gap:7px}article>button{justify-self:start}.actions{min-width:0}}
</style>
