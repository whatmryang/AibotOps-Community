<script setup>
import {ref,onMounted} from 'vue'
import PricingModal from './PricingModal.vue'
const compare=ref(false)
const demo=import.meta.env.MODE==='demo'
const props=defineProps({request:Function,owner:Boolean})
defineEmits(['notice','support'])
import data from '../../../backend/app/enterprise/license/plans.json'
const plans=data.editions.map(t=>[t.key,t.name,t.price,t.price_note,...t.highlights])
const state=ref(null),modal=ref(null),action=ref(''),busy=ref(false),consent=ref(false),msg=ref(''),err=ref('')
async function read(){
 try{state.value=await props.request('community')}
 catch(e){err.value=e.message}
}
onMounted(()=>{if(props.owner)read()})
function promptFor(a){
 msg.value='';err.value='';action.value=a;consent.value=false;modal.value.showModal()
}
async function confirm(){
 if(!props.owner||!consent.value||busy.value)return
 busy.value=true
 try{
  state.value=await props.request('community/'+action.value,'POST',{accepted:true,notice:'2027-01-01'})
  msg.value=state.value.confirmed?'社区授权码已领取并通过离线验签。':'登记已撤回，本机凭证已清除。'
 }catch(e){await read();err.value=e.message+' 如结果不明确，可重试或撤回登记。'}
 finally{busy.value=false;modal.value.close()}
}
</script>
<template>
<div class="editions">
 <div class="heading"><div><h1>版本与授权</h1><span>社区版 · 30 个资产 · 无需续费</span></div>
 <button class="compare" @click="compare=true">查看详细功能对比</button>
 <button class="compare" @click="$emit('support')">咨询专业运维</button>
 <span class="seal" v-if="state?.confirmed">社区授权码已验证</span></div>
 <p v-if="msg" role="status">{{msg}}</p><p v-if="err" role="alert">{{err}}</p>
 <div class="enroll-note" v-if="demo">
   <strong>社区版永久免费，最多管理 30 个资产</strong>
   <span v-if="!owner">想领取自己的授权？在自建实例中用部署管理员账号打开「系统设置 → 版本与授权」，点击「获取社区版授权」。本体验站可预览领取说明。</span>
   <span v-else-if="!state?.confirmed">你正在管理体验站。点击「获取社区版授权」后，仍需阅读协议并确认，才会为本实例办理登记。</span>
   <span v-else>本实例已领取授权，无需续费。</span>
 </div>
 <div class="tiers">
  <section v-for="[id,title,price,limit,...features] in plans" :class="{here:id==='community'}" :key="id">
   <h2>{{title}}</h2><div class="amount">{{price}}</div>
   <b>{{limit}}</b>
   <ul><li v-for="f in features" :key="f">{{f}}</li></ul>
   <template v-if="id==='community'">
    <button v-if="demo&&!owner" class="primary" aria-haspopup="dialog" @click="promptFor('preview')">获取社区版授权</button>
    <span v-else-if="!owner" class="seal">请由部署管理员领取</span><button v-else-if="!state?.confirmed" :disabled="!state||busy" class="primary" @click="promptFor('enroll')">获取社区版授权</button>
    <span v-else class="seal">已登记 · 永久免费</span>
   </template>
   <a v-else :href="'https://www.jyops.cn/products/aibotops-consult.html#'+id" target="_blank" rel="noopener noreferrer" :aria-label="title+' · 咨询飞书客服'">咨询飞书客服 ↗</a>
  </section>
 </div>
 <section class="info">
  <h2>自愿登记，离线使用</h2>
  <p>授权码用于确认社区版登记，跳过或撤回不影响功能。仅在你确认领取或撤回时向官网发起登记请求。不采集硬件指纹、账号或资产清单，没有定期心跳。</p>
  <p>商业版咨询将打开晋元网络官网的飞书客服窗口。你可以编辑问题后再发送，当前部署不会自动升级或扣费。专业运维服务另行报价。</p>
  <footer><button @click="$emit('notice','terms')">用户协议</button><button @click="$emit('notice','privacy')">隐私说明</button>
   <button v-if="state?.started" :disabled="busy" @click="promptFor('withdraw')">撤回登记</button></footer>
 </section>
 <Teleport to="body"><PricingModal v-if="compare" @close="compare=false"/></Teleport>
 <dialog ref="modal" aria-labelledby="ce-confirm" @cancel="e=>{if(busy)e.preventDefault()}">
  <h2 id="ce-confirm">{{action==='preview'?'获取社区版授权 · 预览':action==='enroll'?'领取社区版授权':'撤回社区登记'}}</h2>
  <template v-if="action==='enroll'||action==='preview'">
   <div class="grant-summary">
    <strong>社区版永久免费。</strong>
    <span>支持离线使用，无需续费或重新领取。</span>
   </div>
   <template v-if="action==='preview'">
    <p><b>在你自己的 AibotOps 实例中领取</b></p>
    <ol><li>以部署管理员身份登录，进入「系统设置 → 版本与授权」。</li><li>点击「获取社区版授权」，阅读用户协议和隐私说明。</li><li>自愿勾选同意后点击「确认免费领取」，系统会自动保存并验证授权码。</li></ol>
   </template>
   <p v-else>晋元网络官网签发授权码后，本机会自动保存并验证。</p>
  </template>
  <p v-else>官网会移除仍可定位的登记记录，本机将清除凭证。历史匿名汇总可能保留。社区功能继续可用。</p>
  <template v-if="action==='preview'">
   <p>当前仅预览，不会为体验站登记。跳过领取仍可使用社区版功能。</p>
   <footer><button class="primary" @click="modal.close()">知道了</button></footer>
  </template>
  <template v-else>
  <p>向 www.jyops.cn 发送本次操作、随机申请标识和说明版本。网络连接会产生来源 IP 等安全日志。可在本页撤回或联系 whatmryang@gmail.com。</p>
  <label><input v-model="consent" type="checkbox" :disabled="busy">
   <span>已阅读<button class="link" @click="$emit('notice','terms')">用户协议</button>和<button class="link" @click="$emit('notice','privacy')">隐私说明</button>，同意为本次{{action==='enroll'?'登记':'撤回'}}发送上述信息。</span></label>
  <footer><button :disabled="busy" @click="modal.close()">取消</button><button class="primary" :disabled="!consent||busy" @click="confirm">{{busy?'正在处理…':action==='enroll'?'确认免费领取':'确认撤回'}}</button></footer>
  </template>
 </dialog>
</div>
</template>
<style scoped>
.editions{padding:0;line-height:1.65;font-size:13.5px;color:var(--text)}
.heading{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px}.editions h1{font-size:18px;margin:0}.editions h2{font-size:15.5px;margin:0}
.editions section,.info{background:#fff;border:1px solid var(--border,#dde5ef);padding:18px;border-radius:10px}.info{margin-top:16px}
button{border:1px solid #d2ddeb;background:white;padding:7px 14px;border-radius:6px;color:#1a4d90;cursor:pointer}
button.compare{border-color:#a5bde3;color:#184b99}button.primary{color:white;background:#175cce;border-color:#175cce}button:disabled{opacity:.55;cursor:default}
.enroll-note{display:grid;gap:4px;margin-top:14px;background:#edf5ff;border:1px solid #d6e6fc;border-radius:10px;padding:14px 18px;color:#345478;line-height:1.7}
.enroll-note strong{color:#133d78;font-size:15px}
dialog ol{padding-left:22px;color:#3d5676}dialog li{margin:5px 0}
dialog{margin:auto;max-width:min(480px,94vw);border:0;padding:22px;border-radius:12px}dialog::backdrop{background:#0a1e4277}footer{display:flex;gap:8px;flex-wrap:wrap;margin-top:16px}

.tiers{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px;margin-top:16px}.tiers section{display:flex;flex-direction:column;padding:18px 16px;margin:0}
.tiers h2{color:#334f71}.tiers .amount{font-weight:700;font-size:23px;margin:8px 0;color:#143359}.here .amount{color:#145ad5}.amount small{font-weight:400}
.here{border-color:#79a8ed;box-shadow:0 3px 16px #155cd511}.tiers ul{list-style:none;padding:0;color:#4f6684;margin:14px 0 22px;flex:1}.tiers li{margin:9px 0;display:flex;gap:7px}.tiers li:before{content:"✓";color:#167767}
.tiers a,.seal{display:block;color:#1554ac;border:1px solid #c1d5f3;border-radius:7px;text-align:center;padding:7px 6px;text-decoration:none}.tiers a:hover{background:#f4f8ff}.seal{color:#03684c;background:#e6f8f1;border-color:transparent}
.info p,dialog p{color:#4a6281;line-height:1.8}dialog label{display:flex;gap:7px}dialog input{width:16px;flex:none;align-self:flex-start;margin:5px 0}
.link{border:none;padding:0 3px;text-decoration:underline}
.grant-summary{margin:14px 0;padding:12px 14px;border-radius:8px;background:#edf5ff;color:#123f87;line-height:1.65}
.grant-summary strong,.grant-summary span{display:block}
.grant-summary span{margin-top:2px;color:#38577b}
dialog p{margin:10px 0;overflow-wrap:anywhere}dialog p b{color:#233e62}
dialog label{margin-top:14px}dialog footer{justify-content:flex-end}
@media(max-width:1060px){.tiers{grid-template-columns:1fr 1fr}}@media(max-width:560px){.editions{padding:4px 0 14px}.enroll-note{padding:12px}dialog{padding:16px}.tiers{grid-template-columns:1fr}.tiers li{margin:4px 0}.tiers ul{margin:6px 0 13px}}
</style>
