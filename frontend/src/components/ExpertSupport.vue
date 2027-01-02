<script setup lang="ts">
import {computed,ref} from 'vue'
import {ui,locale} from '../language'
import {features} from '../features'
import plans from '../../../backend/app/enterprise/license/plans.json'
const current=computed(()=>plans.editions.find(e=>e.key===features.edition))
const servicePolicy=computed(()=>{
 if(current.value?.key==='custom')return '按合同约定'
 const column=plans.editions.findIndex(e=>e.key===current.value?.key)
 const support=plans.groups.flatMap(g=>g.rows).find(row=>row[0]==='专业运维')
 return column>=0 && support?.[column+1] || '按次询价'
})
const topics=[
 ['故障排查','业务中断、系统异常、性能下降','发生时间、故障现象、最近变更和影响范围'],
 ['安全加固','漏洞修复、入侵排查、安全基线','系统版本、风险摘要、可停机时段和回退条件'],
 ['备份与恢复','备份策略、数据恢复、容灾演练','数据类型、最近可用备份、期望恢复的时间点'],
 ['部署与迁移','主机迁移、网络调试、模型部署','当前架构、目标环境、可用维护窗口和验收要求'],
 ['数据库优化','慢查询、锁等待、容量与性能评估','数据库类型和版本、异常时间段、已脱敏的指标变化'],
 ['网络与系统维护','交换机、路由器、系统巡检和长期托管','设备类型、故障范围、维护周期和服务时间要求']
]
const choice=ref(0),copied=ref(''),detail=ref('')
const draft=computed(()=>[
 'AibotOps '+ui(current.value?.name||'')+' · '+ui(topics[choice.value][0])+(locale.value==='en'?' inquiry':'咨询'),
 detail.value.trim(),ui('请协助评估处理方案、报价和验收方式。')
].filter(Boolean).join('\n'))
async function copy(){
 try{await navigator.clipboard.writeText(draft.value);copied.value='已复制，可在客服窗口核对后粘贴。'}
 catch{copied.value='请手动选择并复制下方内容。'}
}
</script>
<template>
<section class="expert">
 <div class="service-heading"><h3>专业运维</h3><span class="policy">{{current?.name}} · {{servicePolicy}}</span></div>
 <p>请选一类需要协助的问题。人工服务单独报价，双方确认服务范围和费用后再安排处理。</p>
 <div class="topics"><button v-for="(x,i) in topics" :key="x[0]" :aria-pressed="choice===i" @click="choice=i;copied=''">
  <b>{{x[0]}}</b><span>{{x[1]}}</span>
 </button></div>
 <p class="quote">专项处理按次询价，虚拟化和容灾项目按范围报价，长期托管按月或按年报价。</p>
 <label for="ops-brief">咨询说明</label>
 <p>建议说明{{topics[choice][2]}}。请隐去 IP、账号、密钥和客户数据。</p>
 <textarea id="ops-brief" v-model="detail" maxlength="600" rows="3" placeholder="仅在本页编辑，可留空" @input="copied=''"></textarea>
 <pre>{{draft}}</pre>
 <div class="actions"><button @click="copy">复制咨询内容</button>
 <a href="https://www.jyops.cn/products/aibotops-consult.html#expert" rel="noopener noreferrer" target="_blank">打开飞书客服 ↗</a><span role="status">{{copied}}</span></div>
 <p>打开客服仅跳转至晋元网络咨询页。内容由你核对后发送，平台不会提交工单、授权远程访问或扣费。</p>
</section>
</template>
<style scoped>
.service-heading{display:flex;align-items:center;flex-wrap:wrap;gap:8px 16px}
.service-heading .policy{margin:0;padding:4px 10px;color:#23559c;border-radius:6px;background:#eaf2ff;font-weight:500;font-size:13px}
.expert .topics{grid-template-columns:repeat(3,minmax(0,1fr))}
.expert .topics button{min-width:0;overflow-wrap:anywhere}
.expert .quote{font-size:13px}
@media(max-width:1350px){.expert .topics{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:580px){.expert .topics{grid-template-columns:1fr;gap:7px}.expert{padding:14px}.expert .topics button{padding:10px}}

.expert{border:1px solid var(--border);background:var(--panel);padding:18px 20px;border-radius:11px;box-shadow:var(--shadow);line-height:1.65;font-size:13px}
h3{font-size:16px;margin:0}p,span{color:#526b84;margin:6px 0 12px}.topics{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,200px),1fr));gap:12px;margin:14px 0}
button,a,textarea{background:var(--panel);color:inherit;border:1px solid #ccdaeb;border-radius:8px;font:inherit;padding:9px 14px}
button,a{cursor:pointer}button[aria-pressed=true]{color:#164fac;background:#eff6ff;border-color:#7fa5ed}.topics button{text-align:left;padding:15px}.topics span{display:block;font-size:13px;margin:5px 0}
textarea{width:100%;box-sizing:border-box}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f4f8fc;padding:14px;border-radius:8px;font:inherit}
.actions{margin-top:12px;display:flex;flex-wrap:wrap;gap:10px;align-items:center}a{background:#175cce;color:white;text-decoration:none}
</style>
