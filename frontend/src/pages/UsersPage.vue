<template>
  <div class="page">
    <div class="ws-head">
      <div class="ws-title">
        <h2>用户管理</h2>
        <span v-if="view==='list' && !loading" class="ws-pill">{{ '共 ' + total + ' 人' }}</span>
        <span v-else-if="view==='matrix'" class="ws-pill">{{ (roles.length || 4) + ' 类角色 · ' + (all.length || 14) + ' 项权限' }}</span>
        <span v-else-if="view==='orgs' && orgsRef?.orgs" class="ws-pill">{{ '共 ' + orgsRef.orgs.length + ' 个租户' }}</span>
        <span class="ws-sub">统一管理平台登录账号、角色权限矩阵与多租户资源配额。</span>
      </div>
      <div class="ws-acts">
        <template v-if="view==='list'">
          <button @click="load(num)" :disabled="loading">刷新</button>
          <button v-if="!demo" class="primary" @click="openCreate">＋ 新建用户</button>
        </template>
        <template v-else-if="view==='orgs' && showOrgsTab">
          <button @click="orgsRef?.load()" :disabled="orgsRef?.loading">刷新</button>
          <button class="primary" @click="orgsRef?.openEdit(null)">＋ 新建租户</button>
        </template>
      </div>
    </div>

    <div class="ws-tabs" role="tablist" aria-label="用户管理视图">
      <button type="button" role="tab" :class="{ on: view==='list' }" :aria-selected="view==='list'" @click="view='list'">用户列表</button>
      <button type="button" role="tab" :class="{ on: view==='matrix' }" :aria-selected="view==='matrix'" @click="view='matrix'">角色权限对比</button>
      <button v-if="showOrgsTab" type="button" role="tab" :class="{ on: view==='orgs' }" :aria-selected="view==='orgs'" @click="view='orgs'">租户与配额</button>
    </div>

    <div v-if="demo && view!=='orgs'" class="iam-note">只读样例 · 自建实例的管理员可创建用户、调整角色、重置密码和停用账号。</div>
    <div v-if="error && view!=='orgs'" class="iam-alert err" role="alert"><span>{{ error }}</span><button @click="load(num)">重试</button></div>
    <div v-if="notice && view!=='orgs'" class="iam-alert ok" role="status">{{ notice }}</div>

    <!-- Tab 3: 租户与配额 -->
    <OrgsPage v-if="view==='orgs' && showOrgsTab" ref="orgsRef" embedded class="ws-embedded" />

    <!-- Tab 2: 角色权限对比（分组 RBAC 矩阵） -->
    <template v-else-if="view==='matrix'">
      <div class="ws-toolbar">
        <span class="dim small">当前内置权限 · 平台全局配置仅限平台管理员。实际操作还受组织范围和产品版本约束。</span>
        <div class="ws-spacer">
          <label class="iam-chk"><input type="checkbox" v-model="diffOnly" /> 仅看所选角色的差异</label>
          <template v-if="diffOnly">
            <select v-model="left"><option v-for="r in roles" :key="r.role" :value="r.role">{{ r.label }}</option></select>
            <span class="dim small">与</span>
            <select v-model="right"><option v-for="r in roles" :key="r.role" :value="r.role">{{ r.label }}</option></select>
          </template>
        </div>
      </div>
      <div class="ws-table-card">
        <table class="iam-matrix">
          <thead>
            <tr>
              <th>权限项</th>
              <th v-for="r in columns" :key="r.role" class="iam-center">
                <span class="iam-role-head"><i :class="['iam-dot', 'rd-' + r.role]"></i>{{ r.label }}<span class="ws-cnt">{{ r.perms.length }}</span></span>
              </th>
            </tr>
          </thead>
          <tbody>
            <template v-for="g in matrixGroups" :key="g.id">
              <tr class="iam-group-row">
                <td :colspan="columns.length + 1">{{ g.label }}</td>
              </tr>
              <tr v-for="k in g.keys" :key="k">
                <td>
                  <div class="iam-perm-cell">
                    <b>{{ $ui(names[k] || k) }}</b>
                    <code class="mono dim">{{ k }}</code>
                  </div>
                </td>
                <td v-for="r in columns" :key="r.role" class="iam-center">
                  <span v-if="r.perms.includes(k)" class="iam-allow">✓ 允许</span>
                  <span v-else class="dim">—</span>
                </td>
              </tr>
            </template>
          </tbody>
        </table>
        <div v-if="!keys.length" class="dim empty">当前所选角色无权限差异</div>
      </div>
    </template>

    <!-- Tab 1: 用户列表 -->
    <template v-else>
      <div class="iam-role-grid">
        <button
          v-for="r in roles"
          :key="r.role"
          type="button"
          class="iam-role-card"
          :class="['rc-' + r.role, { selected: role === r.role }]"
          @click="toggleRole(r.role)"
        >
          <div class="iam-rc-top">
            <span class="iam-rc-name"><i :class="['iam-dot', 'rd-' + r.role]"></i><b>{{ r.label }}</b></span>
            <span class="iam-rc-cnt">{{ r.perms.length + ' 项权限' }}</span>
          </div>
          <p>{{ roleText[r.role] || '' }}</p>
        </button>
      </div>

      <form class="ws-toolbar" @submit.prevent="load()">
        <input class="ws-search" v-model.trim="q" placeholder="搜索用户名或邮箱" type="search" />
        <select v-model="role" @change="load()">
          <option value="">全部角色</option>
          <option v-for="r in roles" :key="r.role" :value="r.role">{{ r.label }}</option>
        </select>
        <select v-model="state" @change="load()">
          <option value="">全部状态</option>
          <option value="enabled">启用</option>
          <option value="disabled">已停用</option>
          <option value="unverified">邮箱未验证</option>
          <option value="never">从未登录</option>
        </select>
        <input v-if="platform && featEnabled('multitenant')" type="number" min="1" v-model="org" placeholder="组织编号" style="width:110px" />
        <button type="submit">查询</button>
        <button v-if="hasFilter" type="button" @click="resetFilters">重置</button>
        <div class="ws-spacer"><span class="dim small">{{ loading ? '加载中…' : '共 ' + total + ' 人' }}</span></div>
      </form>

      <div class="ws-table-card">
        <table class="iam-table">
          <thead>
            <tr>
              <th>用户账号</th>
              <th>角色与归属</th>
              <th>账号来源</th>
              <th>状态</th>
              <th>最近登录</th>
              <th class="iam-act-col">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="u in users" :key="u.id" class="ws-row-click" @click="inspectUser(u)">
              <td>
                <div class="iam-user-cell">
                  <span :class="['iam-avatar', 'av-' + u.role]">{{ (u.username || 'U')[0].toUpperCase() }}</span>
                  <div class="iam-user-meta">
                    <div class="iam-user-name">
                      <b>{{ u.username }}</b>
                      <span v-if="u.id === me?.id" class="tag blue">我</span>
                      <span v-if="!u.email_verified" class="tag warn">未验证</span>
                    </div>
                    <div class="dim small">{{ u.email }}</div>
                  </div>
                </div>
              </td>
              <td>
                <div class="iam-role-col">
                  <span :class="['iam-role-pill', 'rp-' + u.role]">{{ label(u.role) }}</span>
                  <span v-if="featEnabled('multitenant')" class="dim small">{{ '组织 #' + u.org_id }}</span>
                </div>
              </td>
              <td class="dim small">{{ u.source === 'cnaibot' ? '导入账号' : '本地账号' }}</td>
              <td>
                <span class="iam-state" :class="u.is_active ? 'on' : 'off'">
                  <i></i>{{ u.is_active ? '启用' : '已停用' }}
                </span>
              </td>
              <td class="dim small mono">{{ u.last_login_at ? fmt(u.last_login_at) : '从未登录' }}</td>
              <td class="iam-act-col" @click.stop>
                <button type="button" class="mini" @click="inspectUser(u)">权限详情</button>
                <template v-if="!demo">
                  <button type="button" class="mini" v-if="editable(u)" @click="plan(u, 'role')">改角色</button>
                  <button type="button" class="mini" v-if="editable(u) || me?.id === u.id" @click="plan(u, 'reset')">重置密码</button>
                  <button type="button" class="mini" v-if="editable(u)" @click="plan(u, 'active')">{{ u.is_active ? '停用' : '启用' }}</button>
                  <button type="button" class="mini" @click="trace(u)">变更记录</button>
                  <button type="button" class="mini danger" v-if="editable(u) && !u.is_active && u.source !== 'cnaibot'" @click="plan(u, 'delete')">删除</button>
                </template>
              </td>
            </tr>
          </tbody>
        </table>
        <div class="dim empty" v-if="!loading && !error && !users.length">没有符合条件的用户</div>
        <div class="iam-pager">
          <span class="dim small">{{ '第 ' + num + ' 页' }}</span>
          <div class="iam-pager-btns">
            <button :disabled="loading || num <= 1" @click="load(num - 1)">上一页</button>
            <button :disabled="loading || num * 30 >= total" @click="load(num + 1)">下一页</button>
          </div>
        </div>
      </div>
    </template>

    <!-- 三级右侧用户权限详情抽屉 -->
    <WsDrawer
      :open="!!inspecting"
      :title="inspecting?.username || ''"
      :subtitle="inspecting?.email || ''"
      @close="inspecting = null"
    >
      <template #badge>
        <span v-if="inspecting" :class="['iam-role-pill', 'rp-' + inspecting.role]">{{ label(inspecting.role) }}</span>
        <span v-if="inspecting" :class="['tag', inspecting.is_active ? 'green' : 'red']">{{ inspecting.is_active ? '启用' : '已停用' }}</span>
      </template>
      <template v-if="inspecting">
        <section class="ws-drawer-sec">
          <h4>账号信息</h4>
          <div class="ws-kv">
            <div><small>账号 ID</small><span class="mono">#{{ inspecting.id }}</span></div>
            <div><small>当前角色</small><b>{{ label(inspecting.role) }}</b></div>
            <div><small>所属组织</small><span class="mono">{{ '组织 #' + inspecting.org_id }}</span></div>
            <div><small>账号来源</small><span>{{ inspecting.source === 'cnaibot' ? '导入账号' : '本地账号' }}</span></div>
            <div><small>邮箱验证</small><span>{{ inspecting.email_verified ? '已验证' : '未验证' }}</span></div>
            <div><small>最近登录</small><span class="mono">{{ inspecting.last_login_at ? fmt(inspecting.last_login_at) : '从未登录' }}</span></div>
          </div>
        </section>

        <section class="ws-drawer-sec">
          <div class="ws-drawer-sec-head">
            <b>生效权限清单</b>
            <span class="ws-pill">{{ perms(inspecting.role).length + ' / ' + all.length + ' 项已授权' }}</span>
          </div>
          <div class="iam-perm-domains">
            <div v-for="g in drawerPermGroups" :key="g.id" class="iam-perm-domain">
              <div class="iam-pd-head">{{ g.label }}</div>
              <div class="iam-pd-list">
                <div v-for="k in g.keys" :key="k" class="iam-pd-item" :class="{ on: perms(inspecting.role).includes(k) }">
                  <span class="iam-pd-ico">{{ perms(inspecting.role).includes(k) ? '✓' : '—' }}</span>
                  <div class="iam-pd-txt">
                    <b>{{ $ui(names[k] || k) }}</b>
                    <code class="mono">{{ k }}</code>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>
      </template>
      <template #footer>
        <template v-if="inspecting && !demo">
          <button @click="trace(inspecting)">变更记录</button>
          <button v-if="editable(inspecting)" @click="planFromDrawer(inspecting, 'role')">改角色</button>
          <button v-if="editable(inspecting) || me?.id === inspecting.id" @click="planFromDrawer(inspecting, 'reset')">重置密码</button>
          <button v-if="editable(inspecting)" @click="planFromDrawer(inspecting, 'active')">{{ inspecting.is_active ? '停用' : '启用' }}</button>
          <button v-if="editable(inspecting) && !inspecting.is_active && inspecting.source !== 'cnaibot'" class="iam-danger-btn" @click="planFromDrawer(inspecting, 'delete')">删除</button>
        </template>
        <button class="primary" @click="inspecting = null">关闭</button>
      </template>
    </WsDrawer>

    <!-- 角色/密码/状态/删除弹窗 -->
    <div v-if="target" class="ws-modal-mask" @click.self="close">
      <div class="ws-modal iam-modal" role="dialog" aria-modal="true">
        <div class="iam-modal-head">
          <h3>{{ verbs[verb] }} · {{ target.username }}</h3>
          <button type="button" class="ws-drawer-x" aria-label="关闭" @click="close">×</button>
        </div>
        <p class="dim small iam-modal-sub">{{ '组织 #' + target.org_id }} · 当前角色：<b>{{ label(target.role) }}</b></p>
        <template v-if="verb==='role'">
          <label class="iam-fld">新角色
            <select v-model="next">
              <option v-for="r in choices" :key="r.role" :value="r.role">{{ r.label }}</option>
            </select>
          </label>
          <div class="iam-diff-box">
            <div class="iam-diff add"><b>新增权限</b><span>{{ difference(next, target.role) }}</span></div>
            <div class="iam-diff del"><b>收回权限</b><span>{{ difference(target.role, next) }}</span></div>
          </div>
          <p class="dim small">保存后按新角色校验后续请求。已打开的终端不会自动断开。</p>
        </template>
        <template v-else-if="verb==='reset'">
          <label class="iam-fld">新密码<input type="password" autocomplete="new-password" v-model="pw" maxlength="128" placeholder="10 至 128 位" /></label>
          <label class="iam-fld">再次输入<input type="password" autocomplete="new-password" v-model="repeat" placeholder="请再次输入新密码" /></label>
          <p class="dim small">重置密码不会主动注销已登录会话。</p>
        </template>
        <label v-else-if="verb==='delete'" class="iam-fld">删除无法撤销，请输入用户名确认<input v-model="confirmName" /></label>
        <p v-else class="iam-confirm-txt">{{ target.is_active ? '停用后将拒绝新的登录和受保护接口请求。' : '确认恢复该账号的访问权限？' }}</p>
        <div class="iam-alert err" v-if="problem" role="alert">{{ problem }}</div>
        <div class="iam-modal-act">
          <button :disabled="busy" @click="close">取消</button>
          <button class="primary" :disabled="busy || invalid" @click="commit">确认{{ verbs[verb] }}</button>
        </div>
      </div>
    </div>

    <!-- 新建用户弹窗 -->
    <div class="ws-modal-mask" v-if="showCreate" @click.self="close">
      <div class="ws-modal iam-modal" role="dialog" aria-modal="true">
        <div class="iam-modal-head">
          <h3>新建用户</h3>
          <button type="button" class="ws-drawer-x" aria-label="关闭" @click="close">×</button>
        </div>
        <p class="dim small iam-modal-sub">{{ '新用户将加入当前组织 #' + (me?.org_id || 1) }}</p>
        <template v-if="!createdPw">
          <div class="iam-form-grid">
            <label class="iam-fld">用户名<input v-model="form.username" placeholder="3-20 字符" /></label>
            <label class="iam-fld">邮箱<input v-model="form.email" type="email" placeholder="user@example.com" /></label>
            <label class="iam-fld iam-span-2">初始密码<input v-model="form.password" type="password" autocomplete="new-password" maxlength="128" placeholder="10 位起，留空自动生成（随创建响应返回一次）" /></label>
            <label class="iam-fld iam-span-2">角色
              <select v-model="form.role">
                <option v-for="r in choices" :key="r.role" :value="r.role">{{ r.label }}（{{ r.perms.length + ' 项权限' }}）</option>
              </select>
            </label>
            <label class="iam-chk iam-span-2"><input type="checkbox" v-model="form.send_verify" /> 发送邮箱验证邮件</label>
          </div>
        </template>
        <div v-if="problem" class="iam-alert err" role="alert">{{ problem }}</div>
        <div v-if="createdPw" class="created-pw">
          创建成功。{{ emailNote }}
          <div v-if="createdPw !== 'manual'" class="created-pw-row">
            <button type="button" class="mini" @click="reveal = !reveal">{{ reveal ? '隐藏密码' : '查看初始密码（关闭后不可查看）' }}</button>
            <code v-if="reveal" class="mono">{{ createdPw }}</code>
          </div>
        </div>
        <div class="iam-modal-act">
          <button @click="close" :disabled="busy">关闭</button>
          <button class="primary" v-if="!createdPw" @click="doCreate" :disabled="busy || !form.username || !form.email">创建</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onActivated, onDeactivated } from 'vue'
import { featEnabled } from '../features'
import { api } from '../api'
import { auth, isPlatformAdmin } from '../auth'
import OrgsPage from './OrgsPage.vue'
import WsDrawer from '../components/WsDrawer.vue'

const demo = import.meta.env.MODE === 'demo'
const samples = demo ? {
  roles: [
    { role: 'admin', label: '管理员', perms: ['asset_manage', 'cron_manage', 'exec_approve', 'exec_submit', 'file_write', 'kb_write', 'monitor_manage', 'report_manage', 'service_manage', 'settings_manage', 'term_open', 'user_manage', 'vuln_manage', 'waf_manage'] },
    { role: 'operator', label: '运维', perms: ['asset_manage', 'cron_manage', 'exec_approve', 'exec_submit', 'file_write', 'kb_write', 'monitor_manage', 'report_manage', 'service_manage', 'term_open', 'vuln_manage', 'waf_manage'] },
    { role: 'dev', label: '开发', perms: ['exec_submit', 'file_write', 'kb_write', 'term_open'] },
    { role: 'viewer', label: '只读', perms: [] },
  ],
  all_perms: ['asset_manage', 'exec_submit', 'exec_approve', 'file_write', 'term_open', 'monitor_manage', 'waf_manage', 'cron_manage', 'vuln_manage', 'report_manage', 'service_manage', 'kb_write', 'user_manage', 'settings_manage'],
} : null

const users = ref<any[]>([])
const roles = ref<any[]>([])
const q = ref('')
const busy = ref(false)
const showCreate = ref(false)
const createdPw = ref('')
const form = ref<any>({ username: '', email: '', password: '', role: 'viewer', send_verify: true })
const me = computed(() => auth.user), platform = computed(() => isPlatformAdmin())
const fmt = (t: string) => new Date(t + 'Z').toLocaleString('zh-CN', { hour12: false })
const names: Record<string, string> = {
  asset_manage: '资产管理', exec_submit: '提交任务', exec_approve: '审批任务',
  file_write: '文件写入', term_open: 'Web 终端', monitor_manage: '监控告警',
  waf_manage: 'WAF 管理', cron_manage: '定时任务', vuln_manage: '漏洞处置',
  report_manage: '报表管理', service_manage: '服务拨测', kb_write: '知识库写入',
  user_manage: '用户管理', settings_manage: '系统管理',
}
const roleText: Record<string, string> = {
  admin: '全平台配置、账号权限与高危审批',
  operator: '资产纳管、监控告警、WAF 与作业审批',
  dev: 'Web 终端、文件读写、任务提交与知识库',
  viewer: '态势大盘、监控指标与审计记录只读查阅',
}
const PERM_DOMAINS: Array<{ id: string; label: string; keys: string[] }> = [
  { id: 'asset', label: '资产与访问', keys: ['asset_manage', 'term_open', 'file_write'] },
  { id: 'job', label: '作业与自动化', keys: ['exec_submit', 'exec_approve', 'cron_manage'] },
  { id: 'sec', label: '监控与安全', keys: ['monitor_manage', 'service_manage', 'waf_manage', 'vuln_manage'] },
  { id: 'sys', label: '知识、报表与系统', keys: ['kb_write', 'report_manage', 'user_manage', 'settings_manage'] },
]

const state = ref(''), role = ref(''), org = ref(''), total = ref(0), num = ref(1), loading = ref(false), error = ref('')
const view = ref<'list' | 'matrix' | 'orgs'>('list')
const orgsRef = ref<InstanceType<typeof OrgsPage> | null>(null)
const showOrgsTab = computed(() => !demo && platform.value && featEnabled('multitenant'))
const diffOnly = ref(false), left = ref('operator'), right = ref('dev'), all = ref<string[]>([])
const inspecting = ref<any>(null)
const hasFilter = computed(() => !!(role.value || state.value || q.value || org.value))

function onUsersTab(e: Event) {
  const t = (e as CustomEvent).detail
  if (t === 'orgs' && showOrgsTab.value) view.value = 'orgs'
  else if (t === 'matrix') view.value = 'matrix'
  else view.value = 'list'
}

const choices = computed(() => roles.value.filter(r => platform.value || r.role !== 'admin'))
const columns = computed(() => roles.value.filter(r => !diffOnly.value || [left.value, right.value].includes(r.role)))
const perms = (r: string): string[] => roles.value.find(x => x.role === r)?.perms || []
const label = (r: string) => roles.value.find(x => x.role === r)?.label || r
const keys = computed(() => all.value.filter(k => !diffOnly.value || perms(left.value).includes(k) !== perms(right.value).includes(k)))

function groupKeys(list: string[]) {
  const known = new Set<string>()
  const groups = PERM_DOMAINS.map(d => {
    const matched = d.keys.filter(k => list.includes(k))
    matched.forEach(k => known.add(k))
    return { id: d.id, label: d.label, keys: matched }
  }).filter(d => d.keys.length > 0)
  const rest = list.filter(k => !known.has(k))
  if (rest.length) groups.push({ id: 'other', label: '其他权限', keys: rest })
  return groups
}
const matrixGroups = computed(() => groupKeys(keys.value))
const drawerPermGroups = computed(() => groupKeys(all.value))

const difference = (a: string, b: string) => perms(a).filter(k => !perms(b).includes(k)).map(k => names[k] || k).join('、') || '无'
const editable = (u: any) => me.value?.id !== u.id && (platform.value || u.role !== 'admin')

const notice = ref(''), problem = ref(''), reveal = ref(false), emailNote = ref('')
const target = ref<any>(null), verb = ref(''), next = ref(''), pw = ref(''), repeat = ref(''), confirmName = ref('')
const verbs: Record<string, string> = { role: '变更角色', reset: '重置密码', delete: '删除', active: '变更状态' }
const invalid = computed(() => verb.value === 'reset' ? (pw.value.trim().length < 10 || pw.value !== repeat.value) : verb.value === 'delete' ? confirmName.value !== target.value.username : verb.value === 'role' && next.value === target.value.role)

function toggleRole(r: string) {
  role.value = role.value === r ? '' : r
  load()
}
function resetFilters() {
  role.value = ''
  state.value = ''
  q.value = ''
  org.value = ''
  load()
}
function inspectUser(u: any) {
  inspecting.value = u
}
function planFromDrawer(u: any, what: string) {
  inspecting.value = null
  plan(u, what)
}

let seq = 0
async function load(to = 1) {
  const n = ++seq; loading.value = true; error.value = ''
  const params = new URLSearchParams({ page: String(to), role: role.value, state: state.value, q: q.value, org: String(org.value || 0) })
  try {
    if (demo && samples) {
      roles.value = samples.roles; all.value = samples.all_perms
      users.value = samples.roles
        .map((r, i) => ({ id: 91 + i, username: ['系统管理员', '值班运维', '研发同事', '审计观察员'][i], role: r.role, email: r.role + '@example.invalid', is_active: i !== 3, email_verified: true, source: 'local', org_id: 1, last_login_at: null }))
        .filter(u => (!role.value || role.value === u.role) && (!q.value || (u.username + ' ' + u.email).includes(q.value.trim())) && (!state.value || state.value === 'never' || (state.value === 'enabled' && u.is_active) || (state.value === 'disabled' && !u.is_active)))
      total.value = users.value.length; num.value = 1
      return
    }
    const [result, acl] = await Promise.all([api.get('/api/users?' + params), api.get('/api/users/roles')])
    if (n !== seq) return
    users.value = result.items; total.value = result.total; num.value = result.page; roles.value = acl.roles; all.value = acl.all_perms
  } catch (e: any) { if (n === seq) { users.value = []; total.value = 0; error.value = e.message || '数据读取失败' } }
  finally { if (n === seq) loading.value = false }
}
function close() {
  if (busy.value) return
  target.value = null; showCreate.value = false; reveal.value = false
  createdPw.value = pw.value = repeat.value = confirmName.value = problem.value = form.value.password = ''
}
function plan(u: any, what: string) { notice.value = ''; close(); target.value = u; verb.value = what; next.value = u.role }
function openCreate() { if (demo) return; close(); form.value = { username: '', email: '', password: '', role: 'viewer', send_verify: true }; showCreate.value = true }
async function doCreate() {
  if (demo || busy.value) return
  busy.value = true; problem.value = ''
  try {
    const r = await api.post('/api/users', form.value)
    if (!showCreate.value) return
    form.value.password = ''; createdPw.value = r.initial_password || 'manual'
    emailNote.value = form.value.send_verify ? (r.verify_emailed ? '验证邮件已发送' : '验证邮件未发出，请核对邮箱配置') : '未发送验证邮件'
    await load()
  } catch (e: any) { problem.value = e.message || '创建失败' }
  finally { busy.value = false }
}
async function commit() {
  if (demo || invalid.value || busy.value) return
  const u = target.value, url = '/api/users/' + u.id, expected = u.version
  busy.value = true; problem.value = ''
  try {
    if (verb.value === 'reset') await api.post(url + '/reset-password', { expected, new_password: pw.value })
    else if (verb.value === 'delete') await api.del(url + '?expected=' + encodeURIComponent(expected))
    else await api.put(url, verb.value === 'role' ? { expected, role: next.value } : { expected, is_active: !u.is_active })
    notice.value = u.username + ' · ' + verbs[verb.value] + '已完成'; busy.value = false; close(); await load(num.value)
  } catch (e: any) { problem.value = e.message || '变更失败'; await load(num.value) }
  finally { busy.value = false }
}
function trace(u: any) {
  inspecting.value = null
  sessionStorage.setItem('account-audit', String(u.id))
  window.dispatchEvent(new CustomEvent('aibotops-nav', { detail: 'audit' }))
}

onActivated(() => { window.addEventListener('aibotops-users-tab', onUsersTab); load(num.value) })
onDeactivated(() => { window.removeEventListener('aibotops-users-tab', onUsersTab); seq++; inspecting.value = null; showCreate.value = false; pw.value = repeat.value = form.value.password = createdPw.value = ''; close() })
</script>

<style scoped>
.iam-note {
  margin: 0 0 12px; padding: 9px 14px; border-radius: 9px;
  background: #eff5ff; border: 1px solid #d5e4fc; color: #2b4c7e;
  font-size: 12.5px; line-height: 1.55;
}
.iam-alert {
  display: flex; align-items: center; justify-content: space-between; gap: 10px;
  margin: 0 0 12px; padding: 9px 14px; border-radius: 9px; font-size: 13px;
}
.iam-alert.err { background: #fdecea; border: 1px solid #f5c2be; color: #b4342d; }
.iam-alert.ok { background: #e6f6ef; border: 1px solid #b6e6d1; color: #08724f; }

.iam-role-grid {
  display: grid; grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px; margin: 0 0 14px;
}
.iam-role-card {
  text-align: left; padding: 13px 15px; border-radius: 11px;
  background: var(--panel); border: 1px solid var(--border);
  box-shadow: var(--shadow); cursor: pointer; display: flex; flex-direction: column; gap: 6px;
  transition: border-color .15s, background-color .15s;
}
.iam-role-card:hover { border-color: #9bbcf3; }
.iam-role-card.selected { border-color: var(--neon); background: var(--neon-dim); }
.iam-rc-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.iam-rc-name { display: inline-flex; align-items: center; gap: 7px; font-size: 14.5px; color: var(--text); }
.iam-rc-cnt {
  font-size: 11.5px; font-weight: 600; padding: 2px 8px; border-radius: 999px;
  background: #f0f4fa; color: #47607f; white-space: nowrap; font-variant-numeric: tabular-nums;
}
.iam-role-card.selected .iam-rc-cnt { background: #dbe8ff; color: var(--neon); }
.iam-role-card p { margin: 0; font-size: 12px; color: var(--text-dim); line-height: 1.45; }

.iam-dot { width: 8px; height: 8px; border-radius: 50%; flex: none; display: inline-block; }
.rd-admin { background: #dc2626; }
.rd-operator { background: #2563eb; }
.rd-dev { background: #7c3aed; }
.rd-viewer { background: #64748b; }

.iam-table { min-width: 780px; }
.iam-user-cell { display: flex; align-items: center; gap: 10px; min-width: 0; }
.iam-avatar {
  width: 34px; height: 34px; border-radius: 50%; flex: none;
  display: inline-flex; align-items: center; justify-content: center;
  font-size: 13.5px; font-weight: 700;
}
.av-admin { background: #fee2e2; color: #b91c1c; }
.av-operator { background: #dbeafe; color: #1d4ed8; }
.av-dev { background: #ede9fe; color: #6d28d9; }
.av-viewer { background: #f1f5f9; color: #475569; }
.iam-user-meta { min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.iam-user-name { display: flex; align-items: center; flex-wrap: wrap; gap: 5px; font-size: 13.5px; color: var(--text); }

.iam-role-col { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; }
.iam-role-pill {
  display: inline-flex; align-items: center; padding: 2px 9px; border-radius: 999px;
  font-size: 12px; font-weight: 600; white-space: nowrap;
}
.rp-admin { background: #fee2e2; color: #b91c1c; }
.rp-operator { background: #e6efff; color: #1d4ed8; }
.rp-dev { background: #efeafe; color: #6d28d9; }
.rp-viewer { background: #f1f5f9; color: #475569; }

.iam-state { display: inline-flex; align-items: center; gap: 6px; font-size: 12.5px; font-weight: 500; white-space: nowrap; }
.iam-state i { width: 7px; height: 7px; border-radius: 50%; display: inline-block; }
.iam-state.on { color: #08724f; }
.iam-state.on i { background: #10b981; }
.iam-state.off { color: #b4342d; }
.iam-state.off i { background: #ef4444; }

.iam-act-col { text-align: right; white-space: nowrap; }
.iam-act-col .mini + .mini { margin-left: 5px; }
.mini { padding: 4px 9px; font-size: 12px; border-radius: 6px; }
.mini.danger { color: #b4342d; border-color: #f3c4c0; }

.tag { font-size: 11px; padding: 1px 7px; border-radius: 4px; font-weight: 600; }
.tag.green { background: #e6f6ef; color: #08724f; }
.tag.red { background: #fdecea; color: #b4342d; }
.tag.blue { background: #e6efff; color: var(--neon); }
.tag.warn { background: #fff4e2; color: #9b540a; }

.empty { text-align: center; padding: 28px 14px; font-size: 13px; }
.iam-pager {
  display: flex; align-items: center; justify-content: space-between; gap: 10px;
  padding: 10px 14px; border-top: 1px solid var(--line); background: #fbfcfe;
}
.iam-pager-btns { display: flex; gap: 8px; }
.iam-pager-btns button { min-height: 32px; padding: 4px 12px; font-size: 12.5px; }

.iam-chk { display: inline-flex; align-items: center; gap: 7px; font-size: 13px; color: var(--text); cursor: pointer; }
.iam-matrix { min-width: 600px; }
.iam-center { text-align: center !important; }
.iam-role-head { display: inline-flex; align-items: center; justify-content: center; gap: 6px; }
.iam-group-row td {
  background: #f3f7fc; color: #355070; font-size: 12px; font-weight: 650;
  padding: 7px 12px !important; border-bottom: 1px solid var(--border);
}
.iam-perm-cell { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.iam-perm-cell code { font-size: 11px; background: #f3f6fb; padding: 1px 6px; border-radius: 4px; }
.iam-allow {
  display: inline-flex; align-items: center; gap: 3px; padding: 2px 9px;
  border-radius: 999px; background: #e6f6ef; color: #08724f; font-size: 12px; font-weight: 600;
}

.iam-perm-domains { display: flex; flex-direction: column; gap: 10px; }
.iam-perm-domain { border: 1px solid var(--line); border-radius: 9px; overflow: hidden; }
.iam-pd-head {
  padding: 7px 12px; background: #f5f8fd; border-bottom: 1px solid var(--line);
  font-size: 12px; font-weight: 650; color: #355070;
}
.iam-pd-list { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px; padding: 10px; }
.iam-pd-item {
  display: flex; align-items: flex-start; gap: 7px; padding: 7px 9px;
  border-radius: 7px; background: #f8fafd; border: 1px solid transparent; color: var(--text-dim);
}
.iam-pd-item.on { background: #eefaf4; border-color: #bfead5; color: #065f46; }
.iam-pd-ico { font-weight: 700; line-height: 1.3; flex: none; }
.iam-pd-txt { display: flex; flex-direction: column; gap: 1px; min-width: 0; }
.iam-pd-txt b { font-size: 12.5px; line-height: 1.3; }
.iam-pd-txt code { font-size: 10.5px; opacity: .75; overflow-wrap: anywhere; }
.iam-danger-btn { color: #b4342d; border-color: #f3c4c0; }

.iam-modal-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 6px; }
.iam-modal-head h3 { margin: 0; font-size: 16px; font-weight: 650; color: var(--text); }
.iam-modal-sub { margin: 0 0 14px; }
.iam-form-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px 14px; }
.iam-span-2 { grid-column: 1 / -1; }
.iam-fld { display: flex; flex-direction: column; gap: 5px; font-size: 12.5px; color: var(--text-dim); margin-bottom: 10px; }
.iam-form-grid .iam-fld { margin-bottom: 0; }
.iam-fld input, .iam-fld select {
  min-height: 36px; background: var(--panel); border: 1px solid var(--control);
  color: var(--text); border-radius: 7px; padding: 6px 10px; font-size: 13px;
}
.iam-diff-box { display: grid; gap: 8px; margin: 10px 0 12px; }
.iam-diff { padding: 8px 11px; border-radius: 8px; font-size: 12.5px; display: flex; flex-direction: column; gap: 2px; line-height: 1.5; }
.iam-diff.add { background: #eefaf4; color: #065f46; border: 1px solid #bfead5; }
.iam-diff.del { background: #fdecea; color: #9f2d27; border: 1px solid #f5c2be; }
.iam-confirm-txt { margin: 6px 0 12px; font-size: 13.5px; line-height: 1.6; color: var(--text); }
.iam-modal-act {
  display: flex; justify-content: flex-end; gap: 8px;
  margin-top: 16px; padding-top: 14px; border-top: 1px solid var(--line);
}
.created-pw {
  font-size: 12.5px; color: #065f46; background: #eefaf4; border: 1px solid #bfead5;
  padding: 10px 12px; border-radius: 8px; margin-top: 8px; line-height: 1.6;
}
.created-pw-row { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin-top: 8px; }
.created-pw code { background: #fff; border: 1px solid #bfead5; padding: 2px 8px; border-radius: 5px; user-select: all; color: #065f46; }

@media(max-width:1024px) {
  .iam-role-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media(max-width:640px) {
  .iam-role-grid { grid-template-columns: 1fr; gap: 8px; }
  .iam-role-card { padding: 11px 13px; }
  .iam-pd-list, .iam-form-grid { grid-template-columns: 1fr; }
}
</style>
