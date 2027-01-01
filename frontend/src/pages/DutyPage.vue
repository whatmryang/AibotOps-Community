<template>
  <div class="page">
    <div class="top">
      <h2>值班排班</h2>
      <button class="primary" @click="openRoster()" v-if="canManage">＋ 新轮值表</button>
    </div>

    <!-- 今日值班大卡 -->
    <div class="card today-card" v-if="now.on_duty && now.on_duty.name">
      <div class="today-left">
        <div class="dim small">{{ now.date }} · {{ now.roster }}<span v-if="now.overridden" class="tag orange">换班</span></div>
        <div class="today-name">今日值班：{{ now.on_duty.name }}</div>
        <div class="today-contact dim">
          <span v-if="now.on_duty.phone" class="mono">电话 {{ now.on_duty.phone }}</span>
          <span v-if="now.on_duty.email">邮箱 {{ now.on_duty.email }}</span>
        </div>
      </div>
      <div class="today-right dim small">告警通知时可 @ 值班人；AI 对话问「今天谁值班」也能查到</div>
    </div>
    <div class="card today-card" v-else>
      <div class="dim">暂无启用的轮值表。点右上「＋ 新轮值表」创建（至少 2 名成员）</div>
    </div>

    <!-- 轮值表列表 -->
    <div v-for="r in rosters" :key="r.id" class="card roster">
      <div class="r-head">
        <b>{{ r.name }}</b>
        <span class="tag" :class="r.rotation === 'day' ? 'blue' : 'purple'">{{ r.rotation === 'day' ? '按天轮' : '按周轮' }}</span>
        <span :class="['tag', r.enabled ? 'green' : 'gray']">{{ r.enabled ? '启用' : '停用' }}</span>
        <span class="dim small">起点 {{ r.start_date }} · {{ r.members.length }} 人</span>
        <span class="right">
          <button class="mini" @click="loadSchedule(r)">排班预览</button>
          <button class="mini" @click="openRoster(r)" v-if="canManage">编辑</button>
          <button class="mini danger" @click="delRoster(r)" v-if="canManage">删除</button>
        </span>
      </div>
      <div class="r-members">
        <span v-for="(m, i) in r.members" :key="i" class="member-chip">
          {{ i + 1 }}. {{ m.name }}<span v-if="m.phone" class="dim mono small"> {{ m.phone }}</span>
        </span>
      </div>

      <!-- 排班预览 -->
      <div v-if="scheduleFor === r.id" class="schedule">
        <div v-for="d in schedule" :key="d.date" class="sch-day" :class="{ today: d.date === now.date, ovr: d.overridden }">
          <div class="dim small">{{ d.date.slice(5) }} 周{{ d.weekday }}</div>
          <div class="sch-name">{{ d.member?.name || '-' }}<span v-if="d.overridden" class="tag orange">换</span></div>
        </div>
      </div>

      <!-- 换班记录 + 新增 -->
      <div class="ovr-zone" v-if="canManage">
        <div class="ovr-form">
          <input v-model="ovrForm.date" type="date" />
          <input v-model="ovrForm.member_name" placeholder="代班人姓名*" style="width:110px" />
          <input v-model="ovrForm.member_phone" placeholder="电话" style="width:120px" />
          <input v-model="ovrForm.reason" placeholder="原因（可选）" style="width:150px" />
          <button class="mini primary" @click="addOverride(r)">＋ 换班</button>
        </div>
        <div class="ovr-list" v-if="overrides[r.id] && overrides[r.id].length">
          <span v-for="o in overrides[r.id]" :key="o.id" class="ovr-chip">
            {{ o.duty_date.slice(5) }} → {{ o.member_name }}
            <span class="dim" v-if="o.reason">({{ o.reason }})</span>
            <a class="ovr-del" @click="delOverride(r, o)">×</a>
          </span>
        </div>
      </div>
    </div>

    <!-- 每日提醒配置 -->
    <div class="card" v-if="canManage">
      <div class="r-head">
        <b>每日值班提醒</b>
        <span class="dim small">每天定时把「今日值班 + 昨日告警摘要」推到通知渠道</span>
        <span class="right">
          <button class="mini" @click="testReminder" :disabled="reminderBusy">立即发一次</button>
          <button class="mini primary" @click="saveReminder" :disabled="reminderBusy">保存配置</button>
        </span>
      </div>
      <div class="rem-form">
        <label class="chk-row"><input type="checkbox" v-model="remCfg.enabled" /> 启用</label>
        <label class="chk-row">每天
          <input v-model.number="remCfg.hour" type="number" min="0" max="23" style="width:56px" /> 时
          <input v-model.number="remCfg.minute" type="number" min="0" max="59" style="width:56px" /> 分
        </label>
        <span class="dim small">推送渠道：</span>
        <label v-for="c in channels" :key="c.id" class="chk-row">
          <input type="checkbox" :value="String(c.id)" v-model="remChanList" /> {{ c.name }}
        </label>
        <span v-if="!channels.length" class="dim small">（暂无渠道，到 监控中心→告警规则 页添加）</span>
      </div>
      <div v-if="remMsg" class="rem-msg" :class="remMsg.ok ? 'green' : 'red'">{{ remMsg.text }}</div>
    </div>

    <!-- 轮值表编辑弹窗 -->
    <div v-if="showForm" class="mask" @click.self="showForm = false">
      <div class="card modal">
        <h3>{{ editing ? '编辑' : '新' }}轮值表</h3>
        <label class="fld">名称 <input v-model="form.name" placeholder="如：运维一组值班" /></label>
        <div class="fld">
          <span>成员（按顺序轮转，至少2人）</span>
          <div v-for="(m, i) in form.members" :key="i" class="member-row">
            <input v-model="m.name" placeholder="姓名*" style="width:90px" />
            <input v-model="m.phone" placeholder="电话" style="width:130px" />
            <input v-model="m.email" placeholder="邮箱（可选）" style="flex:1" />
            <button class="mini danger" @click="form.members.splice(i, 1)" :disabled="form.members.length <= 2">×</button>
          </div>
          <button class="mini" @click="form.members.push({ name: '', phone: '', email: '' })">＋ 加成员</button>
        </div>
        <div class="grid2">
          <label class="fld">轮转周期
            <select v-model="form.rotation">
              <option value="day">按天</option><option value="week">按周</option>
            </select>
          </label>
          <label class="fld">起始日期（该日为第1人） <input v-model="form.start_date" type="date" /></label>
        </div>
        <label class="chk-row"><input type="checkbox" v-model="form.enabled" /> 启用</label>
        <div v-if="err" class="err">{{ err }}</div>
        <div class="modal-actions">
          <button @click="showForm = false">取消</button>
          <button class="primary" @click="saveRoster">保存</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { api } from '../api'
import { can } from '../auth'

const canManage = computed(() => can('monitor_manage'))
const rosters = ref<any[]>([])
const now = ref<any>({})
const schedule = ref<any[]>([])
const scheduleFor = ref<number | null>(null)
const overrides = ref<Record<number, any[]>>({})
const showForm = ref(false)
const editing = ref<any>(null)
const err = ref('')

const todayStr = () => {
  const d = new Date(Date.now() + 8 * 3600 * 1000)
  return d.toISOString().slice(0, 10)
}
const form = ref<any>({ name: '', members: [{ name: '', phone: '', email: '' }, { name: '', phone: '', email: '' }], rotation: 'day', start_date: todayStr(), enabled: true })
const ovrForm = ref<any>({ date: todayStr(), member_name: '', member_phone: '', reason: '' })

async function load() {
  try { now.value = await api.get('/api/duty/now') } catch { /* */ }
  rosters.value = await api.get('/api/duty/rosters')
  for (const r of rosters.value) {
    try { overrides.value[r.id] = await api.get(`/api/duty/rosters/${r.id}/overrides`) } catch { /* */ }
  }
}

function openRoster(r?: any) {
  editing.value = r || null
  err.value = ''
  form.value = r
    ? { name: r.name, members: JSON.parse(JSON.stringify(r.members)), rotation: r.rotation, start_date: r.start_date, enabled: r.enabled }
    : { name: '', members: [{ name: '', phone: '', email: '' }, { name: '', phone: '', email: '' }], rotation: 'day', start_date: todayStr(), enabled: true }
  showForm.value = true
}

async function saveRoster() {
  const f = form.value
  const members = f.members.filter((m: any) => m.name.trim())
  if (!f.name.trim()) { err.value = '名称必填'; return }
  if (members.length < 2) { err.value = '至少 2 名成员'; return }
  const body = { name: f.name, members, rotation: f.rotation, start_date: f.start_date, enabled: f.enabled }
  try {
    if (editing.value) await api.put(`/api/duty/rosters/${editing.value.id}`, body)
    else await api.post('/api/duty/rosters', body)
    showForm.value = false
    await load()
  } catch (e: any) { err.value = e.message }
}

async function delRoster(r: any) {
  if (!confirm(`删除轮值表「${r.name}」及全部换班记录？`)) return
  await api.del(`/api/duty/rosters/${r.id}`)
  await load()
}

async function loadSchedule(r: any) {
  if (scheduleFor.value === r.id) { scheduleFor.value = null; return }
  schedule.value = await api.get(`/api/duty/rosters/${r.id}/schedule?days=14`)
  scheduleFor.value = r.id
}

async function addOverride(r: any) {
  const f = ovrForm.value
  if (!f.member_name.trim()) { alert('代班人姓名必填'); return }
  await api.post(`/api/duty/rosters/${r.id}/overrides`, {
    duty_date: f.date, member_name: f.member_name, member_phone: f.member_phone, reason: f.reason })
  f.member_name = ''; f.member_phone = ''; f.reason = ''
  await load()
  if (scheduleFor.value === r.id) await loadSchedule(r)
}

async function delOverride(r: any, o: any) {
  if (!confirm(`撤销 ${o.duty_date} 的换班（${o.member_name}）？`)) return
  await api.del(`/api/duty/overrides/${o.id}`)
  await load()
  if (scheduleFor.value === r.id) await loadSchedule(r)
}

// ---- 每日提醒 ----
const remCfg = ref<any>({ enabled: false, hour: 9, minute: 0, channels: '' })
const remChanList = ref<string[]>([])
const channels = ref<any[]>([])
const reminderBusy = ref(false)
const remMsg = ref<any>(null)

async function loadReminder() {
  try {
    remCfg.value = await api.get('/api/duty/reminder')
    remChanList.value = (remCfg.value.channels || '').split(',').filter((x: string) => x)
  } catch { /* */ }
  try { channels.value = await api.get('/api/monitor/channels') } catch { channels.value = [] }
}
async function saveReminder() {
  reminderBusy.value = true; remMsg.value = null
  try {
    await api.put('/api/duty/reminder', { ...remCfg.value, channels: remChanList.value.join(',') })
    remMsg.value = { ok: true, text: '已保存，配置变更即时生效（重排调度）' }
  } catch (e: any) { remMsg.value = { ok: false, text: e.message } }
  finally { reminderBusy.value = false }
}
async function testReminder() {
  reminderBusy.value = true; remMsg.value = null
  try {
    const r = await api.post('/api/duty/reminder/test', {})
    if (r.skipped) remMsg.value = { ok: false, text: '未发送：' + (({ disabled: '提醒未启用', no_channels: '未选渠道', no_roster: '无启用轮值表' } as Record<string, string>)[r.skipped] || r.skipped) }
    else remMsg.value = { ok: true, text: '已发送：' + (r.sent || []).join('; ') }
  } catch (e: any) { remMsg.value = { ok: false, text: e.message } }
  finally { reminderBusy.value = false }
}

onMounted(() => { load(); loadReminder() })
</script>

<style scoped>
.top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
.today-card { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;
  border-color: rgba(96,165,250,.4); background: rgba(96,165,250,.05); }
.today-name { font-size: 22px; font-weight: 700; margin: 6px 0; }
.today-contact { display: flex; gap: 14px; font-size: 13px; }
.today-right { max-width: 260px; text-align: right; line-height: 1.7; }
.roster { margin-bottom: 12px; }
.r-head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 13.5px; }
.r-head .right { margin-left: auto; display: flex; gap: 5px; }
.r-members { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 9px; }
.member-chip { border: 1px solid var(--border); border-radius: 14px; padding: 3px 12px; font-size: 12.5px; background: var(--bg-soft); }
.schedule { display: grid; grid-template-columns: repeat(7, 1fr); gap: 6px; margin-top: 12px; }
.sch-day { border: 1px solid var(--border); border-radius: 8px; padding: 6px 8px; text-align: center; }
.sch-day.today { border-color: var(--neon); background: var(--neon-dim); }
.sch-day.ovr { border-color: rgba(251,146,60,.5); }
.sch-name { font-size: 13px; font-weight: 600; margin-top: 3px; }
.ovr-zone { margin-top: 12px; border-top: 1px dashed var(--border); padding-top: 10px; }
.ovr-form { display: flex; gap: 7px; align-items: center; flex-wrap: wrap; }
.ovr-form input { background: var(--panel); border: 1px solid var(--control); color: var(--text); border-radius: 6px; padding: 5px 9px; font-size: 12.5px; }
.ovr-list { display: flex; gap: 7px; flex-wrap: wrap; margin-top: 8px; }
.ovr-chip { border: 1px solid rgba(251,146,60,.4); background: rgba(251,146,60,.06); border-radius: 12px;
  padding: 2px 10px; font-size: 12px; color: var(--text-dim); }
.ovr-del { margin-left: 6px; color: var(--red); cursor: pointer; font-weight: 700; }
.mask { position: fixed; inset: 0; background: rgba(5,8,15,.75); display: flex;
  align-items: center; justify-content: center; z-index: 50; }
.mask .modal { width: 560px; max-width: 94vw; max-height: 90vh; overflow-y: auto; padding: 22px; }
.mask .modal h3 { margin-bottom: 12px; font-size: 15px; }
.fld { display: flex; flex-direction: column; gap: 6px; font-size: 12.5px; color: var(--text-dim); margin-bottom: 12px; }
.fld input, .fld select { background: var(--panel); border: 1px solid var(--control); color: var(--text);
  border-radius: 6px; padding: 7px 10px; font-size: 13px; }
.member-row { display: flex; gap: 6px; align-items: center; margin-bottom: 6px; }
.member-row input { background: var(--panel); border: 1px solid var(--control); color: var(--text); border-radius: 6px; padding: 6px 9px; font-size: 12.5px; }
.grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.chk-row { display: flex; align-items: center; gap: 6px; font-size: 12.5px; color: var(--text-dim); margin-bottom: 8px; }
.modal-actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 14px; }
.err { color: var(--red); font-size: 12.5px; margin-top: 8px; }
.tag { font-size: 10px; padding: 1px 7px; border-radius: 4px; }
.tag.green { background: rgba(19,157,109,.15); color: var(--green); }
.tag.gray { background: var(--border); color: var(--text-dim); }
.tag.blue { background: rgba(96,165,250,.15); color: var(--neon); }
.tag.purple { background: rgba(83,101,181,.15); color: var(--purple); }
.tag.orange { background: rgba(251,146,60,.15); color: var(--yellow); margin-left: 4px; }
.mini { padding: 2px 9px; font-size: 11px; }
.mini.danger { color: var(--red); }
.mini.primary { background: linear-gradient(135deg, #2563eb, #1d4ed8); border-color: #3b82f6; color: #fff; }
.mono { font-family: Consolas, monospace; }
.small { font-size: 11px; }
.rem-form { display: flex; gap: 12px; align-items: center; flex-wrap: wrap; margin-top: 10px; font-size: 12.5px; }
.rem-form input[type=number] { background: var(--panel); border: 1px solid var(--control); color: var(--text);
  border-radius: 6px; padding: 4px 7px; font-size: 12.5px; }
.rem-msg { margin-top: 9px; font-size: 12.5px; }
.rem-msg.green { color: var(--green); }
.rem-msg.red { color: var(--red); }
</style>
