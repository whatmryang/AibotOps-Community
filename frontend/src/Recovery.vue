<script setup>
import {ref,computed,onMounted,onUnmounted,watch} from 'vue'
defineEmits(['expert'])
const props=defineProps({request:Function,stamp:Function,hosts:Array})
const state=ref({items:[],plans:[]}),host=ref(0),page=ref(0),busy=ref(false),msg=ref(''),error=ref(''),draft=ref({}),dirty=ref(false)
const locked=computed(()=>busy.value||state.value.busy)
const linux=computed(()=>props.hosts.filter(x=>x.kind==='linux'))
const target=computed(()=>host.value?linux.value.find(x=>x.id===host.value)?.name:'控制台与安全中心')
function init(){
 const p=state.value.plans.find(x=>x.host===host.value)
 draft.value={host:host.value,hour:p?.hour??2,exercise:p?!!p.exercise:true,enabled:!!p?.enabled,revision:p?.revision||0}
 dirty.value=false
}
watch(host,init)
async function load(){
 try{const s=await props.request('recovery?page='+page.value);state.value=s;if(!dirty.value)init()}
 catch(e){error.value=e.message}
}
let clock
onMounted(()=>{load();clock=setInterval(()=>{if(!busy.value)load()},15000)})
onUnmounted(()=>clearInterval(clock))
const labels={backup:'立即备份',exercise:'恢复演练',verify:'完整性校验',restore:'隔离恢复',policy:'保存计划'}
async function act(kind,r){
 if(locked.value)return
 const desc={backup:'将 '+target.value+' 加密写入备份库。',restore:'解密到控制台数据卷内的新目录。不会覆盖现有文件。',exercise:'将备份解密到临时目录，检查内容后自动清理。',verify:'完整读取并核对文件与摘要。',policy:target.value+' · '+(draft.value.enabled?'每天 '+draft.value.hour+' 点（北京时间）备份。':'关闭每日计划。')}
 if(!confirm(desc[kind]+'\n'+(r?r.label+' · '+props.stamp(r.created)+'\n':'')+'确认'+labels[kind]+'？'))return
 msg.value=error.value='';busy.value=true
 try{
  if(kind==='policy'){await props.request('recovery','PUT',{...draft.value});dirty.value=false}
  else await props.request('recovery','POST',{kind,point:r?.id||'',host:r?.host??host.value,confirm:true})
  msg.value=labels[kind]+'已完成'+(kind==='exercise'?'，临时副本已清理。':'。')
  if(kind==='backup')page.value=0
 }catch(e){error.value=e.message}
 finally{await load();busy.value=false}
}
function bytes(n){return n<1048576?(n/1024).toFixed(1)+' KiB':(n/1048576).toFixed(1)+' MiB'}
</script>
<template>
<div class="backup">
 <div class="heading"><div><h1>容灾备份</h1><span>加密保存 · 回读校验 · 独立目录恢复</span></div><button @click="load" :disabled="busy">刷新</button></div>
 <p v-if="error" role="alert">{{error}}</p><p v-if="msg" role="status">{{msg}}</p>
 <p v-if="locked">任务执行中。大文件需要较长时间，页面断开后请先刷新记录。</p>
 <div class="grid">
 <section><h2>备份什么</h2>
 <select v-model="host" :disabled="locked" aria-label="备份来源">
  <option :value="0">控制台与安全中心</option>
  <option v-for="h in linux" :key="h.id" :value="h.id" :disabled="!state.source">{{h.name}} · Linux 目录</option>
 </select>
 <p v-if="host">只读取 {{state.source}} 中的普通文件。请先将稳定的业务导出文件放入该目录。</p>
 <p v-else>包括资产、监控历史、事件、WAF 策略和操作记录。口令、SSH 密钥和备份密钥需单独保管。</p>
 <button class="primary" :disabled="locked||!state.key||!target" @click="act('backup')">立即备份</button>
 </section>
 <section @change="dirty=true"><h2>每天自动备份</h2>
 <label><input v-model="draft.enabled" type="checkbox" :disabled="locked">开启每日计划</label>
 <label>北京时间<select v-model.number="draft.hour" :disabled="locked||!draft.enabled"><option v-for="n in 24" :key="n" :value="n-1">{{String(n-1).padStart(2,'0')}}:00</option></select></label>
 <label><input type="checkbox" v-model="draft.exercise" :disabled="locked||!draft.enabled">备份后自动恢复演练</label>
 <button @click="act('policy')" :disabled="locked||!dirty||!target||!state.key">保存计划</button>
 </section></div>
 <details><summary>第一次使用，如何防止整机故障时备份一起丢失？</summary>
 <p>默认保存在本机 backups 卷。将 CE_VAULT_PATH 配为独立存储的挂载目录，并将 data/backup.key 分开离线保管。切换存储前先迁移旧归档。备份不设固定容量上限，需自行监控空间并保留可用副本。</p>
 <p>需要备份 Linux 文件时，在部署端配置专用 CE_EXPORT_DIR。目录中仅放获准备份的文件。此功能不包含系统盘、实时数据库文件或裸机恢复。</p></details>
 <section><h2>恢复点</h2>
 <p v-if="!state.items.length">点击「立即备份」后，在这里选择「恢复演练」。系统会尝试读回备份，演练完成后清理临时文件。</p>
 <article v-for="r in state.items" :key="r.id">
 <div class="heading"><b>{{r.label}} · {{stamp(r.created)}}</b><strong :class="{bad:r.state==='failed'}">{{r.state==='failed'?'请检查':r.state==='running'?'进行中':r.tested?'演练或恢复通过':'回读通过'}}</strong></div>
 <small>{{r.files}} 个文件 · {{bytes(r.bytes)}} <span v-if="r.tested"> · 最近恢复验证 {{stamp(r.tested)}}</span></small>
 <button v-if="r.state==='failed'" @click="$emit('expert','recovery')">申请专家协助</button><p v-if="r.note">{{r.note}}</p><p v-if="r.restored">恢复目录 data/{{r.restored}}</p>
 <details v-if="r.sha"><summary>文件与校验值</summary><code>{{r.id}}.abv<br>SHA-256 {{r.sha}}</code></details>
 <footer v-if="r.sha"><button :disabled="locked" @click="act('verify',r)">校验</button><button :disabled="locked||r.state!=='ready'" @click="act('exercise',r)">恢复演练</button><button :disabled="locked||r.state!=='ready'" @click="act('restore',r)">隔离恢复</button></footer>
 </article>
 <footer v-if="page||state.more"><button :disabled="!page" @click="page--;load()">上一页</button><button :disabled="!state.more" @click="page++;load()">下一页</button></footer>
 </section>
</div>
</template>
<style scoped>
.backup .grid{gap:14px;margin:16px 0}.grid section{margin:0}.backup p{line-height:1.85}.backup section label{display:inline-flex;align-items:center;gap:7px;flex-wrap:wrap;margin:7px 14px 10px 0}.backup input{width:auto}.backup article{padding:12px 0;border-top:1px solid #dce5ee}.backup details{margin-top:8px;overflow-wrap:anywhere}.backup [role=status]{background:#def6ef;padding:10px;color:#07523e;border-radius:8px}
</style>
