<script setup lang="ts">
import { computed, ref, onMounted, onActivated, onDeactivated, watch } from 'vue'
import { api } from '../api'
import { featEnabled } from '../features'
const demo = import.meta.env.MODE === 'demo'
const rows = ref<any[]>([]), rules = ref<any[]>([]), editing = ref<any>(null), rule = ref<any>(), picked = ref<number[]>([])
const busy = ref(false), error = ref(''), note = ref(''), search = ref('')
const kinds: Record<string, string> = { feishu: '飞书', wecom: '企业微信', dingtalk: '钉钉', raw: '通用 Webhook', email: '邮件', aliyun: '阿里云短信', tencent: '腾讯云短信' }
const supported = computed(() => ['feishu', 'wecom', 'dingtalk', ...(featEnabled('advanced_channels') ? ['raw', 'email'] : []), ...(featEnabled('sms_alert') ? ['aliyun', 'tencent'] : [])])
const kind = (k: string) => k === 'email' ? 'email' : ['aliyun', 'tencent'].includes(k) ? 'sms' : 'webhook'
const provider = (c: any) => c.kind === 'email' ? 'email' : c.msg_type
const matches = computed(() => rows.value.filter(c => [c.name, c.recipient?.name, c.recipient?.phone, c.recipient?.email, kinds[provider(c)]].join(' ').toLowerCase().includes(search.value.trim().toLowerCase())))
const ids = (s: string) => (s || '').split(',').map(Number).filter(i => i > 0)
const receivers = (s: string) => ids(s).map(i => rows.value.find(c => c.id === i)?.name || '渠道已移除').join('、') || '未设置'
const enabled = computed(() => rows.value.filter(c => c.enabled))
const type = computed(() => kind(editing.value?.provider))
const blank = () => ({ ak: '', sk: '', sign_name: '', template_code: '', sdk_app_id: '', param_key: 'content', param_mode: 'title' })
let seq = 0, active = false

async function load() {
  const n = ++seq
  error.value = ''
  if (demo) {
    rows.value = [
      { id: 1, name: '一线值班群', kind: 'webhook', msg_type: 'feishu', enabled: true, recipient: { name: '值班运维', phone: '138 **** 0000', email: 'ops@example.invalid' } },
      { id: 2, name: '数据库组', kind: 'webhook', msg_type: 'wecom', enabled: true, recipient: { name: '数据库值班', email: 'db@example.invalid' } },
    ]
    rules.value = [
      { id: 1, name: '磁盘空间不足', channels: '1', enabled: true },
      { id: 2, name: '数据库连接异常', channels: '1,2', enabled: true },
    ]
    return
  }
  try {
    const [a, b] = await Promise.all([api.get('/api/monitor/channels'), api.get('/api/monitor/rules')])
    if (n === seq) { rows.value = a; rules.value = b }
  } catch { if (n === seq) error.value = '无法读取渠道或告警规则，请刷新。' }
}
function clear() { editing.value = null; rule.value = null; error.value = ''; note.value = '' }
function edit(c?: any) {
  if (demo || busy.value) return
  clear()
  editing.value = {
    id: c?.id, name: c?.name || '', enabled: c?.enabled ?? true, provider: c ? provider(c) : 'feishu', target: '', secret: '',
    recipient: { name: '', phone: '', email: '', ...c?.recipient }, extra: { ...blank(), ...c?.extra },
  }
}
function bind(r: any) {
  if (demo || busy.value) return
  clear(); rule.value = r; picked.value = ids(r.channels).filter(i => enabled.value.some(c => c.id === i))
}
watch(() => editing.value?.provider, (x, y) => {
  const f = editing.value
  if (f && x && y && x !== y) { f.target = ''; f.secret = ''; f.extra = blank() }
})
async function perform(fn: () => Promise<any>, text: string) {
  if (demo || busy.value) return
  busy.value = true; error.value = note.value = ''
  try { await fn(); clear(); note.value = text; await load() }
  catch (e: any) { error.value = e.message || '操作失败，请刷新核对' }
  finally { busy.value = false }
}
function save() {
  const f = editing.value
  if (!f || !f.name.trim()) return
  if (f.id && !f.enabled && rows.value.find(c => c.id === f.id)?.enabled && !confirm('停用后，所有关联规则将停止通过该渠道通知。确定停用？')) return
  const data = {
    kind: type.value, name: f.name.trim(), msg_type: f.provider === 'email' ? 'wecom' : f.provider, target: f.target.trim(), secret: f.secret, enabled: f.enabled,
    extra: { ...(type.value === 'sms' ? f.extra : {}), recipient: f.recipient },
  }
  perform(() => f.id ? api.put('/api/monitor/channels/' + f.id, data) : api.post('/api/monitor/channels', data), '已保存通知渠道。请核对下方规则的收件范围。')
}
function assign() {
  const r = rule.value
  if (!picked.value.length && !confirm('清空后，此规则不会通过主渠道通知。确认继续？')) return
  perform(() => api.put('/api/monitor/rules/' + r.id + '/recipients', { expected: r.channels || '', channel_ids: picked.value }), '已更新该规则的主通知渠道。')
}
function remove(c: any) { if (confirm('删除「' + c.name + '」？已关联的渠道需要先解除绑定。')) perform(() => api.del('/api/monitor/channels/' + c.id), '已删除渠道。') }
function test(c: any) {
  if (!confirm('确认向「' + c.name + '」发送一条真实测试消息？' + (c.kind === 'sms' ? '短信可能计费。' : ''))) return
  perform(async () => { const out = await api.post('/api/monitor/channels/' + c.id + '/test', {}); if (!out.ok) throw Error('测试失败，请到通知诊断查看原因。') }, '渠道已接受测试，请向收件人确认。')
}
function start() { if (!active) { active = true; load() } }
onMounted(start); onActivated(start); onDeactivated(() => { active = false; seq++; clear(); rows.value = []; rules.value = [] })
</script>
<template>
  <div class="notify">
    <div class="ws-strip notify-strip">
      <div><span>通知渠道</span><b>{{ rows.length }}</b></div>
      <div class="green"><span>已启用</span><b>{{ enabled.length }}</b></div>
      <div><span>关联规则</span><b>{{ rules.length }}</b></div>
    </div>
    <p class="notice" v-if="demo">只读样例 · 可查看收件人和告警规则的关联，体验站不发送消息。</p>
    <section class="card">
      <header>
        <div>
          <h3>通知人与联系方式</h3>
          <p>每条记录对应一个通知渠道。群机器人向群里发送消息，联系信息仅供值班人员联络。</p>
        </div>
        <div class="actions">
          <input v-model="search" aria-label="搜索通知人" placeholder="搜索通知人或渠道" />
          <button v-if="!demo" class="primary" :disabled="busy" @click="edit()">＋ 添加通知人</button>
        </div>
      </header>
      <p v-if="note" role="status">{{ note }}</p>
      <p v-if="error" role="alert">{{ error }} <button @click="load">刷新</button></p>
      <form v-if="editing && !demo" @submit.prevent="save">
        <fieldset :disabled="busy">
          <label>渠道名称<input v-model.trim="editing.name" maxlength="64" required placeholder="如一线值班群" /></label>
          <label>通知方式<select v-model="editing.provider" :disabled="!!editing.id"><option v-for="k in supported" :key="k" :value="k">{{ kinds[k] }}</option></select></label>
          <label>通知人或团队<input v-model.trim="editing.recipient.name" maxlength="48" placeholder="联系人姓名或班组" /></label>
          <label>联系电话<input v-model.trim="editing.recipient.phone" type="tel" maxlength="30" /></label>
          <label>联系邮箱<input v-model.trim="editing.recipient.email" type="email" maxlength="160" /></label>
          <label>{{ type === 'webhook' ? '机器人 Webhook 地址' : type === 'sms' ? '实际收件号码（逗号分隔）' : '实际收件邮箱' }}
            <input v-model="editing.target" maxlength="512" :type="type === 'webhook' ? 'password' : type === 'email' ? 'email' : 'text'" autocomplete="off" :required="!editing.id" :placeholder="editing.id ? '留空保留原目标' : type === 'webhook' ? 'https://…' : '请填写实际投递地址'" />
          </label>
          <label v-if="['feishu', 'dingtalk'].includes(editing.provider)">加签密钥<input type="password" autocomplete="new-password" v-model="editing.secret" placeholder="更换地址时请重新填写" /></label>
          <template v-if="type === 'sms'">
            <label v-for="key in ['ak', 'sk', 'sign_name', 'template_code', ...(editing.provider === 'tencent' ? ['sdk_app_id'] : ['param_key'])]" :key="key">{{ ({ ak: 'AccessKey ID', sk: 'AccessKey Secret', sign_name: '短信签名', template_code: '模板编号', sdk_app_id: '应用 ID', param_key: '参数名称' } as any)[key] }}
              <input :type="['ak', 'sk'].includes(key) ? 'password' : 'text'" autocomplete="off" v-model="editing.extra[key]" :required="!editing.id || !['ak', 'sk'].includes(key)" :placeholder="editing.id && ['ak', 'sk'].includes(key) ? '留空保留原凭据' : ''" />
            </label>
          </template>
          <label class="check"><input type="checkbox" v-model="editing.enabled" />启用渠道</label>
        </fieldset>
        <div class="actions"><button class="primary" :disabled="busy">保存渠道</button><button type="button" @click="clear" :disabled="busy">取消</button></div>
      </form>
      <div v-for="c in matches" :key="c.id" class="ch-row">
        <div class="ch-main">
          <strong>{{ c.name }}</strong>
          <div class="ch-tags">
            <span class="ch-kind" :class="'k-' + provider(c)">{{ kinds[provider(c)] }}</span>
            <span class="ch-state" :class="c.enabled ? 'on' : 'off'">{{ c.enabled ? '启用' : '已停用' }}</span>
          </div>
        </div>
        <div class="ch-contact">
          <b>{{ c.recipient?.name || '未填联系人' }}</b>
          <span class="dim small">{{ [c.recipient?.phone, c.recipient?.email].filter(Boolean).join(' · ') || '未填联系方式' }}</span>
        </div>
        <div class="actions" v-if="!demo && !editing && !rule">
          <button class="mini" :disabled="busy" @click="edit(c)">编辑</button>
          <button class="mini" :disabled="busy || !c.enabled" @click="test(c)">测试</button>
          <button class="mini danger" :disabled="busy" @click="remove(c)">删除</button>
        </div>
      </div>
      <p class="empty" v-if="!matches.length">{{ search ? '没有匹配的通知人' : '还没有通知渠道，先添加通知人，再关联告警规则。' }}</p>
    </section>

    <section class="card">
      <header>
        <div>
          <h3>告警规则与收件范围</h3>
          <p>选择触发告警时使用的主渠道。阈值、静默和升级通知在监控中心管理。</p>
        </div>
      </header>
      <p v-if="!rules.length" class="empty">请先在监控中心创建告警规则。</p>
      <template v-for="r in rules" :key="r.id">
        <div class="ch-row">
          <div>
            <strong>{{ r.name }}</strong>
            <span v-if="!r.enabled" class="ch-state off" style="margin-left:6px">停用</span>
          </div>
          <div class="ch-contact">
            <span>{{ receivers(r.channels) }}</span>
            <span v-if="r.escalate_channels" class="dim small">升级通知 · {{ receivers(r.escalate_channels) }}</span>
          </div>
          <button v-if="!demo && !rule && !editing" class="mini" @click="bind(r)" :disabled="busy || !rows.length">设置收件人</button>
        </div>
        <form v-if="rule?.id === r.id && !demo" @submit.prevent="assign">
          <p>仅启用的渠道可以接收通知。保存后会移除已停用的主渠道。</p>
          <div class="actions"><label class="check" v-for="c in enabled" :key="c.id"><input type="checkbox" v-model="picked" :value="c.id" />{{ c.name }} · {{ c.recipient?.name || kinds[provider(c)] }}</label></div>
          <div class="actions"><button class="primary" :disabled="busy">保存收件范围</button><button type="button" @click="clear" :disabled="busy">取消</button></div>
        </form>
      </template>
    </section>
  </div>
</template>
<style scoped>
.notify { line-height: 1.55; font-size: 13px; color: var(--text); overflow-wrap: anywhere; display: flex; flex-direction: column; gap: 14px; }
.notify-strip { margin: 0; }
section.card { padding: 18px 20px; margin: 0; }
h3 { font-size: 15px; font-weight: 650; margin: 0 0 3px; color: var(--text); }
p { color: var(--text-dim); margin: 0; font-size: 12.5px; }
header, .actions, .check { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
header { justify-content: space-between; gap: 12px; margin-bottom: 12px; }
input:not([type=checkbox]), select, button { box-sizing: border-box; background: var(--panel); font-size: 13px; color: var(--text); border: 1px solid var(--control); border-radius: 7px; padding: 6px 11px; max-width: 100%; min-height: 34px; }
button { cursor: pointer; }
button.mini { min-height: 30px; padding: 3px 10px; font-size: 12px; }
button.danger { color: #b4342d; border-color: #f3c4c0; background: #fff5f5; }
button:hover:not(:disabled) { border-color: #6b96e0; }
button:disabled { opacity: .5; cursor: default; }
.primary { background: var(--neon); border-color: var(--neon); color: #fff; }
.ch-row { display: grid; grid-template-columns: minmax(160px, 1fr) minmax(180px, 1.5fr) auto; align-items: center; gap: 12px; padding: 12px 0; border-top: 1px solid var(--line); }
.ch-main, .ch-contact { display: flex; flex-direction: column; gap: 4px; min-width: 0; }
.ch-tags { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; }
.ch-kind { font-size: 11px; font-weight: 600; padding: 1px 8px; border-radius: 4px; background: #eef3fb; color: #355070; }
.ch-kind.k-feishu { background: #e6f2ff; color: #1d5ed6; }
.ch-kind.k-wecom { background: #e6f6ef; color: #08724f; }
.ch-kind.k-dingtalk { background: #fff4e2; color: #9b540a; }
.ch-state { font-size: 11px; font-weight: 600; padding: 1px 7px; border-radius: 999px; }
.ch-state.on { background: #e6f6ef; color: #08724f; }
.ch-state.off { background: #fdecea; color: #b4342d; }
form, .notice, .empty, p[role] { background: #f5f8fd; border: 1px solid var(--line); padding: 13px 15px; border-radius: 9px; margin: 10px 0 0; }
.notice { margin: 0; background: #eff5ff; border-color: #d5e4fc; color: #2b4c7e; }
fieldset { margin: 0; padding: 0; border: 0; min-width: 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(min(210px, 100%), 1fr)); gap: 12px; }
label:not(.check) { display: grid; gap: 4px; min-width: 0; font-size: 12.5px; color: var(--text-dim); }
form .actions { margin-top: 12px; }
p[role=alert] { background: #fdecea; border-color: #f5c2be; color: #b4342d; }
p[role=status] { background: #e6f6ef; border-color: #b6e6d1; color: #08724f; }
@media(max-width:760px) {
  section.card { padding: 14px; }
  .ch-row { grid-template-columns: 1fr; gap: 7px; }
  .ch-row > button { justify-self: start; }
}
</style>
