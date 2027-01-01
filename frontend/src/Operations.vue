<script setup>
import {ref,onMounted,computed} from 'vue'
const props=defineProps({request:Function,view:Object,stamp:Function})
const q=ref(''),query=ref(''),page=ref({items:[],before:0}),error=ref(''),loading=ref(false),history=ref([0])
const stats=computed(()=>{
 const hosts=props.view.hosts
 const current=hosts.filter(h=>h.ts&&!h.stale)
 const normal=current.filter(h=>h.state==='正常').length
 return [['已接入资产',hosts.length+' / '+props.view.limit],['检查正常',normal],['超限或采集失败',current.length-normal],['过期或未采集',hosts.length-current.length]]
})
async function load(stack=[0],term=q.value.trim()){
 if(loading.value)return
 loading.value=true
 try{
  const result=await props.request('audit?'+new URLSearchParams({q:term,before:stack.at(-1)}))
  page.value=result;history.value=stack;query.value=term;error.value=''
 }catch(e){error.value=e.message}finally{loading.value=false}
}
onMounted(()=>load())
</script>
<template>
<div class="heading"><div><h1>运行与审计</h1><span>社区版 v{{view.version}}　·　控制台启动于 {{stamp(view.started)}}</span></div>
<small>主机状态每 20 秒刷新</small></div>
<div class="stats"><section v-for="[title,value] in stats" :key="title"><span>{{title}}</span><b>{{value}}</b></section></div>
<section>
<h2>操作与告警记录</h2>
<span>保留最近 5,000 条记录，按时间倒序排列。终端仅记录连接与断开。</span>
<form class="search" @submit.prevent="load()">
<input v-model="q" type="search" maxlength="80" placeholder="按事件或对象搜索，例如磁盘超限、备份节点" aria-label="搜索审计记录">
<button class="primary" :disabled="loading">查询</button><button type="button" @click="q='';load()" :disabled="loading">重置</button>
</form>
<p v-if="error" role="alert">{{error}}</p>
<div class="event labels"><small>发生时间</small><small>事件</small><small>对象</small></div>
<div class="event" v-for="r in page.items" :key="r.id"><small>{{stamp(r.ts)}}</small><b>{{r.event}}</b><span>{{r.target}}</span></div>
<p v-if="!page.items.length&&!loading&&!error">暂无匹配记录</p>
<footer><small>第 {{history.length}} 页 · 本页 {{page.items.length}} 条{{query?' · '+query:''}}</small>
<button :disabled="loading||history.length===1" @click="load(history.slice(0,-1),query)">上一页</button>
<button :disabled="loading||!page.before" @click="load([...history,page.before],query)">下一页</button></footer>
</section>
</template>
<style scoped>
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-top:18px}
.stats section{margin:0;padding:16px 20px}.stats b{display:block;color:#175abe;font:600 26px/1.6 Arial}
.stats section:nth-child(2) b{color:#08765c}.stats section:nth-child(3) b{color:#ab4915}.stats section:last-child b{color:#536987}
.search{display:flex;align-items:center;gap:8px;border:0;padding:0;margin:12px 0}.search button{flex-shrink:0}
.labels{background:#f5f8fd}.event{padding:12px}.event b{font-weight:500}footer small{margin-right:auto}
@media(max-width:700px){.stats{grid-template-columns:1fr 1fr;gap:8px}.stats section{padding:12px}.labels{display:none}.event{padding:10px 0}}
</style>
