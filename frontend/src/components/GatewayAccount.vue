<script setup lang="ts">
import { ref,computed,watch,onDeactivated,onBeforeUnmount } from 'vue'
import {api} from '../api'
import {ui} from '../language'
const preview=import.meta.env.MODE==='demo'
const sample=preview?{
 account:'体验样例',balance:'94.800000',redeem_enabled:false,
 entries:[
  {seq:3,at:'10:05',kind:'consume',delta:'-1.200000',balance:'94.800000'},
  {seq:2,at:'09:35',kind:'consume',delta:'-4.000000',balance:'96.000000'},
  {seq:1,at:'09:00',kind:'recharge',delta:'100.000000',balance:'100.000000'}
 ],
 rates:[
  {name:'示例模型 · 轻量',input:'1.000000',output:'3.000000',cached:'0.200000',minimum:'0.001000'},
  {name:'示例模型 · 推理',input:'4.000000',output:'8.000000',cached:'1.000000',minimum:'0.005000'}
 ]
}:null
const props=defineProps<{config:any}>()
const emit=defineEmits(['setup','models'])
const provider='https://www.cnaibot.com/api/v1'
const endpoints=computed(()=>props.config.endpoints.filter((e:any)=>e.base_url.replace(/\/+$/,'')===provider))
const selected=ref<number>(0),current=computed(()=>endpoints.value.find((e:any)=>e.id===selected.value))
const wallet=ref<any>(null),code=ref(''),error=ref(''),success=ref(''),busy=ref(false),confirming=ref(false)
const name=ref(''),tab=ref('bill'),pending=ref(false)
let generation=0
const label:Record<string,string>={consume:'模型调用',recharge:'充值',refund:'退款',register:'开户',adjust:'账户调整',other:'其他'}
const path=()=>'/api/settings/gateway/'+selected.value
const rates=computed(()=>{const q=name.value.trim().toLowerCase();return (wallet.value?.rates||[]).filter((e:any)=>!q||e.name.toLowerCase().includes(q)||String(ui(e.name)).toLowerCase().includes(q))})
const gatewayActive=computed(()=>Object.values(props.config.resolved||{}).some((e:any)=>e?.base_url?.replace(/\/+$/,'')===provider&&e.ready))
const amount=(s:string)=>s.replace(/(\.\d{2}\d*?)0+$/, '$1')
function clear(){
 generation++;wallet.value=sample;code.value='';confirming.value=false;error.value='';busy.value=false;success.value='';name.value='';tab.value='bill'
}
watch(()=>props.config.version,()=>{
 clear();selected.value=(endpoints.value.find((e:any)=>e.has_key&&!e.key_schedule?.scheduled)||endpoints.value[0])?.id||0
},{immediate:true})
watch(selected,clear)
onDeactivated(clear);onBeforeUnmount(clear)
async function refresh(quiet=false){
 if(preview||!current.value||busy.value)return
 const seq=++generation
 error.value='';busy.value=true;confirming.value=false;code.value=''
 if(!quiet) success.value=''
 try{
  const r=await api.get(path()+'/wallet?version='+encodeURIComponent(props.config.version))
  if(seq===generation)wallet.value=r
 }catch(e:any){
  if(seq===generation){wallet.value=null;error.value=e.message}
 }finally{if(seq===generation)busy.value=false}
}
async function redeem(){
 if(preview||!confirming.value||pending.value||busy.value||!wallet.value?.redeem_enabled||!valid.value)return
 const seq=++generation
 const data={code:code.value.trim().toUpperCase(),version:props.config.version,account:wallet.value.account,confirmed:true}
 pending.value=true;busy.value=true;error.value='';success.value='';confirming.value=false;code.value=''
 try{
  const result=await api.post(path()+'/redeem',data)
  if(seq!==generation)return
  success.value=(result.replayed?'该码已入账，未重复充值':'充值成功')+' · ¥'+amount(result.amount)+' · 回执 #'+result.receipt+(result.warning?' · '+result.warning:'')
  busy.value=false;tab.value='bill';await refresh(true)
 }catch(e:any){
  if(seq===generation){error.value=e.message+' 请先查询余额和流水核对。';wallet.value=null}
 }finally{data.code='';busy.value=false;pending.value=false}
}
const valid=computed(()=>/^[A-Za-z0-9-]{8,32}$/.test(code.value.trim()))
function cancel(){confirming.value=false;code.value=''}
</script>

<template>
<div class="gw">
 <div class="head">
  <div><h3>晋元网络 AI 网关</h3><p>通过 CNAIbot 按模型用量结算。软件年费与模型费用分开计算。</p></div>
  <span v-if="preview" class="state">只读体验 · 模拟账单与单价</span>
  <button v-else @click="emit('models')">自备 API 或本地模型</button>
 </div>
 <div class="grid">
  <div class="panel">
   <div class="row"><h4>网关账户</h4><span v-if="!preview" class="state" :class="{on:gatewayActive}">{{gatewayActive?'已设置模型路由':'未使用网关路由'}}</span></div>
   <div v-if="!preview&&!current" class="start">
    <b>先接入你的网关账户</b>
    <p>已有晋元网关密钥？添加端点，首个端点可成为默认路由，保存密钥后可查询余额。使用其他服务商的客户可以继续使用原有配置。</p>
    <button class="primary" @click="emit('setup')">添加网关端点</button>
   </div>
   <template v-else>
    <div v-if="!preview&&current" class="row controls">
     <select v-model="selected" aria-label="选择网关端点" :disabled="busy||pending">
      <option v-for="ep in endpoints" :key="ep.id" :value="ep.id">{{ep.name}} · #{{ep.id}}</option>
     </select>
     <button @click="emit('setup',current)" :disabled="busy||pending">编辑端点</button>
     <button v-if="current.key_schedule?.scheduled" @click="emit('setup')">新增固定密钥端点</button>
    </div>
    <div class="balance">
      <div><span>{{preview?'示例余额（元）':'账户余额（元）'}}</span>
       <strong>{{wallet?.unlimited?'不限量':wallet?'¥'+amount(wallet.balance):'—'}}</strong>
       <small v-if="preview">本页仅展示示例数据，未连接真实网关。</small>
       <small v-else-if="wallet">账户 {{wallet.account}} · 含此账户所有渠道的交易</small>
       <small v-else>{{current.key_schedule?.scheduled?'请使用独立固定密钥查询余额':current.has_key?'点击查询后才会向官网网关请求账单':'请先配置网关密钥'}}</small>
      </div>
      <button v-if="!preview&&current" class="primary" @click="refresh()" :disabled="busy||pending||!current.has_key||current.key_schedule?.scheduled">{{busy?'处理中…':wallet?'刷新余额':'查询余额'}}</button>
    </div>
    <p v-if="success" class="success" role="status">{{success}}</p>
    <p v-if="error" class="error" role="alert">{{error}}</p>
    <template v-if="!preview&&wallet?.redeem_enabled">
     <h4>兑换码充值</h4>
     <div class="row controls" v-if="!confirming">
      <input v-model="code" aria-label="兑换码" type="password" maxlength="32" autocomplete="off" placeholder="输入客服发放的兑换码" :disabled="busy">
      <button class="primary" :disabled="busy||!valid" @click="confirming=true">核对账户</button>
     </div>
     <div v-else class="check">
      <p>将按兑换码面额充值到 <b>{{wallet.account}}</b>。请先核对账户，兑换后无法转到其他账户。</p>
      <div class="row"><button @click="cancel">取消</button><button class="primary" @click="redeem">确认兑换</button></div>
     </div>
    </template>
    <p v-else-if="preview">体验站不接受密钥或兑换码。正式兑换暂未开放，请勿付款。</p>
    <p v-else-if="wallet">{{wallet.unlimited?'该账户不限量，无需兑换。':'该账户暂未开放兑换，请勿付款。'}}</p>
   </template>
  </div>
  <aside class="panel">
   <template v-if="preview">
    <h4>在自建实例中使用 AI</h4>
    <ol><li>可使用自备 API、本地模型或晋元网络网关。</li>
     <li>使用网关时，由平台管理员保存固定密钥并核对账户编号。</li>
     <li>正式兑换开放后，通过飞书客服核对收款并领取兑换码，在本页确认账户后兑换。</li></ol>
    <p class="note">下方单价仅作界面演示，不代表实际报价。</p>
   </template>
   <template v-else>
   <h4>开通与充值</h4>
   <ol>
    <li>联系飞书客服，说明要开通或充值 AibotOps 网关。已有账户只需提供账户编号。</li>
    <li>确认账户已支持兑换后，核对收款方和金额。付款后向客服领取兑换码。</li>
    <li>查询网关余额，确认账户后兑换，核对入账流水。</li>
   </ol>
   <a href="https://www.jyops.cn/products/aibotops-consult.html#token" target="_blank" rel="noopener noreferrer">联系飞书客服 ↗</a>
   <p class="note">兑换未开放时请勿付款。请勿向客服发送 API Key、密码或服务器凭据。</p>
   </template>
  </aside>
 </div>
 <div class="panel record" v-if="wallet">
  <div class="row"><div class="switch"><button :class="{active:tab==='bill'}" @click="tab='bill'">最近流水</button><button :class="{active:tab==='price'}" @click="tab='price'">模型单价</button></div>
   <input v-if="tab==='price'" v-model="name" placeholder="搜索模型" aria-label="搜索模型">
   <small v-else>{{preview?'示例流水 · 共 3 笔':'最近 10 笔 · 网关时间'}}</small>
  </div>
  <div class="scroll" v-if="tab==='bill'">
   <table><thead><tr><th>时间</th><th>流水号</th><th>类型</th><th>变动（元）</th><th>余额（元）</th></tr></thead>
   <tbody><tr v-for="r in wallet.entries" :key="r.seq"><td>{{r.at}}</td><td>#{{r.seq}}</td><td>{{label[r.kind]}}</td><td :class="{income:Number(r.delta)>0}">{{Number(r.delta)>0?'+':''}}{{amount(r.delta)}}</td><td>{{amount(r.balance)}}</td></tr></tbody></table>
   <p v-if="!wallet.entries.length">当前账户暂无流水。</p>
  </div>
  <div class="scroll" v-else>
   <table><thead><tr><th>模型</th><th>输入</th><th>输出</th><th>缓存命中</th><th>最低单次（元）</th></tr></thead>
   <tbody><tr v-for="r in rates" :key="r.name"><td>{{r.name}}</td><td>{{amount(r.input)}}</td><td>{{amount(r.output)}}</td><td>{{amount(r.cached)}}</td><td>{{amount(r.minimum)}}</td></tr></tbody></table>
   <p>{{rates.length?'输入、输出和缓存命中按元 / 百万 Token 显示，最低单次按元显示。以实际调用时的费率为准。':'暂无匹配的模型报价。'}}</p>
  </div>
 </div>
 <p class="note">网关余额按账户结算。组织的每月 Token 配额用于限制主动对话和终端问答，充值不会改变配额。后台诊断使用付费模型时也会产生费用。</p>
</div>
</template>

<style scoped>
.gw{--edge:#dce5ef;color:#162e50;font-size:14px;line-height:1.65;overflow-wrap:anywhere}
.gw h3,.gw h4,.gw p{margin:0}.gw h3{font-size:19px}.gw h4{font-size:16px}
.gw p,.gw small{color:#546881}.gw small{font-size:13px}
.head,.row,.balance{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
.head{padding:12px 0 18px}.grid{display:grid;grid-template-columns:minmax(0,1.65fr) minmax(280px,1fr);gap:16px}
.panel{min-width:0;border:1px solid var(--edge);border-radius:12px;background:#fff;padding:22px}
.state{display:inline-block;font-size:12px;padding:3px 10px;color:#526980;background:#f1f5fa;border-radius:20px}
.state.on,.gw .success{color:#086749;background:#ebf8f0}
.start{padding:22px 0 6px}.start p{max-width:570px;margin:8px 0 20px}
.gw button,.gw input,.gw select,.gw a{max-width:100%;box-sizing:border-box;border:1px solid #ccdaeb;border-radius:7px;background:#fff;color:#194576;font-size:14px;padding:8px 12px;line-height:20px}
.gw button,.gw a{display:inline-flex;justify-content:center;cursor:pointer;font-weight:500}
.gw button:hover,.gw a:hover{border-color:#416eb5}.gw .primary{background:#1858ce;border-color:#1858ce;color:white}
.gw button:disabled{cursor:default;opacity:.5}
.controls{margin-top:14px;justify-content:flex-start}.controls input,.controls select{flex:1;min-width:145px}
.balance{margin:16px 0;padding:17px 18px;border:1px solid #dae6fa;background:#f3f7ff;border-radius:9px}
.balance strong{font-size:30px;line-height:1.5;color:#123e87;font-variant-numeric:tabular-nums}.balance span,.balance small,.balance strong{display:block}
.gw .check,.gw .error,.gw .success{padding:12px;border-radius:6px;margin:12px 0}
.gw .check{background:#f6f9fc}.check .row{justify-content:flex-end;margin-top:12px}.gw .error{background:#fff2ed;color:#a03419}
.gw ol{margin:14px 0;padding-left:20px}.gw li{margin:7px 0}.gw a{color:#1354bb;text-decoration:none}
.gw .note{margin-top:14px;font-size:13px}.record{margin-top:16px}.switch{display:flex;gap:8px}.switch button{border:none}.switch .active{background:#eaf1ff;color:#1153c8}
.scroll{overflow:auto;margin-top:13px}table{width:100%;min-width:540px;border-collapse:collapse;font-variant-numeric:tabular-nums}th,td{text-align:right;border-bottom:1px solid #e8eef6;padding:10px 12px;white-space:nowrap}th{background:#f6f9fc;color:#455e7f;font-size:13px}th:first-child,td:first-child{text-align:left}.income{color:#087452}
@media(max-width:960px){.grid{grid-template-columns:1fr}.panel{padding:16px}.controls{gap:8px}.gw .head{align-items:flex-start}}
</style>
