<template>
  <section class="card delivery" aria-label="通知投递记录">
    <header><div><h3>通知投递</h3><p>只统计已留痕的通知，保留 30 天。渠道接受后，仍需在收件端确认是否已读。</p></div>
      <button :disabled="busy || acting" @click="load()">刷新记录</button>
    </header>
    <div class="counters">
      <button v-for="x in counters" :key="x.key" :class="x.key" :aria-pressed="status===x.key"
              @click="status=x.key;load()" :disabled="acting">
        <span>{{x.name}}</span><strong>{{data ? x.value : '—'}}</strong>
      </button>
    </div>
    <div v-if="channel" class="channel-filter">
      <span>已筛选渠道　{{notificationText(channel.name)}} · #{{channel.id}}</span>
      <button type="button" class="clear-channel" :disabled="acting" @click="channel=undefined;source='';load()">清除渠道</button>
    </div>
    <form @submit.prevent="load()">
      <input v-model.trim="query" placeholder="搜索标题、渠道或 alert#编号" maxlength="120" type="search" aria-label="搜索投递记录" @input="searchSoon">
      <select v-model="source" aria-label="通知来源" @change="load()">
        <option value="">全部来源</option>
        <option v-for="x in sources" :value="x" :key="x">{{name(x)}}</option>
      </select>
      <select v-model="hours" aria-label="投递范围" @change="source='';load()">
        <option value="24">近 24 小时</option><option value="168">近 7 天</option><option value="720">近 30 天</option>
      </select>
      <button type="button" @click="reset">重置</button>
    </form>
    <div class="notice" role="status" v-if="notice">{{notice}}</div>
    <div class="blank" v-if="err" role="alert">投递记录加载失败，当前无法判断投递情况。<button @click="load()">重试</button></div>
    <div class="blank" v-else-if="busy" role="status">正在读取投递记录…</div>
    <template v-else-if="data">
      <div class="blank" v-if="!data.items.length">当前筛选范围内没有投递记录。</div>
      <article v-for="r in data.items" :key="r.id">
        <div class="subject">
          <small>{{name(r.source)}}　{{r.ref}}　·　{{time(r.created_at)}}</small>
          <b>{{notificationText(r.title) || '未命名通知'}}</b>
        </div>
        <div><b>{{notificationText(r.channel_name) || '渠道已移除'}}</b><small>{{kinds[r.kind] || r.kind}}</small></div>
        <div>
          <span class="pill" :class="r.status">{{states[r.status] || r.status}}</span>
          <small v-if="r.next_retry_at">下次重试 {{time(r.next_retry_at)}}</small>
          <small v-else-if="r.sent_at">接受时间 {{time(r.sent_at)}}</small>
          <small v-if="r.retry_count">已重试 {{r.retry_count}} 次</small>
          <div class="reason" v-if="r.error">{{notificationText(r.error)}}</div>
        </div>
        <div class="actions" v-if="can('monitor_manage')">
          <small v-if="r.resend_blocked" class="blocked">{{notificationText(r.resend_blocked)}}</small>
          <button v-else-if="r.status==='failed'" :disabled="acting" @click="act(r,false)">补发</button>
          <button v-if="r.status!=='retrying'" :disabled="acting" @click="act(r,true)">删除</button>
        </div>
      </article>
      <footer>
        <small>共 {{data.total}} 条 · 第 {{data.page}} / {{pages}} 页</small>
        <button :disabled="acting || data.page<=1" @click="load(data.page-1,false,true)">上一页</button>
        <button :disabled="acting || data.page>=pages" @click="load(data.page+1,false,true)">下一页</button>
      </footer>
    </template>
    <p>北京时间 · 首次失败后依次间隔 1、5、15 分钟重试。自动重试结束后可手动补发。翻页时不插入新记录，点刷新可查看最新投递。</p>
  </section>
</template>
<script setup lang="ts">
import {ref,computed,onMounted,onActivated,onDeactivated,onBeforeUnmount} from 'vue'
import {api} from '../api'
import {can} from '../auth'
import {notificationText} from '../notificationText'
const props=defineProps<{initialChannel?:{id:number,name:string,hours:number}}>()
const channel=ref(props.initialChannel)
const names:Record<string,string>={alert:'监控告警',escalation:'告警升级',service:'服务拨测',logwatch:'日志监控',baseline:'智能基线',duty_reminder:'值班提醒',backup:'配置备份',incident:'事件分析',report:'运维报表',biz_alert:'业务告警',sec:'安全中心'}
const kinds:Record<string,string>={sms:'短信',email:'邮件',webhook:'Webhook'}
const states:Record<string,string>={ok:'渠道已接受',sent_retry:'补发已接受',retrying:'重试中',failed:'投递失败'}
const name=(s:string)=>names[s] || s || '其他'
const time=(s:string)=>s?new Date(/(Z|[+-]\d\d:\d\d)$/.test(s)?s:s+'Z').toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false}):'—'
type Row={id:number,title:string,source:string,ref:string,channel_name:string,kind:string,error:string,status:string,created_at:string,sent_at:string,next_retry_at:string,retry_count:number,resend_blocked?:string}
type Result={page:number,items:Row[],anchor:number,total:number,sources:string[],counts:Record<string,number>}
const data=ref<Result|null>(null),sources=ref<string[]>([])
const query=ref(''),source=ref(''),hours=ref(String(channel.value?.hours ?? 168)),status=ref(''),notice=ref('')
const acting=ref(false),busy=ref(false),err=ref(false)
const pages=computed(()=>Math.max(1,Math.ceil((data.value?.total || 0)/20)))
const counters=computed(()=>{
 const c=data.value?.counts || {}
 return [{key:'',name:'全部投递',value:Object.values(c).reduce((a,b)=>a+b,0)},
   {key:'failed',name:'投递失败',value:c.failed||0},{key:'retrying',name:'重试中',value:c.retrying||0},
   {key:'ok',name:'渠道已接受',value:(c.ok||0)+(c.sent_retry||0)}]
})
let seq=0,timer:number|undefined,active=true
function pause(){active=false;seq++;window.clearTimeout(timer)}
async function load(page=1,keepNotice=false,paging=false){
 window.clearTimeout(timer)
 if(!active)return
 const key=++seq
 const qs=new URLSearchParams({page:String(page),limit:'20',hours:hours.value,source:source.value,search:query.value,status:status.value})
 if(channel.value)qs.set('channel_id',String(channel.value.id))
 if(data.value && (paging || keepNotice))qs.set('anchor',String(data.value.anchor))
 busy.value=true;err.value=false
 if(!keepNotice)notice.value=''
 try{
   const res:Result=await api.get('/api/monitor/notify-logs?'+qs)
   if(!res || !Array.isArray(res.items) || !res.counts || !Array.isArray(res.sources))throw Error()
   if(key!==seq)return
   data.value=res
   sources.value=source.value && !res.sources.includes(source.value)?[source.value,...res.sources]:res.sources
 }catch{if(key===seq){err.value=true;data.value=null}}
 finally{if(key===seq)busy.value=false}
}
function searchSoon(){window.clearTimeout(timer);seq++;busy.value=true;timer=window.setTimeout(()=>load(),300)}
function reset(){channel.value=undefined;status.value='';query.value='';source.value='';hours.value='168';load()}
async function act(r:Row,remove:boolean){
 if(acting.value || (!remove && r.resend_blocked) || !confirm((remove?'删除该条投递记录？操作不可撤销。':'将通过当前渠道实际补发一次。确认继续？')+'\n'+notificationText(r.channel_name)+' · '+notificationText(r.title)))return
 acting.value=true
 const path='/api/monitor/notify-logs/'+r.id
 try{
   if(remove)await api.del(path)
   else await api.post(path+'/resend',{})
   notice.value=remove?'投递记录已删除。':'渠道已接受补发请求。'
 }catch(e:any){notice.value=notificationText(e.message)||'操作结果未确认，请刷新后查看。'}
 finally{acting.value=false;await load(data.value?.page||1,true)}
}
onMounted(()=>load())
onDeactivated(pause)
onBeforeUnmount(pause)
onActivated(()=>{if(!active){active=true;load()}})
</script>
<style scoped>
.delivery{--bad:#cf4251;--good:#087c69;--retry:#ae660e;padding:22px;min-width:0;overflow-wrap:anywhere}
header,form,footer,.actions{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
header{justify-content:space-between}
h3{font-size:17px;margin:0}
small,p{display:block;color:var(--text-dim);font-size:12px;line-height:1.65;margin:4px 0}
.counters{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin:20px 0}
.counters button{display:grid;gap:8px;padding:15px 18px;text-align:left;background:var(--bg);border:1px solid transparent;border-radius:10px;color:var(--text-dim)}
.counters button[aria-pressed=true]{border-color:var(--neon);background:var(--neon-dim);color:var(--neon)}
strong{color:var(--text);font-size:25px;font-variant-numeric:tabular-nums}
.failed strong,.failed.pill,.reason{color:var(--bad)}.ok strong,.ok.pill,.sent_retry{color:var(--good)}.retrying strong,.retrying.pill{color:var(--retry)}
form{margin-bottom:14px}form input{flex:1;min-width:180px}form select{width:auto}
article{display:grid;grid-template-columns:2fr 1fr 1.5fr 115px;align-items:center;gap:14px;padding:16px 2px;border-top:1px solid var(--border);font-size:13px}
article>div{min-width:0}
b{font-weight:600;line-height:1.65}
.pill{display:inline-block;font-weight:600;font-size:12px;background:var(--bg);padding:4px 9px;border-radius:6px}
.reason{font-size:12px;margin-top:6px}
.actions{justify-content:flex-end;gap:6px}
.blocked{color:var(--retry)}
.channel-filter{display:flex;align-items:center;flex-wrap:wrap;gap:8px;padding:9px 12px;margin-bottom:14px;font-size:13px;border-radius:8px;background:var(--neon-dim);color:var(--neon)}
.clear-channel{padding:4px 8px;margin-left:auto;font-size:12px}
.actions button,footer button{font-size:12px;padding:6px 10px}
.blank,.notice{padding:20px 8px;text-align:center;background:var(--bg)}
footer{padding:16px 0;border-top:1px solid var(--border)}footer small{margin-right:auto}
@media(max-width:900px){.delivery{padding:14px}.counters{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}.counters button{padding:10px 12px;gap:3px}form input{flex-basis:100%}form select{min-width:0;flex:1;padding:7px 3px}article{grid-template-columns:2fr 3fr;align-items:start;gap:8px}.subject,.actions{grid-column:1/-1}footer{gap:4px}footer button{padding:5px 7px}}
</style>
