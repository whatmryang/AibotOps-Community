<script setup>
import {ref,onMounted,onUnmounted} from 'vue'
const props=defineProps({request:Function})
const filter=ref('全部'),pending=ref(false),data=ref(null),draft=ref(null),msg=ref(''),error=ref(''),saving=ref(false)
let timer
function edit(){
 const p=data.value.policy
 draft.value={...p,paths:p.paths.join('\n'),networks:p.networks.join('\n')}
}
async function reload(){
 try{
  data.value=await props.request('security?category='+encodeURIComponent(filter.value)+'&pending='+pending.value)
  if(!draft.value)edit()
  error.value=''
 }catch(e){error.value=e.message}
}
async function resolve(id){
 try{await props.request('security/events/'+id+'/resolve','POST');await reload()}catch(e){error.value=e.message}
}
const lines=s=>s.split('\n').map(x=>x.trim()).filter(Boolean)
async function save(){
 const d=draft.value
 if(d.mode==='block'&&!confirm('保存后会在接入此网关的站点拦截命中规则的请求，是否继续？'))return
 saving.value=true;msg.value=''
 try{
  await props.request('security/policy','POST',{...d,paths:lines(d.paths),networks:lines(d.networks)})
  await reload();edit();msg.value='策略已保存'
 }catch(e){error.value=e.message+'，请核对来源地址、CIDR 和路径前缀'}finally{saving.value=false}
}
onMounted(()=>{reload();timer=setInterval(reload,10000)})
onUnmounted(()=>clearInterval(timer))
</script>
<template>
<p role="alert" v-if="error">{{error}}</p>
<template v-if="data&&draft">
<div class="heading"><div><h1>安全中心</h1><span>{{data.pending}} 条待处理 · 最近 100 条事件 · 每 10 秒刷新</span></div><button @click="reload">刷新事件</button></div>
<section>
<div class="filters"><select aria-label="事件类型" v-model="filter" @change="reload"><option v-for="n in ['全部','登录','终端','监控','WAF']" :key="n">{{n}}</option></select>
<label><input type="checkbox" v-model="pending" @change="reload">只看待处理</label></div>
<p v-if="!data.events.length">当前筛选下暂无安全事件</p>
<div class="incident" v-for="r in data.events" :key="r.id">
 <small>{{new Date(r.last*1000).toLocaleString('zh-CN',{hour12:false})}}</small><b>{{r.category}}</b><div>{{r.reason}} · {{r.total}} 次<br><small>{{r.src}}</small></div>
 <span>{{r.action}}</span><button v-if="!r.resolved" @click="resolve(r.id)">确认处理</button><span v-else>已处理</span>
</div>
</section>
<form @submit.prevent="save">
<strong :class="{bad:!data.connected}">{{data.connected?'策略服务在线':'策略服务未连接'}}</strong>
<h2>WAF 规则</h2>
<p>当前策略为{{data.policy.mode==='block'?'拦截':'观察'}}。仅作用于接入的 Nginx 网关，管理端不受这些规则影响。</p>
<div class="filters"><label>执行方式 <select v-model="draft.mode"><option value="monitor">观察并记录</option><option value="block">拦截并记录</option></select></label>
<label><input type="checkbox" v-model="draft.sensitive">保护敏感文件</label>
<label>每个来源每分钟最多 <input type="number" required min="0" max="50000" v-model.number="draft.per_minute"> 次，0 表示不限</label></div>
<div class="grid"><label>限制来源 · 每行一个 IP 或 CIDR<textarea rows="4" v-model="draft.networks" placeholder="192.0.2.10"></textarea></label>
<label>限制路径 · 按目录前缀匹配，每行一项<textarea rows="4" v-model="draft.paths" placeholder="/example-private"></textarea></label></div>
<p>来源按网关看到的对端地址判断。上游有代理或地址转换时，请先观察来源，避免误拦。事件只保留规则、来源、次数和时间。</p>
<div class="filters"><button class="primary" :disabled="saving">保存策略</button><button type="button" @click="edit">撤销编辑</button><span role="status">{{msg}}</span></div>
</form>
</template>
</template>
<style scoped>
.filters{display:flex;align-items:center;flex-wrap:wrap;gap:18px;margin:12px 0 20px}
.incident{display:grid;grid-template-columns:1.4fr .6fr 2fr 1fr 100px;gap:10px;align-items:center;border-top:1px solid #e5ebf4;padding:12px 0}
input{display:inline-block;width:auto;vertical-align:middle}
select,textarea{border:1px solid #cbd8ed;border-radius:6px;background:white;color:#112d50;padding:9px;font:inherit}
textarea{display:block;width:100%;resize:vertical;margin:6px 0}p{color:#536987;font-size:13px}
@media(max-width:720px){.incident{grid-template-columns:1fr 1fr}.incident div{grid-column:1/-1}.grid{grid-template-columns:1fr}.filters{gap:10px}}
</style>
