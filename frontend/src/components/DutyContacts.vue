<template>
  <section class="card duty-contacts">
    <header>
      <div>
        <h3>值班联系</h3>
        <p>联系人随排班轮换。修改电话和邮箱请前往值班排班，告警投递仍以规则绑定的通知渠道为准。</p>
      </div>
      <div class="dc-acts">
        <button :disabled="loading" @click="load">刷新</button>
        <button class="primary" @click="$emit('open')">{{ demo ? '查看排班' : '管理排班与联系方式' }}</button>
      </div>
    </header>
    <p v-if="demo" class="dc-note">体验站仅展示示例班次，不提供真实联系方式。</p>
    <div v-if="loading" class="dc-empty" role="status">正在读取排班…</div>
    <div v-else-if="failed" class="dc-err" role="alert">未能读取值班信息，请刷新重试。</div>
    <template v-else>
      <div v-if="shifts.length" class="ws-grid-2 dc-grid">
        <article class="dc-card" v-for="r in shifts" :key="r.id">
          <div class="dc-card-head">
            <h4>{{ r.name }}</h4>
            <span class="ws-pill">{{ today }}</span>
          </div>
          <div v-if="r.today_member" class="ws-kv dc-kv">
            <div><small>当班人</small><b>{{ r.today_member.name || '未填写' }}</b></div>
            <div><small>电话</small><span>{{ demo ? '示例隐藏' : r.today_member.phone || '未填写' }}</span></div>
            <div class="dc-span"><small>邮箱</small><span>{{ demo ? '示例隐藏' : r.today_member.email || '未填写' }}</span></div>
          </div>
          <p v-else class="dc-empty">当天尚未安排值班人员</p>
        </article>
      </div>
      <p v-else class="dc-empty">当前没有启用的班表。</p>
    </template>
  </section>
</template>
<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { api } from '../api'
defineProps<{ demo: boolean }>()
defineEmits(['open'])
const shifts = ref<any[]>([]), today = ref(''), loading = ref(false), failed = ref(false)
async function load() {
  loading.value = true; failed.value = false
  try {
    const v = await api.get('/api/duty/now')
    today.value = v.date
    shifts.value = v.rosters?.length ? v.rosters : v.on_duty ? [{ id: 0, name: v.roster || '当日排班', today_member: v.on_duty }] : []
  } catch { failed.value = true } finally { loading.value = false }
}
onMounted(load)
</script>
<style scoped>
.duty-contacts { padding: 18px 20px; }
header { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; flex-wrap: wrap; margin-bottom: 12px; }
h3 { font-size: 15px; font-weight: 650; margin: 0 0 3px; color: var(--text); }
p { margin: 0; color: var(--text-dim); font-size: 12.5px; line-height: 1.55; }
.dc-acts { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.dc-note {
  margin: 0 0 12px; padding: 9px 13px; border-radius: 8px;
  background: #eff5ff; border: 1px solid #d5e4fc; color: #2b4c7e; font-size: 12.5px;
}
.dc-grid { margin-top: 4px; }
.dc-card {
  border: 1px solid var(--border); border-radius: 10px;
  background: #f8fafd; padding: 14px 16px;
}
.dc-card-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 10px; flex-wrap: wrap; }
.dc-card-head h4 { margin: 0; font-size: 14px; font-weight: 650; color: var(--text); }
.dc-kv { margin: 0; background: var(--panel); }
.dc-span { grid-column: 1 / -1; }
.dc-empty { padding: 20px; text-align: center; background: #f5f8fd; border-radius: 9px; font-size: 13px; color: var(--text-dim); }
.dc-err { padding: 11px 14px; border-radius: 9px; background: #fdecea; color: #b4342d; font-size: 13px; }
</style>
