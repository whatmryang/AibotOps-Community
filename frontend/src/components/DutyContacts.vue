<template>
 <section class="card duty-contacts">
  <header><h3>值班联系</h3><button :disabled="loading" @click="load">刷新</button><button class="primary" @click="$emit('open')">{{demo?'查看排班':'管理排班与联系方式'}}</button></header>
  <p>联系人随排班轮换。修改电话和邮箱请前往值班排班，告警投递仍以规则绑定的通知渠道为准。</p>
  <p v-if="demo">体验站仅展示示例班次，不提供真实联系方式。</p>
  <div v-if="loading" role="status">正在读取排班…</div>
  <div v-else-if="failed" role="alert">未能读取值班信息，请刷新重试。</div>
  <template v-else>
   <div class="roster" v-for="r in shifts" :key="r.id">
    <h4>{{r.name}} · {{today}}</h4>
    <dl v-if="r.today_member">
     <div><dt>当班人</dt><dd>{{r.today_member.name || '未填写'}}</dd></div>
     <div><dt>电话</dt><dd>{{demo?'示例隐藏':r.today_member.phone || '未填写'}}</dd></div>
     <div><dt>邮箱</dt><dd>{{demo?'示例隐藏':r.today_member.email || '未填写'}}</dd></div>
    </dl>
    <p v-else>当天尚未安排值班人员</p>
   </div>
   <p v-if="!shifts.length">当前没有启用的班表。</p>
  </template>
 </section>
</template>
<script setup lang="ts">
import {ref,onMounted} from 'vue'
import {api} from '../api'
defineProps<{demo:boolean}>()
defineEmits(['open'])
const shifts=ref<any[]>([]),today=ref(''),loading=ref(false),failed=ref(false)
async function load(){
 loading.value=true; failed.value=false
 try{
  const v=await api.get('/api/duty/now')
  today.value=v.date
  shifts.value=v.rosters?.length?v.rosters:v.on_duty?[{id:0,name:v.roster||'当日排班',today_member:v.on_duty}]:[]
 }catch{failed.value=true}finally{loading.value=false}
}
onMounted(load)
</script>
<style scoped>
header{display:flex;align-items:center;gap:8px;flex-wrap:wrap}h3{font-size:16px;margin-right:auto}
p,.roster,dt{margin:10px 0;color:var(--text-dim);font-size:13px;line-height:1.7}
.roster{border-top:1px solid var(--line);padding-top:16px;margin-top:20px}
h4,dd{color:var(--text);font-size:14px;overflow-wrap:anywhere}
dl{display:grid;gap:12px;grid-template-columns:1fr 1fr 1.5fr}
@media(max-width:650px){dl{display:block}dt{margin:8px 0 0}}
</style>
