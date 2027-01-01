<script setup>
import {ref,onMounted,onUnmounted} from 'vue'
const props=defineProps({request:Function,hosts:Array})
defineEmits(['locate','expert'])
const review=ref(null),note=ref('')
const filter=ref('全部'),pending=ref(false),data=ref(null),draft=ref(null),msg=ref(''),error=ref(''),saving=ref(false)
const revision=ref(0),q=ref(''),query=ref('')
const stamp=t=>t?new Date(t*1000).toLocaleString('zh-CN',{hour12:false}):'暂无'
let timer,seq=0
function edit(){
 const p=data.value.policy
 revision.value=data.value.revision
 draft.value={...p,paths:p.paths.join('\n'),networks:p.networks.join('\n')}
}
async function reload(reset=false){
 const id=++seq
 try{
  const result=await props.request('security?'+new URLSearchParams({category:filter.value,pending:pending.value,q:query.value}))
  if(id!==seq)return
  data.value=result
  if(!draft.value||reset===true)edit()
 }catch(e){if(id===seq)error.value=e.message}
}
async function resolve(r){
 error.value=''
 try{await props.request('security/events/'+r.id+'/resolve','POST',{total:r.total,note:note.value});review.value=null;note.value='';await reload()}catch(e){error.value=e.message;await reload()}
}
const lines=s=>s.split('\n').map(x=>x.trim()).filter(Boolean)
async function save(back=false){
 const d=draft.value
 const policy={...d,paths:lines(d.paths),networks:lines(d.networks)}
 if(back){
  if(!confirm('将丢弃未保存的编辑并恢复上一版策略，网关会立即按'+(data.value.previous.mode==='block'?'拦截':'观察')+'模式运行。确认回退？'))return
 }else if(d.mode==='block'&&!confirm('保存后会在接入此网关的站点拦截命中规则的请求，是否继续？'))return
 saving.value=true;msg.value='';error.value=''
 try{
  const body={revision:revision.value}
  if(!back)body.policy=policy
  const result=await props.request('security/'+(back?'rollback':'policy'),'POST',body)
  msg.value=result.revision===revision.value?'策略未变化':(back?'已回退至上一版内容':'策略已保存')+' · v'+result.revision
  await reload(true)
 }catch(e){error.value=e.message;await reload()}finally{saving.value=false}
}
onMounted(()=>{reload();timer=setInterval(()=>{if(!saving.value)reload()},10000)})
onUnmounted(()=>clearInterval(timer))
</script>
<template>
<p role="alert" v-if="error">{{error}}</p>
<template v-if="data&&draft">
<div class="heading"><div><h1>安全中心</h1><span>{{data.pending}} 条待处理 · 最近 100 条事件 · 每 10 秒刷新</span></div><button @click="reload">刷新事件</button></div>
<section>
<div class="filters"><select aria-label="事件类型" v-model="filter" @change="reload"><option v-for="n in ['全部','登录','终端','监控','WAF']" :key="n">{{n}}</option></select>
<label><input type="checkbox" v-model="pending" @change="reload">只看待处理</label>
<input type="search" maxlength="80" placeholder="搜索来源、原因或备注" aria-label="搜索来源或原因及备注" v-model="q" @keydown.enter="query=q.trim();reload()">
<button @click="query=q.trim();reload()">查询</button><button @click="q=query='';pending=false;filter='全部';reload()">重置</button></div>
<p v-if="!data.events.length">当前筛选下暂无安全事件</p>
<div class="incident" v-for="r in data.events" :key="r.id">
 <small>{{new Date(r.last*1000).toLocaleString('zh-CN',{hour12:false})}}</small><b>{{r.category}}</b><div>{{r.reason}} · {{r.total}} 次<br><small>{{r.src}}</small></div>
 <span>{{r.action}} <button v-if="!r.resolved" @click="$emit('expert','security')">申请专家协助</button></span><button v-if="!r.resolved" @click="review=r;note=''">确认处理</button><span v-else :title="stamp(r.resolved)">已处理</span>
 <div class="wide" v-if="r.host_id&&hosts.some(h=>h.id===r.host_id)"><button @click="$emit('locate',r.host_id)">查看主机</button>　<small>当前状态 · {{hosts.find(h=>h.id===r.host_id).stale?'数据过期':hosts.find(h=>h.id===r.host_id).state}}</small></div>
 <small class="wide" v-if="r.note">{{stamp(r.resolved)}}　{{r.note}}</small>
 <div class="wide review" v-if="review?.id===r.id&&!r.resolved">
  <label>处理备注（选填，请勿填写凭据或个人信息）<textarea rows="2" maxlength="240" v-model.trim="note"></textarea></label>
  <p v-if="review.total!==r.total" class="bad">命中次数已变化，请重新核对后再次点击「确认处理」。</p>
  <button class="primary" :disabled="review.total!==r.total" @click="resolve(review)">提交确认</button> <button @click="review=null;note=''">取消</button>
 </div>
</div>
</section>
<form @submit.prevent="save()">
<strong :class="{bad:!data.connected}">{{data.connected?'策略服务在线':'策略服务未连接'}}</strong>
<h2>WAF 规则 · v{{data.revision}}</h2>
<small>最近心跳 {{stamp(data.heartbeat)}}　·　上次变更 {{stamp(data.changed)}}</small>
<p v-if="revision!==data.revision" class="bad">策略已变更，当前草稿基于 v{{revision}}。请核对后点击「撤销编辑」载入最新策略。</p>
<p>当前策略为{{data.policy.mode==='block'?'拦截':'观察'}}。仅作用于接入的 Nginx 网关，管理端不受这些规则影响。</p>
<div class="filters"><label>执行方式 <select v-model="draft.mode"><option value="monitor">观察并记录</option><option value="block">拦截并记录</option></select></label>
<label><input type="checkbox" v-model="draft.sensitive">保护敏感文件</label>
<label>每个来源每分钟最多 <input type="number" required min="0" max="50000" v-model.number="draft.per_minute"> 次，0 表示不限</label></div>
<div class="grid"><label>限制来源 · 每行一个 IP 或 CIDR<textarea rows="4" v-model="draft.networks" placeholder="192.0.2.10"></textarea></label>
<label>限制路径 · 按目录前缀匹配，每行一项<textarea rows="4" v-model="draft.paths" placeholder="/example-private"></textarea></label></div>
<p>来源按网关看到的对端地址判断。上游有代理或地址转换时，请先观察来源，避免误拦。事件只保留规则、来源、次数和时间。</p>
<div class="filters"><button class="primary" :disabled="saving||revision!==data.revision">保存策略</button><button type="button" :disabled="saving" @click="edit();msg=error=''">撤销编辑</button><span role="status">{{msg}}</span></div>
<details v-if="data.previous">
<summary>查看上一版策略</summary>
<p>{{data.previous.mode==='block'?'拦截':'观察'}} · 敏感文件保护{{data.previous.sensitive?'开启':'关闭'}} · 每分钟{{data.previous.per_minute?data.previous.per_minute+' 次':'不限'}}</p>
<p>限制来源　{{data.previous.networks.join('、')||'无'}}<br>限制路径　{{data.previous.paths.join('、')||'无'}}</p>
<button type="button" :disabled="saving||revision!==data.revision" @click="save(true)">回退策略</button>
</details>
</form>
</template>
</template>
<style scoped>
.filters{display:flex;align-items:center;flex-wrap:wrap;gap:18px;margin:12px 0 20px}
.incident{display:grid;grid-template-columns:1.4fr .6fr 2fr 1fr 100px;gap:10px;align-items:center;border-top:1px solid #e5ebf4;padding:12px 0}
input{display:inline-block;width:auto;max-width:100%;vertical-align:middle}
details{padding:14px;background:#f4f8fe;border-radius:8px}
select,textarea{border:1px solid #cbd8ed;border-radius:6px;background:white;color:#112d50;padding:9px;font:inherit}
textarea{display:block;width:100%;resize:vertical;margin:6px 0}p{color:#536987;font-size:13px}
@media(max-width:720px){.incident{grid-template-columns:1fr 1fr}.incident div{grid-column:1/-1}.grid{grid-template-columns:1fr}.filters{gap:10px}}
.wide{grid-column:1/-1}.review{padding:12px;background:#f5f8fd}
</style>
