<script setup>
import {ref,onMounted} from 'vue'
const props=defineProps({request:Function})
defineEmits(['notice'])
const plans=[
 ['community','社区版','永久免费','30 个资产','Linux SSH 与 TCP 检测','安全中心与单站点 WAF','加密备份、校验和隔离恢复'],
 ['pro','专业版','¥1,980','100 个资产','Linux、Windows 跨网作业','数据库与网络设备深度巡检','批量变更、审批与终端回放'],
 ['enterprise','企业版','¥4,980','500 个资产','包含专业版能力','多租户隔离与组织配额','资产发现、品牌定制与优先响应'],
 ['custom','定制版','商务询价','资产数量不限','按项目确认集成范围','专属部署和服务方案','按合同约定交付与支持']
]
const state=ref(null),modal=ref(null),action=ref(''),busy=ref(false),consent=ref(false),msg=ref(''),err=ref('')
async function read(){
 try{state.value=await props.request('community')}
 catch(e){err.value=e.message}
}
onMounted(read)
function promptFor(a){
 msg.value='';err.value='';action.value=a;consent.value=false;modal.value.showModal()
}
async function confirm(){
 if(!consent.value||busy.value)return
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
 <div class="heading"><div><h1>版本与授权</h1><span>当前使用社区版 · 30 个资产 · 无需续费</span></div>
 <span class="seal" v-if="state?.confirmed">社区授权码已验证</span></div>
 <p v-if="msg" role="status">{{msg}}</p><p v-if="err" role="alert">{{err}}</p>
 <div class="tiers">
  <section v-for="[id,title,price,limit,...features] in plans" :class="{here:id==='community'}" :key="id">
   <h2>{{title}}</h2><div class="amount">{{price}}<small v-if="['pro','enterprise'].includes(id)"> / 年</small></div>
   <b>{{limit}}</b>
   <ul><li v-for="f in features" :key="f">{{f}}</li></ul>
   <template v-if="id==='community'">
    <button v-if="!state?.confirmed" :disabled="!state||busy" class="primary" @click="promptFor('enroll')">获取社区版授权</button>
    <span v-else class="seal">已登记 · 永久免费</span>
   </template>
   <a v-else :href="'https://www.jyops.cn/products/aibotops-consult.html#'+id" target="_blank" rel="noopener noreferrer" :aria-label="title+' · 咨询飞书客服'">咨询飞书客服 ↗</a>
  </section>
 </div>
 <section class="info">
  <h2>自愿登记，离线使用</h2>
  <p>授权码用于确认社区版登记，跳过或撤回不影响功能。仅在你确认领取或撤回时向官网发起登记请求。不采集硬件指纹、账号或资产清单，没有定期心跳。</p>
  <p>商业版咨询将打开晋元网络官网的飞书客服窗口。你可以编辑问题后再发送，当前部署不会自动升级或扣费。人工运维服务另行报价。</p>
  <footer><button @click="$emit('notice','terms')">用户协议</button><button @click="$emit('notice','privacy')">隐私说明</button>
   <button v-if="state?.started" :disabled="busy" @click="promptFor('withdraw')">撤回登记</button></footer>
 </section>
 <dialog ref="modal" aria-labelledby="ce-confirm" @cancel="e=>{if(busy)e.preventDefault()}">
  <h2 id="ce-confirm">{{action==='enroll'?'领取免费社区授权码':'撤回社区登记'}}</h2>
  <p v-if="action==='enroll'">晋元网络官网将签发本机凭证，按申请标识摘要去重并汇总登记数。去重期为 90 个自然日，到期后下次办理或统计时清除过期明细。本地自动保存和验签。无需付款。</p>
  <p v-else>官网会移除仍可定位的登记记录，本机将清除凭证。历史匿名汇总可能保留。社区功能继续可用。</p>
  <p>向 www.jyops.cn 发送本次操作、随机申请标识和说明版本。网络连接会产生来源 IP 等安全日志。可在本页撤回或联系 whatmryang@gmail.com。</p>
  <label><input v-model="consent" type="checkbox" :disabled="busy">
   <span>已阅读<button class="link" @click="$emit('notice','terms')">用户协议</button>和<button class="link" @click="$emit('notice','privacy')">隐私说明</button>，同意为本次{{action==='enroll'?'登记':'撤回'}}发送上述信息。</span></label>
  <footer><button :disabled="busy" @click="modal.close()">取消</button><button class="primary" :disabled="!consent||busy" @click="confirm">{{busy?'正在处理…':action==='enroll'?'确认免费领取':'确认撤回'}}</button></footer>
 </dialog>
</div>
</template>
<style scoped>
.tiers{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px;margin-top:20px}.tiers section{display:flex;flex-direction:column;padding:21px 17px;margin:0}
.tiers h2{color:#334f71}.tiers .amount{font-weight:700;font-size:27px;margin:8px 0;color:#143359}.here .amount{color:#145ad5}.amount small{font-weight:400}
.here{border-color:#79a8ed;box-shadow:0 3px 16px #155cd511}.tiers ul{list-style:none;padding:0;color:#4f6684;margin:14px 0 22px;flex:1}.tiers li{margin:9px 0;display:flex;gap:7px}.tiers li:before{content:"✓";color:#167767}
.tiers a,.seal{display:block;color:#1554ac;border:1px solid #c1d5f3;border-radius:7px;text-align:center;padding:7px 6px;text-decoration:none}.tiers a:hover{background:#f4f8ff}.seal{color:#03684c;background:#e6f8f1;border-color:transparent}
.info p,dialog p{color:#4a6281;line-height:1.8}dialog label{display:flex;gap:7px}dialog input{width:16px;flex:none;align-self:flex-start;margin:5px 0}
.link{border:none;padding:0 3px;text-decoration:underline}
@media(max-width:1060px){.tiers{grid-template-columns:1fr 1fr}}@media(max-width:560px){.tiers{grid-template-columns:1fr}.tiers li{margin:4px 0}.tiers ul{margin:6px 0 13px}}
</style>
