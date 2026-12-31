<script setup>
import {ref,onMounted,onUnmounted} from 'vue'
const props=defineProps({request:Function,stamp:Function})
const kind=ref(''),state=ref(''),pages=ref([0]),data=ref({channels:[],items:[],before:0})
const error=ref(''),message=ref(''),busy=ref(false),loading=ref(false)
const names={feishu:'飞书',wecom:'企业微信',dingtalk:'钉钉'}
const states={queued:'待发送',sending:'发送中',retry:'等待重试',failed:'投递失败',sent:'渠道已接受',obsolete:'已失效'}
const modes={off:'未配置',ready:'已配置',invalid:'配置有误'}
let seq=0,timer
async function load(next=pages.value){
 const id=++seq
 loading.value=true
 try{
  const result=await props.request('deliveries?'+new URLSearchParams({kind:kind.value,status:state.value,before:next.at(-1)}))
  if(id===seq){data.value=result;pages.value=next;error.value=''}
 }catch(e){if(id===seq)error.value=e.message}
 finally{if(id===seq)loading.value=false}
}
async function send(row,test){
 if(busy.value)return
 const prompt=test?'向'+names[row.kind]+'配置的群发送一条真实测试消息？':'补发「'+row.name+' · '+row.state+'」到'+names[row.kind]+'？若上次回执丢失，群里可能收到重复消息。'
 if(!confirm(prompt))return
 busy.value=true;message.value=''
 try{
  await props.request('deliveries/'+(test?'test/'+row.kind:row.id+'/resend'),'POST',test?{}:{attempts:row.attempts})
  kind.value=row.kind;state.value=''
  message.value=names[row.kind]+'已加入投递队列，请查看下方回执。'
  await load([0])
 }catch(e){message.value=e.message}
 finally{busy.value=false}
}
onMounted(()=>{load();timer=setInterval(()=>{if(!busy.value&&!loading.value&&pages.value.length===1)load()},5000)})
onUnmounted(()=>{++seq;clearInterval(timer)})
</script>
<template>
<div class="heading"><div><h1>告警通知</h1><span>主机异常、异常类型变化和恢复时，分别通知已配置的群。</span></div>
<button :disabled="loading" @click="load()">刷新记录</button></div>
<p v-if="error" role="alert">{{error}}</p>
<div class="grid channels">
<section v-for="c in data.channels" :key="c.kind">
 <strong :class="c.status">{{modes[c.status]}}</strong><h2>{{c.name}}</h2>
 <small>群机器人 · {{c.signed?'已设置加签':'Webhook'}}</small>
 <footer><button @click="send(c,true)" :disabled="busy||c.status!=='ready'">发送测试</button>
 <button @click="kind=c.kind;state='';load([0])">查看记录</button></footer>
</section>
</div>
<details class="setup"><summary>配置群机器人</summary>
<p>在部署目录的 .env 文件里填写机器人 Webhook 地址，每个渠道支持一个群。重新执行原启动命令使配置生效。不要将密钥、地址或截图公开。</p>
<ul><li>飞书　CE_FEISHU，可选加签 CE_FEISHU_SECRET</li><li>企业微信　CE_WECOM</li><li>钉钉　CE_DINGTALK，可选加签 CE_DINGTALK_SECRET</li></ul>
<p>若群机器人要求消息包含关键词，请允许 AibotOps。已配置表示地址格式通过，发送测试后请在群内核对。</p>
</details>
<p v-if="message" role="status">{{message}}</p>
<section>
<h2>投递记录</h2>
<small>首页每 5 秒刷新 · 渠道接受消息不代表成员已读。网络异常或渠道拒绝后最多自动重试 3 次。</small>
<div class="filters">
<select v-model="kind" aria-label="通知渠道" @change="load([0])"><option value="">全部渠道</option><option v-for="(v,k) in names" :key="k" :value="k">{{v}}</option></select>
<select v-model="state" aria-label="投递状态" @change="load([0])"><option value="">全部状态</option><option v-for="(v,k) in states" :key="k" :value="k">{{v}}</option></select>
</div>
<p v-if="!data.items.length&&!loading&&!error">当前筛选下没有投递记录。</p>
<div v-for="r in data.items" :key="r.id" class="record">
<div><b>{{r.name}}</b><br><small>{{r.state}}</small></div>
<div>{{names[r.kind]}}<br><small>尝试 {{r.attempts}} 次</small></div>
<div><b :class="r.status">{{states[r.status]}}</b><br><small>{{r.error||'更新于 '+stamp(r.updated)}}</small></div>
<div><small>{{r.due&&r.status==='retry'?'下次重试':'创建时间'}}<br>{{stamp(r.status==='retry'?r.due:r.created)}}</small></div>
<button v-if="r.can_resend" @click="send(r,false)" :disabled="busy">补发</button>
</div>
<footer><small>第 {{pages.length}} 页</small><button :disabled="loading||pages.length===1" @click="load(pages.slice(0,-1))">上一页</button>
<button :disabled="loading||!data.before" @click="load([...pages,data.before])">下一页</button></footer>
</section>
</template>
<style scoped>
.channels section{margin-bottom:10px}.channels h2{font-size:19px}
.ready,.sent{color:#00735b}.off,.obsolete{color:#66768a}.failed,.invalid{color:#b33725}.retry{color:#995808}
.setup{padding:9px 0;color:#475f7c;overflow-wrap:anywhere}
.filters{display:flex;flex-wrap:wrap;gap:10px;margin:18px 0}
select{font:inherit;border:1px solid #d2e0f2;border-radius:7px;padding:7px 12px;color:#254b79;background:white}
.record{display:grid;grid-template-columns:1.3fr 1fr 2fr 1.4fr 70px;align-items:center;gap:12px;border-top:1px solid #e4ebf4;padding:15px 0}
footer small{margin-right:auto}
@media(max-width:750px){.record{grid-template-columns:1fr 1fr}.channels{gap:0}.record button{justify-self:start}}
</style>
