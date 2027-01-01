<script setup>
import {ref,nextTick,computed} from 'vue'
import Editions from './Editions.vue'
import terms from './terms.txt?raw'
import privacy from './privacy.txt?raw'
const legal=ref(null), policy=ref('terms')
function notice(id){policy.value=id;legal.value.showModal();legal.value.scrollTop=0}
import Expert from './Expert.vue'
import Recovery from './Recovery.vue'
import Security from './Security.vue'
import Operations from './Operations.vue'
import Delivery from './Delivery.vue'
import History from './History.vue'
const scrollTop=()=>window.scrollTo(0,0)
const section=ref('hosts'),expertTopic=ref('incident')
function askExpert(topic){
 if(target.value&&!confirm('离开本页会断开当前终端，继续？'))return
 close();expertTopic.value=topic;section.value='expert';scrollTop()
}
const access=ref(''),pwd=ref(''),error=ref(''),creating=ref(false),view=ref({hosts:[],audit:[]}),shell=ref(null),target=ref(''),note=ref(''),wait=ref(false)
const types={linux:'Linux 主机',windows:'Windows 服务',database:'数据库实例',network:'网络设备'}
const q=ref(''),failed=ref(false),kind=ref('')
const shown=computed(()=>view.value.hosts.filter(h=>(!kind.value||kind.value===h.kind)&&(!failed.value||h.stale||h.state!=='正常')&&[h.name,h.address,String(h.port)].join(' ').toLowerCase().includes(q.value.trim().toLowerCase())))
function clear(){q.value='';kind.value='';failed.value=false}
function selectType(){
 const t=host.value.kind
 Object.assign(host.value,{port:{linux:22,windows:3389,database:3306,network:22}[t],username:t==='linux'?'':'tcp',identity:t==='linux'?'':'tcp'})
}
const blank=()=>({kind:'linux',name:'',address:'',port:22,username:'',identity:'',threshold:90})
const host=ref(blank()),editing=ref(null),focusId=ref(0)
let socket,term,observer,clock
function close(){
 const old=socket;socket=null;old?.close();observer?.disconnect();term?.dispose();term=null;target.value=''
}
function reset(){
 close();clear();section.value='hosts';clearInterval(clock);access.value='';view.value={hosts:[],audit:[]};note.value='';cancelForm();focusId.value=0
}
async function request(path,method='GET',body){
 const res=await fetch('/api/'+path,{method,headers:{Authorization:'Bearer '+access.value,'Content-Type':'application/json'},body:body&&JSON.stringify(body)})
 const data=await res.json()
 if(res.status===401)reset()
 if(!res.ok)throw Object.assign(Error(typeof data.detail==='string'?data.detail:'请核对输入字段'),{status:res.status})
 return data
}
async function refresh(){const v=await request('status');if(access.value)view.value=v}
async function act(f){
 if(wait.value)return
 wait.value=true;error.value=''
 try{await f()}catch(e){error.value=e.message}finally{wait.value=false}
}
function login(){act(async()=>{
 const secret=pwd.value;pwd.value=''
 access.value=(await request('login','POST',{secret})).access
 await refresh()
 clock=setInterval(()=>refresh().catch(e=>error.value=e.message),20000)
})}
function cancelForm(){creating.value=false;host.value=blank();editing.value=null}
function edit(h){
 const fields=Object.keys(blank()).map(k=>[k,h[k]])
 host.value={...Object.fromEntries(fields),revision:h.revision}
 editing.value=h;creating.value=true;scrollTop()
}
async function locate(id){
 await refresh()
 if(!view.value.hosts.some(h=>h.id===id))throw Error('主机已移除或地址已更换')
 clear();section.value='hosts';focusId.value=id;await nextTick()
 document.getElementById('host-'+id)?.scrollIntoView({block:'center'})
}
function add(){act(async()=>{
 const h=editing.value
 if(h&&(h.address!==host.value.address||h.port!==host.value.port)
  &&!confirm('地址或端口已更换，将清除原主机的采样历史。旧事件仍保留，但不再关联新地址。继续？'))return
 const result=await request(h?'hosts/'+h.id:'hosts',h?'PUT':'POST',host.value)
 if(h){close();note.value='';focusId.value=result.id}
 clear();cancelForm();await refresh()
})}
function action(h,k){
 const path='hosts/'+h.id
 if(k==='remove'&&!confirm('从本地清单移除 '+h.name+'？主机本身不会被修改。'))return
 act(async()=>{
  if(k==='remove'){close();await request(path,'DELETE')}
  else if(k==='explain'){note.value=h.name+' · '+(await request(path+'/explain','POST')).text}
  else await request(path+'/sample','POST')
  await refresh()
 })
}
async function connect(h){
 close();error.value=''
 const [{Terminal},{FitAddon}]=await Promise.all([import('@xterm/xterm'),import('@xterm/addon-fit'),import('@xterm/xterm/css/xterm.css')]).then(([a,b])=>[a,b])
 target.value=h.name;await nextTick()
 term=new Terminal({fontSize:14,cursorBlink:true,theme:{background:'#0b192d'}})
 const fit=new FitAddon()
 term.loadAddon(fit);term.open(shell.value);fit.fit();term.focus()
 const ws=new WebSocket((location.protocol==='https:'?'wss://':'ws://')+location.host+'/api/terminal/'+h.id)
 socket=ws;ws.binaryType='arraybuffer'
 const send=data=>{if(ws.readyState===1)ws.send(JSON.stringify(data))}
 ws.onopen=()=>{if(socket!==ws)return;ws.send(access.value);send({cols:term.cols,rows:term.rows})}
 ws.onmessage=e=>{if(socket===ws)term.write(new Uint8Array(e.data))}
 ws.onclose=()=>{if(socket===ws){close();error.value='终端已断开，请检查登录状态、SSH 密钥及主机指纹';refresh().catch(()=>{})}}
 term.onData(input=>send({input}));term.onResize(size=>send(size))
 observer=new ResizeObserver(()=>fit.fit());observer.observe(shell.value)
 shell.value.scrollIntoView({block:'center'})
}
const stamp=t=>t?new Date(t*1000).toLocaleString('zh-CN',{hour12:false}):'尚未采集'
</script>
<template>
<header><div><b>AibotOps</b><span>社区版 · 开源</span><button v-if="access" @click="act(async()=>{await request('logout','POST');reset()})">退出登录</button></div></header>
<main>
 <dialog ref="legal" aria-label="社区版协议与隐私说明" class="policy"><button class="right" @click="legal.close()">关闭</button><div>{{policy==='terms'?terms:privacy}}</div></dialog>
 <p role="alert" v-if="error">{{error}}</p>
 <form v-if="!access" @submit.prevent="login" class="login"><small>主机管理</small><h1>登录工作台</h1><label>管理员口令<input required type="password" v-model="pwd" autocomplete="current-password"></label><button class="primary" :disabled="wait">登录</button></form>
 <template v-else>
 <nav><button v-for="(label,id) in {hosts:'资产管理',security:'安全中心与 WAF',delivery:'告警通知',recovery:'容灾备份',ops:'运行与审计',expert:'专家运维服务',editions:'版本与授权'}" :key="id" :class="{primary:section===id}" @click="if(id==='expert')askExpert('incident');else{if(id!=='hosts')close();section=id}">{{label}}</button></nav>
 <Editions v-if="section==='editions'" :request="request" @notice="notice"/>
 <Expert v-else-if="section==='expert'" @notice="notice" :request="request" :initial="expertTopic"/>
 <Security v-else-if="section==='security'" @expert="askExpert" :request="request" :hosts="view.hosts" @locate="id=>act(()=>locate(id))"/>
 <Recovery v-else-if="section==='recovery'" @expert="askExpert" :request="request" :stamp="stamp" :hosts="view.hosts"/>
 <Operations v-else-if="section==='ops'" :request="request" :view="view" :stamp="stamp"/>
 <Delivery v-else-if="section==='delivery'" :request="request" :stamp="stamp"/>
 <template v-else>
 <div class="heading"><div><h1>资产概览</h1><span>{{view.hosts.length}} / {{view.limit}} 项 · 约每分钟检查 · 通知 {{view.channels?.join('、')||'未配置'}}</span></div>
 <button class="primary" @click="creating?cancelForm():creating=true" :disabled="wait||(!creating&&view.hosts.length>=view.limit)">{{creating?'取消':'＋ 添加资产'}}</button></div>
 <form v-if="creating" @submit.prevent="add" class="add">
 <div v-if="editing" style="grid-column:1/-1"><h2>编辑资产 · {{editing.name}}</h2><small>更换地址或端口会清除旧采样。修改凭据或阈值后，请重新采集。</small></div>
 <label>资产类型<select v-model="host.kind" :disabled="!!editing" @change="selectType"><option v-for="(name,k) in types" :key="k" :value="k">{{name}}</option></select></label>
 <label>资产名称<input v-model.trim="host.name" required></label><label>IP 或域名<input v-model.trim="host.address" required></label><label>{{host.kind==='linux'?'SSH':'TCP'}} 端口<input v-model.number="host.port" type="number" min="1" max="65535" required></label>
 <template v-if="host.kind==='linux'"><label>SSH 用户<input v-model.trim="host.username" required></label><label>密钥文件名<input v-model.trim="host.identity" pattern="[A-Za-z0-9_][A-Za-z0-9_\-]*" placeholder="如 ops01，无路径" required></label>
 <label>告警阈值 (%)<input v-model.number="host.threshold" type="number" min="1" max="100" required></label></template>
 <small v-else>只检查已授权的 TCP 端口，记录连接耗时。无需数据库或设备密码。</small>
 <button class="primary" :disabled="wait">{{editing?'保存修改':'保存资产'}}</button></form>
 <section v-if="!view.hosts.length&&!creating"><h2>第一次使用，从这里开始</h2><p>没有测试机也能体验。先备份当前控制台，再做一次恢复演练，看看数据能否完整读回来。</p>
 <button class="primary" @click="section='recovery'">体验备份与恢复</button>
 <p>添加 Windows、数据库或网络设备，只需名称、地址和允许检查的 TCP 端口。接入 Linux 主机前，请在 keys 目录配置专用 SSH 私钥和已核验的 known_hosts。</p></section>
 <div v-if="view.hosts.length" class="finder">
 <input v-model="q" type="search" placeholder="搜索名称、地址或端口" aria-label="搜索资产"/>
 <select v-model="kind" aria-label="筛选资产"><option value="">全部类型</option><option v-for="(name,k) in types" :key="k" :value="k">{{name}}</option></select>
 <label><input v-model="failed" type="checkbox">待关注</label><small>{{shown.length}} 项</small></div>
 <div class="grid"><section v-for="h in shown" :key="h.id" :id="'host-'+h.id" :class="{focused:h.id===focusId}"><strong :class="{bad:h.stale||!['正常','未采集'].includes(h.state)}">{{h.stale?'数据过期':h.state}}</strong><h2>{{h.name}}</h2><span>{{types[h.kind]}} · {{h.address}} · {{h.port}}</span>
 <template v-if="h.kind==='linux'">
 <div v-for="(label,k) in {cpu:'CPU',mem:'内存',disk:'磁盘'}" :key="k" class="metric">{{label}}<progress max="100" :value="h.facts[k]??0"></progress>{{h.facts[k]!=null?h.facts[k]+'%':'—'}}</div>
 <small>{{stamp(h.ts)}} · 阈值 {{h.threshold}}%</small>
 <History :host="h" :stamp="stamp"/></template>
 <template v-else><h2 class="tcp">{{h.facts.tcp_ms!=null?h.facts.tcp_ms+' ms':'—'}} <small>TCP 连接耗时</small></h2><small>{{stamp(h.ts)}} · {{h.samples[0]?.hint||'仅验证端口连接'}}</small>
 <details v-if="h.samples.length"><summary>连接记录</summary><p v-for="r in h.samples.slice(0,10)" :key="r.id">{{stamp(r.ts)}} · {{r.facts.tcp_ms!=null?r.facts.tcp_ms+' ms':'不可达'}}</p></details></template>
 <p v-if="h.stale||!['正常','未采集'].includes(h.state)" class="help">{{h.stale?'上次数据已过期，请重新检查。':h.kind!=='linux'?'先核对服务地址和端口，再请管理员检查服务与网络。':h.state.includes('磁盘')?'先确认占用增长的目录和备份状态。不要直接删除数据库或日志。':h.samples[0]?.hint||'先看采样明细，确认异常持续时间。'}} <button class="assist" @click="askExpert(h.kind==='database'?'database':h.kind==='network'?'network':'incident')">申请专家协助</button></p>
 <footer>
 <button @click="action(h,'sample')" :disabled="wait">{{h.kind==='linux'?'采集':'检测'}}</button><template v-if="h.kind==='linux'"><button @click="act(()=>connect(h))" :disabled="wait">终端</button><button :disabled="!view.ai||wait||h.stale||h.facts.cpu==null" @click="action(h,'explain')" title="仅发送三项资源占用百分比，模型服务商可能计费">AI 解读</button></template><button @click="edit(h)" :disabled="creating||wait">编辑</button><button @click="action(h,'remove')" :disabled="creating||wait">移除</button></footer></section></div>
 <section v-if="note"><button class="right" @click="note=''">关闭</button><div class="text">{{note}}</div><footer><button @click="askExpert('system')">申请专家协助</button></footer></section>
 <section v-if="target"><button class="right" @click="close">断开</button><h2>{{target}} · SSH 终端</h2><div ref="shell" class="shell"></div></section>
 <section><button class="right" @click="close();section='ops';scrollTop()">查看全部</button><h2>操作与告警记录</h2><div class="event" v-for="(r,i) in view.audit.slice(0,8)" :key="i"><small>{{stamp(r.ts)}}</small><b>{{r.event}}</b><span>{{r.target}}</span></div></section>
 </template>
 </template>
<div class="legal-links"><button v-if="access&&section==='hosts'" @click="close();section='editions';scrollTop()">获取社区版授权</button><button @click="notice('terms')">用户协议</button><button @click="notice('privacy')">隐私说明</button></div>
</main></template>
<style>
dialog{width:min(510px,94vw);max-height:88vh;padding:24px;border:1px solid #cedced;border-radius:15px;color:#16345d;font:14px/1.75 "Microsoft Yahei",sans-serif;overflow-wrap:anywhere}dialog::backdrop{background:#10244188}.policy{width:min(720px,96vw)}.policy div{white-space:pre-wrap}.legal-links{display:flex;gap:10px;justify-content:center;flex-wrap:wrap;margin:22px auto}.legal-links button{background:transparent;border:none;padding:4px;color:#335d8b}
.assist{font-size:13px;padding:3px 7px}.help{color:#824511;background:#fff6e9;border-radius:8px;padding:10px;font-size:13px}.finder{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-top:14px}.finder input[type=search]{flex:1;min-width:160px}.finder label{display:flex;align-items:center;gap:5px;white-space:nowrap}select{font:inherit;color:inherit;padding:7px 10px;border:1px solid #d6e1ee;border-radius:7px;background:white;max-width:100%}.add select{display:block;margin:6px 0;width:100%}h2.tcp{font-size:23px;margin:22px 0 8px}nav{flex-wrap:wrap}
*{box-sizing:border-box}body{background:#f3f6fb;color:#10274a;font:14px/1.6 "Microsoft Yahei",sans-serif}
header{background:#0b1d37;color:white}header div,main{max-width:1230px;margin:auto;padding:18px 4%}
header b{font:700 22px Arial;margin-right:18px}header span{color:#9ecaff}button,input{font:inherit;color:inherit;padding:7px 12px;border:1px solid #d6e1ee;background:white;border-radius:7px;min-width:0}
button{color:#1554ac;cursor:pointer}button:hover{border-color:#296cd9}button:disabled{opacity:.5;cursor:default}
header button,.right,strong{float:right}header button{background:transparent;color:white;padding:2px 10px;border-color:#405572}.primary{background:#155cd5;color:white;border-color:transparent}h1,h2{margin:0 0 6px;font-size:24px}h2{font-size:17px}
small,span,label{color:#536987}small{font-size:13px}section,form{background:white;border:1px solid #dce4ef;border-radius:14px;padding:22px;margin:16px 0;overflow-wrap:anywhere;min-width:0}.login{max-width:404px;margin:11vh auto;padding:36px}.login button{width:100%;margin-top:18px}.login h1{margin:7px 0 24px}input{display:block;width:100%;margin:6px 0}
.heading,footer{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-top:14px}footer{justify-content:flex-start}footer button{padding:5px 9px}.grid,.add{display:grid;gap:15px;grid-template-columns:repeat(auto-fit,minmax(min(100%,290px),1fr))}strong{color:#037253;font-size:12px;background:#f0f7fc;padding:3px 9px;border-radius:6px}
.metric,.event{display:grid;align-items:center;grid-template-columns:40px 1fr 54px;gap:8px;margin:15px 0;font-size:13px}
progress{width:100%;accent-color:#216dd3;height:9px}.event{grid-template-columns:1.4fr 1fr 1fr;border-top:1px solid #edf1f7;padding:10px 0;margin:0}
.bad,[role=alert]{color:#ae3d21;background:#fff3eb;padding:6px}.shell{height:440px;padding:12px;background:#0b192d}.text{white-space:pre-wrap}
body{margin:0}nav{display:flex;flex-wrap:wrap;gap:8px}progress{min-width:0}summary{cursor:pointer;color:#1554ac}
@media(max-width:540px){nav button,footer button{font-size:13px;padding:6px}section,form{padding:16px}header b{font-size:18px;margin-right:8px}header button{font-size:12px}.event{grid-template-columns:1fr 1fr}.event small{grid-column:1/-1}}
.focused{border-color:#3278df;box-shadow:0 0 0 3px #daeaff}.grid footer{gap:6px}.grid footer button{padding:5px 7px;font-size:13px}
</style>
