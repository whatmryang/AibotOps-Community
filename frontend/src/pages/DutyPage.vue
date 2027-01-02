<template>
  <div class="page">
    <div class="ws-head">
      <div class="ws-title">
        <h2>值班排班</h2>
        <span class="ws-pill" :class="now.on_duty?.name ? 'ok' : ''">{{ now.on_duty?.name ? '今日：' + now.on_duty.name : '暂无值班' }}</span>
      </div>
      <div class="ws-acts">
        <button @click="load">刷新</button>
        <button class="primary" @click="openRoster()" v-if="canManage">＋ 新建轮值组</button>
      </div>
    </div>

    <!-- 今日值班总览 -->
    <div class="card today-card" v-if="now.on_duty && now.on_duty.name">
      <div class="today-left">
        <div class="dim small">{{ now.date + ' · ' + now.roster }}<span v-if="now.overridden" class="tag orange">换班</span></div>
        <div class="today-name">{{ '今日值班：' + now.on_duty.name }}</div>
        <div class="today-contact dim">
          <span v-if="now.on_duty.phone" class="mono">{{ '电话 ' + now.on_duty.phone }}</span>
          <span v-if="now.on_duty.email">{{ '邮箱 ' + now.on_duty.email }}</span>
        </div>
      </div>
      <div class="today-right dim small">告警通知时可 @ 当日值班人；在 AI 控制台问「今天谁值班」也能实时查询。</div>
    </div>
    <div class="card today-card" v-else>
      <div class="dim">暂无启用的轮值表。点击右上「新建轮值组」创建（至少 2 名成员）。</div>
    </div>

    <div class="ws-tabs" role="tablist" aria-label="值班排班视图">
      <button type="button" role="tab" :class="{ on: view === 'rosters' }" :aria-selected="view === 'rosters'" @click="view = 'rosters'">
        轮值表与未来排班<span class="ws-cnt">{{ rosters.length }}</span>
      </button>
      <button type="button" role="tab" :class="{ on: view === 'overrides' }" :aria-selected="view === 'overrides'" @click="view = 'overrides'">
        临时替班管理<span class="ws-cnt">{{ totalOverrides }}</span>
      </button>
      <button v-if="canManage" type="button" role="tab" :class="{ on: view === 'reminder' }" :aria-selected="view === 'reminder'" @click="view = 'reminder'">
        每日值班提醒
      </button>
    </div>

    <!-- 轮值表与排班日历 -->
    <template v-if="view === 'rosters'">
      <div v-for="r in rosters" :key="r.id" class="card roster">
        <div class="r-head">
          <b>{{ r.name }}</b>
          <span class="tag" :class="r.rotation === 'day' ? 'blue' : 'purple'">{{ r.rotation === 'day' ? '按天轮' : '按周轮' }}</span>
          <span :class="['tag', r.enabled ? 'green' : 'gray']">{{ r.enabled ? '启用' : '停用' }}</span>
          <span class="dim small">{{ '起点 ' + r.start_date + ' · ' + r.members.length + ' 人' }}</span>
          <div class="r-acts">
            <button class="mini" @click="loadSchedule(r)">{{ scheduleFor === r.id ? '收起排班' : '排班预览' }}</button>
            <button class="mini primary" v-if="canManage" @click="openOvr(r)">安排替班</button>
            <button class="mini" v-if="canManage" @click="openRoster(r)">编辑</button>
            <button class="mini danger" v-if="canManage" @click="delRoster(r)">删除</button>
          </div>
        </div>
        <div class="r-members">
          <span v-for="(m, i) in r.members" :key="i" class="member-chip">
            {{ (i + 1) + '. ' + m.name }}<span v-if="m.phone" class="dim mono small">{{ ' ' + m.phone }}</span>
          </span>
        </div>
        <div v-if="scheduleFor === r.id" class="schedule">
          <div v-for="d in schedule" :key="d.date" class="sch-day" :class="{ today: d.date === now.date, ovr: d.overridden }">
            <div class="dim small">{{ d.date.slice(5) + ' 周' + d.weekday }}</div>
            <div class="sch-name">{{ d.member?.name || '-' }}<span v-if="d.overridden" class="tag orange">换</span></div>
          </div>
        </div>
      </div>
      <div v-if="!rosters.length" class="card empty dim">暂无轮值组</div>
    </template>

    <!-- 临时替班管理 -->
    <template v-else-if="view === 'overrides'">
      <div class="ws-table-card" v-if="allOverrides.length">
        <table>
          <thead><tr><th>轮值组</th><th>值班日期</th><th>代班人</th><th>联系电话</th><th>原因备注</th><th v-if="canManage">操作</th></tr></thead>
          <tbody>
            <tr v-for="item in allOverrides" :key="item.o.id">
              <td><b>{{ item.roster.name }}</b></td>
              <td class="mono small">{{ item.o.duty_date }}</td>
              <td>{{ item.o.member_name }}</td>
              <td class="mono small dim">{{ item.o.member_phone || '—' }}</td>
              <td class="dim small">{{ item.o.reason || '—' }}</td>
              <td v-if="canManage"><button class="mini danger" @click="delOverride(item.roster, item.o)">撤销</button></td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-else class="card empty dim">暂无临时替班记录。可在「轮值表与未来排班」点击「安排替班」新增。</div>
    </template>

    <!-- 每日提醒配置 -->
    <div v-else-if="view === 'reminder' && canManage" class="card rem-card">
      <div class="r-head">
        <b>每日值班提醒</b>
        <span class="dim small">每天定时把「今日值班 + 昨日告警摘要」推送到选定通知渠道</span>
        <div class="r-acts">
          <button class="mini" @click="testReminder" :disabled="reminderBusy">立即发送一次</button>
          <button class="mini primary" @click="saveReminder" :disabled="reminderBusy">保存配置</button>
        </div>
      </div>
      <div class="rem-form">
        <label class="chk-row"><input type="checkbox" v-model="remCfg.enabled" /> 启用每日提醒</label>
        <label class="chk-row">每天
          <input v-model.number="remCfg.hour" type="number" min="0" max="23" style="width:60px" /> 时
          <input v-model.number="remCfg.minute" type="number" min="0" max="59" style="width:60px" /> 分
        </label>
      </div>
      <div class="rem-chans">
        <span class="dim small">推送渠道：</span>
        <label v-for="c in channels" :key="c.id" class="chk-row">
          <input type="checkbox" :value="String(c.id)" v-model="remChanList" /> {{ c.name }}
        </label>
        <span v-if="!channels.length" class="dim small">（暂无渠道，请到监控中心 → 规则与静默添加）</span>
      </div>
      <div v-if="remMsg" class="rem-msg" :class="remMsg.ok ? 'green' : 'red'">{{ remMsg.text }}</div>
    </div>

    <!-- 三级替班弹窗 -->
    <div v-if="ovrRoster" class="ws-modal-mask" @click.self="ovrRoster = null">
      <div class="ws-modal">
        <div class="dlg">
          <h3>{{ '安排替班 · ' + ovrRoster.name }}</h3>
          <label class="fld">替班日期 <input v-model="ovrForm.date" type="date" /></label>
          <label class="fld">代班人姓名 * <input v-model="ovrForm.member_name" placeholder="请输入姓名" /></label>
          <label class="fld">联系电话 <input v-model="ovrForm.member_phone" placeholder="选填" /></label>
          <label class="fld">换班原因 <input v-model="ovrForm.reason" placeholder="如：调休 / 出差" /></label>
          <div class="modal-actions">
            <button @click="ovrRoster = null">取消</button>
            <button class="primary" @click="addOverride(ovrRoster)">确认安排</button>
          </div>
        </div>
      </div>
    </div>

    <!-- 轮值组编辑弹窗 -->
    <div v-if="showForm" class="ws-modal-mask" @click.self="showForm = false">
      <div class="ws-modal">
        <div class="dlg">
          <h3>{{ editing ? '编辑轮值组' : '新建轮值组' }}</h3>
          <label class="fld">名称 <input v-model="form.name" placeholder="如：运维一组值班" /></label>
          <div class="fld">
            <span>成员（按顺序轮转，至少 2 人）</span>
            <div v-for="(m, i) in form.members" :key="i" class="member-row">
              <input v-model="m.name" placeholder="姓名*" style="width:100px" />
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
            <label class="fld">起始日期（该日为第 1 人） <input v-model="form.start_date" type="date" /></label>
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
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { api } from '../api'
import { can } from '../auth'

const view = ref<'rosters' | 'overrides' | 'reminder'>('rosters')
const canManage = computed(() => can('monitor_manage'))
const rosters = ref<any[]>([])
const now = ref<any>({})
const schedule = ref<any[]>([])
const scheduleFor = ref<number | null>(null)
const overrides = ref<Record<number, any[]>>({})
const showForm = ref(false)
const editing = ref<any>(null)
const ovrRoster = ref<any>(null)
const err = ref('')

const todayStr = () => new Date(Date.now() + 8 * 3600 * 1000).toISOString().slice(0, 10)
const form = ref<any>({ name: '', members: [{ name: '', phone: '', email: '' }, { name: '', phone: '', email: '' }], rotation: 'day', start_date: todayStr(), enabled: true })
const ovrForm = ref<any>({ date: todayStr(), member_name: '', member_phone: '', reason: '' })

const allOverrides = computed(() => rosters.value.flatMap(r => (overrides.value[r.id] || []).map(o => ({ roster: r, o }))))
const totalOverrides = computed(() => allOverrides.value.length)

async function load() {
  try { now.value = await api.get('/api/duty/now') } catch { /* */ }
  rosters.value = await api.get('/api/duty/rosters')
  for (const r of rosters.value) {
    try { overrides.value[r.id] = await api.get(`/api/duty/rosters/${r.id}/overrides`) } catch { /* */ }
  }
}
function openRoster(r?: any) {
  editing.value = r || null; err.value = ''
  form.value = r
    ? { name: r.name, members: JSON.parse(JSON.stringify(r.members)), rotation: r.rotation, start_date: r.start_date, enabled: r.enabled }
    : { name: '', members: [{ name: '', phone: '', email: '' }, { name: '', phone: '', email: '' }], rotation: 'day', start_date: todayStr(), enabled: true }
  showForm.value = true
}
function openOvr(r: any) {
  ovrForm.value = { date: todayStr(), member_name: '', member_phone: '', reason: '' }
  ovrRoster.value = r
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
    duty_date: f.date, member_name: f.member_name, member_phone: f.member_phone, reason: f.reason,
  })
  ovrRoster.value = null
  await load()
  if (scheduleFor.value === r.id) {
    schedule.value = await api.get(`/api/duty/rosters/${r.id}/schedule?days=14`)
  }
}
async function delOverride(r: any, o: any) {
  if (!confirm(`撤销 ${o.duty_date} 的换班（${o.member_name}）？`)) return
  await api.del(`/api/duty/overrides/${o.id}`)
  await load()
}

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
    remMsg.value = { ok: true, text: '已保存，配置变更即时生效' }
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
.today-card { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; padding: 16px 20px; margin-bottom: 14px; border-color: #bfd4fa; background: linear-gradient(135deg, #f4f8ff, #ffffff); }
.today-name { font-size: 21px; font-weight: 700; margin: 4px 0; color: var(--text); }
.today-contact { display: flex; gap: 14px; font-size: 13px; flex-wrap: wrap; }
.today-right { max-width: 280px; text-align: right; line-height: 1.6; }
.roster { padding: 16px 18px; margin-bottom: 12px; }
.r-head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 14px; }
.r-acts { margin-left: auto; display: flex; gap: 6px; flex-wrap: wrap; }
.r-members { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 10px; }
.member-chip { border: 1px solid var(--border); border-radius: 999px; padding: 3px 12px; font-size: 12.5px; background: var(--bg-soft); }
.schedule { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 8px; margin-top: 14px; }
.sch-day { border: 1px solid var(--border); border-radius: 8px; padding: 8px 6px; text-align: center; background: #fbfcfe; }
.sch-day.today { border-color: var(--neon); background: var(--neon-dim); }
.sch-day.ovr { border-color: #f59e0b; background: #fffbeb; }
.sch-name { font-size: 13px; font-weight: 600; margin-top: 4px; }
.rem-card { padding: 18px 20px; display: flex; flex-direction: column; gap: 12px; }
.rem-form, .rem-chans { display: flex; gap: 14px; align-items: center; flex-wrap: wrap; font-size: 13px; }
.rem-form input[type=number] { background: var(--panel); border: 1px solid var(--control); color: var(--text); border-radius: 6px; padding: 4px 7px; }
.rem-msg { font-size: 12.5px; }
.rem-msg.green { color: #08724f; }
.rem-msg.red { color: var(--red); }
.dlg h3 { margin: 0 0 12px; font-size: 16px; }
.fld { display: flex; flex-direction: column; gap: 6px; font-size: 12.5px; color: var(--text-dim); margin-bottom: 12px; }
.fld input, .fld select { background: var(--panel); border: 1px solid var(--control); color: var(--text); border-radius: 6px; padding: 7px 10px; font-size: 13px; }
.member-row { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }
.member-row input { background: var(--panel); border: 1px solid var(--control); color: var(--text); border-radius: 6px; padding: 6px 9px; font-size: 12.5px; }
.grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.chk-row { display: inline-flex; align-items: center; gap: 6px; font-size: 12.5px; color: var(--text-dim); }
.modal-actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 12px; }
.err { color: var(--red); font-size: 12.5px; }
.empty { text-align: center; padding: 34px; font-size: 13px; }
.tag { font-size: 10.5px; padding: 2px 7px; border-radius: 4px; }
.tag.green { background: #e6f6ef; color: #08724f; }
.tag.gray { background: #eef2f7; color: var(--text-dim); }
.tag.blue { background: #ecf3ff; color: var(--neon); }
.tag.purple { background: #eef0fb; color: var(--purple); }
.tag.orange { background: #fff4e2; color: #a85a08; margin-left: 4px; }
.mini { padding: 3px 9px; font-size: 11.5px; }
.mini.danger { color: var(--red); }
.mini.primary { background: var(--neon); border-color: var(--neon); color: #fff; }
.mono { font-family: Consolas, monospace; }
.small { font-size: 11.5px; }
@media (max-width: 900px) { .schedule { grid-template-columns: repeat(4, minmax(0, 1fr)); } .today-right { text-align: left; } }
@media (max-width: 560px) { .schedule { grid-template-columns: repeat(2, minmax(0, 1fr)); } .grid2 { grid-template-columns: 1fr; } }
</style>
