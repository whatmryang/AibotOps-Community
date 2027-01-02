<template>
  <div class="page hosts-page">
    <div class="ws-head">
      <div class="ws-title">
        <h2>资产台账</h2>
        <span class="ws-pill" v-if="loadState === 'ready'">{{ '共 ' + typeHosts.length + ' 台' }}</span>
      </div>
      <div class="ws-acts">
        <button @click="checkAll" :disabled="demo || busy || checkingBatch || checking!==null || loadState!=='ready' || !typeHosts.length"
          :title="`检测全部 ${typeHosts.length} 台${tabName}，不受筛选和勾选影响`">
          <UiIcon name="refresh" :size="15" />检测本类全部（{{ typeHosts.length }}{{ $ui("）") }}
        </button>
        <button v-if="featEnabled('batch_assets')" @click="exportCsv" title="导出所有类型的资产为 CSV，不含密码，不受筛选影响">
          <UiIcon name="download" :size="15" />导出全部资产
        </button>
        <button v-if="featEnabled('batch_assets')" @click="openImport" title="从 CSV 批量导入资产">
          <UiIcon name="upload" :size="15" />导入 CSV
        </button>
        <button v-if="canExec" @click="openExec" :disabled="!execSelected.length || checkingBatch || busy || loadState!=='ready'"
          title="对当前列表中勾选的资产批量执行命令">
          <UiIcon name="term" :size="15" />批量执行{{ execSelected.length ? `（${execSelected.length}）` : '' }}
        </button>
        <button :disabled="demo" class="primary" @click="openAdd">
          <UiIcon name="plus" :size="16" />纳管{{ tabName }}
        </button>
      </div>
    </div>

    <div class="card inventory">
      <div class="ws-tabs hosts-ws-tabs" role="group" aria-label="资产类型">
        <button v-for="t in tabs" :key="t.key" type="button" :class="{ on: tab === t.key }" :aria-pressed="tab === t.key" @click="switchTab(t.key)">
          {{ t.label }} <span class="ws-cnt">{{ countOf(t.key) }}</span>
          <span v-if="statusFilter === 'offline' && offlineCount(t.key)" class="ws-cnt alert">{{ offlineCount(t.key) }}</span>
        </button>
      </div>

      <div class="ws-strip hosts-ws-strip" v-if="hosts.length">
        <button v-for="x in summary" :key="x.key" type="button" :class="x.key" :aria-pressed="(staleOnly?'stale':statusFilter)===x.key" @click="pickStatus(x.key)">
          <span>{{x.label}}</span><strong>{{x.n}}</strong>
        </button>
      </div>

      <div class="filters" role="search" aria-label="资产筛选">
        <label class="search">
          <UiIcon name="search" :size="16" />
          <input v-model="query" type="search" placeholder="名称、IP、分组、系统、标签或 #编号" aria-label="搜索名称、IP 或标签" />
        </label>
        <select v-model="groupFilter" aria-label="按分组筛选" class="group-filter">
          <option :value="null">全部分组</option>
          <option v-for="g in filterGroups" :key="g" :value="g">{{ g || '未分组' }}</option>
        </select>
        <select v-model="statusFilter" @change="staleOnly=false" aria-label="按状态筛选">
          <option value="">全部状态</option>
          <option v-for="(label, status) in statusLabels" :key="status" :value="status">{{ label }}</option>
        </select>
        <select v-model="order" aria-label="资产排序"><option value="default">默认排序</option><option value="offline">离线优先</option><option value="old">最久未检优先</option><option value="name">名称排序</option></select>
        <button @click="load" :disabled="loadState==='loading'||checkingBatch">刷新列表</button>
        <button class="clear" v-if="hasFilters" @click="clearFilters">清空筛选</button>
        <span class="result dim" role="status" v-if="loadState === 'ready'">
          <template v-if="hasFilters">匹配 <b>{{ filtered.length }}</b> / {{ typeHosts.length }} 台</template>
          <template v-else>共 <b>{{ typeHosts.length }}</b> 台</template>
        </span>
        <span v-else-if="loadState === 'loading' && filtered.length" class="result dim" role="status">正在刷新资产…</span>
      </div>

      <div class="bulk" v-if="execSelected.length">
        <b>已勾选 {{execSelected.length}} 台</b>
        <span>离线 {{picked.filter(h=>h.status==='offline').length}} 台</span>
        <button class="mini" @click="checkPicked" :disabled="busy||checkingBatch||checking!==null||loadState!=='ready'">检测已选</button>
        <button class="mini" @click="selectedIds=[]" :disabled="checkingBatch">清除勾选</button>
        <details><summary>已选清单</summary><div class="list-picked"><span v-for="h in picked" :key="h.id">#{{h.id}} {{h.name}} · {{h.ip}}</span></div></details>
      </div>
      <div class="batch" v-if="batch.length" aria-live="polite">
        <div class="batch-line">
          <b>批量检测 {{progress}} / {{batch.length}}</b>
          <span>成功 {{progress-failed.length}} · 失败 {{failed.length}} · 跳过 {{batch.filter(x=>x.state==='已跳过').length}}</span>
          <button v-if="checkingBatch" :disabled="stopBatch" @click="stopBatch=true">{{stopBatch?'等待在途检测结束':'停止后续检测'}}</button>
          <button v-else class="mini" @click="batch=[]">收起结果</button>
        </div>
        <progress :max="batch.length" :value="progress"></progress>
        <div class="batch-errors" v-if="failed.length"><div v-for="x in failed" :key="x.id">{{x.name}} · {{x.detail}}</div></div>
        <details><summary>逐台结果</summary><div v-for="x in batch" :key="x.id">{{x.name}} · {{x.state}} {{x.detail}}</div></details>
      </div>

      <div v-if="loadState === 'error'" class="load-error" role="alert">
        {{ hosts.length ? '资产刷新失败，当前显示上次加载的数据。' : '资产加载失败。' }}
        <button class="mini" @click="load">重试</button>
      </div>
      <div v-if="filtered.length" class="table-wrap" tabindex="0" role="region" :aria-label="`${tabName}列表`">
       <table>
        <thead>
          <tr>
            <th class="pick" v-if="canExec">
              <input type="checkbox" :checked="allSelected" :indeterminate="!!execSelected.length && !allSelected"
                :disabled="!execHosts.length" @change="toggleAll"
                aria-label="全选当前列表中可执行命令的资产" title="全选当前列表中可执行命令的资产" />
            </th>
            <th>ID</th><th>名称</th><th>地址</th>
            <th v-if="tab === 'database'">类型/库</th>
            <th v-if="tab === 'network'">厂商</th>
            <th>分组</th><th>{{ tab === 'network' ? '系统描述' : '系统/版本' }}</th>
            <th v-if="tab === 'linux' || tab === 'windows'">配置</th>
            <th>状态</th><th>最近检测</th><th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="h in filtered" :key="h.id" :class="{ selected: selectedIds.includes(h.id) }">
            <td class="pick" v-if="canExec">
              <input v-if="isExecCapable(h)" type="checkbox" :value="h.id" v-model="selectedIds" :aria-label="`选择 ${h.name}（${h.ip}）`" />
            </td>
            <td class="dim">{{ h.id }}</td>
            <td class="name"><b :title="h.name">{{ h.name }}</b>
              <span v-if="(h.asset_type || 'linux') === 'windows'" class="tag mini-mode" :class="h.win_mode === 'winrm' ? 'orange' : 'green'">{{ h.win_mode === 'winrm' ? 'WinRM' : 'RDP' }}</span>
              <span v-if="isRelay(h)" class="tag mini-mode cyan" title="JyRelay 中转主机：命令经中转服务器下发，无需直连">中转</span>
              <span v-if="(h.asset_type || 'linux') === 'network'" class="tag mini-mode" :class="h.net_mode === 'ssh' ? 'orange' : 'cyan'">{{ h.net_mode === 'ssh' ? 'SSH' : 'SNMP' }}</span>
              <div class="dim tags" v-if="h.tags" :title="h.tags">{{ h.tags }}</div></td>
            <td class="mono">{{ h.ip }}:{{ h.port }}</td>
            <td v-if="tab === 'database'"><span class="tag cyan">{{ h.db_type }}</span><div class="dim tags" :title="h.db_name">{{ h.db_name }}</div></td>
            <td v-if="tab === 'network'" class="group" :title="h.vendor">{{ h.vendor || '-' }}</td>
            <td class="group" :title="h.group_name">{{ h.group_name || '未分组' }}</td>
            <td class="dim os" :title="h.os_name">{{ h.os_name || '-' }}</td>
            <td v-if="tab === 'linux' || tab === 'windows'" class="dim hw" :title="h.hw_info || ''">{{ h.hw_info || (h.status === 'online' ? '检测后采集' : '-') }}</td>
            <td>
              <span v-if="checking === h.id" class="dim">检测中…</span>
              <span v-else :class="['status', { online: h.status === 'online', offline: h.status === 'offline' }]">
                {{ statusLabels[h.status || 'unknown'] || h.status }}
              </span>
            </td>
            <td class="dim last-check">{{ fmtTime(h.last_check) }}</td>
            <td class="operations">
              <button class="mini" @click="check(h)" :disabled="demo || checking !== null || busy || checkingBatch">检测</button>
              <button :disabled="demo" v-if="(h.asset_type || 'linux') === 'windows'" class="mini" @click="rdp(h)" title="下载 .rdp 文件，双击用 mstsc 连接">远程桌面</button>
              <button :disabled="demo" class="mini" @click="openEdit(h)">编辑</button>
              <button :disabled="demo" class="mini danger" @click="del(h)">删除</button>
            </td>
          </tr>
        </tbody>
       </table>
      </div>
      <div v-else-if="loadState !== 'error'" class="empty dim" role="status">
        <template v-if="loadState === 'loading'">正在加载资产…</template>
        <template v-else-if="hasFilters">
          <b>没有匹配的{{ tabName }}</b>
          <button @click="clearFilters">清空筛选</button>
        </template>
        <template v-else>
          <b>暂无{{ tabName }}</b>
          <button :disabled="demo" @click="openAdd"><UiIcon name="plus" :size="15" />纳管{{ tabName }}</button>
        </template>
      </div>
    </div>

    <ExecDialog v-if="execDialog" :show="true" :hosts="execDialog.hosts" :preset-host-ids="execDialog.ids"
      @close="execDialog = null" />

    <!-- CSV 导入弹窗 -->
    <div v-if="showImport" class="mask" @click.self="showImport = false">
      <div class="card modal">
        <h3>批量导入资产（CSV）</h3>
        <div class="imp-steps">
          <p class="dim">1. 下载模板 → 2. 填写资产（带*列必填，密码列留空则导入后逐台编辑补充）→ 3. 上传预览 → 4. 确认导入</p>
          <div class="imp-act">
            <button class="mini" @click="downloadTemplate"><UiIcon name="download" :size="14" />下载模板</button>
            <label class="mini pick-file">
              <UiIcon name="upload" :size="14" />选择 CSV 文件
              <input type="file" accept=".csv,text/csv" @change="onFilePick" hidden />
            </label>
            <span v-if="impFile" class="dim small">{{ impFile.name }}（{{ impFile.size }} 字节）</span>
          </div>
        </div>
        <div v-if="impPreview" class="imp-preview">
          <div class="imp-sum">
            <span class="tag green">可导入 {{ impPreview.created.length }}</span>
            <span class="tag yellow">重复跳过 {{ impPreview.skipped.length }}</span>
            <span class="tag red">错误 {{ impPreview.errors.length }}</span>
            <span v-if="impPreview.unknown_columns?.length" class="dim small">未知列：{{ impPreview.unknown_columns.join(', ') }}</span>
          </div>
          <table class="imp-table">
            <tbody>
              <tr v-for="c in impPreview.created.slice(0, 50)" :key="'c' + c.line">
                <td class="dim">行{{ c.line }}</td><td><span class="tag green">新增</span></td>
                <td>{{ c.name }}</td><td class="mono dim">{{ c.ip }} · {{ c.asset_type }}</td>
              </tr>
              <tr v-for="s in impPreview.skipped.slice(0, 20)" :key="'s' + s.line">
                <td class="dim">行{{ s.line }}</td><td><span class="tag yellow">跳过</span></td>
                <td>{{ s.name }}</td><td class="dim">{{ s.reason }}</td>
              </tr>
              <tr v-for="e in impPreview.errors.slice(0, 20)" :key="'e' + e.line">
                <td class="dim">行{{ e.line }}</td><td><span class="tag red">错误</span></td>
                <td colspan="2" class="red">{{ e.error }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-if="impErr" class="err">{{ impErr }}</div>
        <div class="modal-actions">
          <button @click="showImport = false">取消</button>
          <button class="primary" @click="confirmImport" :disabled="busy || !impPreview || !impPreview.created.length">
            {{ busy ? '导入中…' : `确认导入 ${impPreview?.created?.length || 0} 台` }}
          </button>
        </div>
      </div>
    </div>

    <!-- 添加/编辑弹窗 -->
    <div v-if="showAdd" class="mask" @click.self="showAdd = false">
      <div class="card modal">
        <h3>{{ editing ? '编辑' : '纳管' }}{{ tabName }}</h3>
        <div class="form">
          <label>名称 <input v-model="form.name" placeholder="如：生产Web-01" /></label>
          <div class="row2">
            <label>IP/主机 <input v-model="form.ip" placeholder="192.168.1.10" /></label>
            <label>端口 <input v-model.number="form.port" type="number" :placeholder="String(defaultPort)" />
              <em class="dim">留空/0 = 默认 {{ defaultPort }}</em></label>
          </div>

          <!-- Windows 专属：连接方式 -->
          <template v-if="tab === 'windows'">
            <label>连接方式
              <div class="mode-pick">
                <label class="mp"><input type="radio" value="rdp" v-model="form.win_mode" /> RDP 远程桌面 <em class="dim">（仅纳管和一键远程桌面，免凭据）</em></label>
                <label class="mp"><input type="radio" value="winrm" v-model="form.win_mode" /> WinRM 远程管理 <em class="dim">（可批量执行 PowerShell，需凭据）</em></label>
              </div>
            </label>
            <div class="row2" v-if="form.win_mode === 'rdp'">
              <label>RDP 端口 <input v-model.number="form.rdp_port" type="number" placeholder="3389" /></label>
            </div>
          </template>

          <!-- 网络设备专属：管理方式 -->
          <template v-if="tab === 'network'">
            <label>管理方式
              <div class="mode-pick">
                <label class="mp"><input type="radio" value="snmp" v-model="form.net_mode" /> SNMP <em class="dim">（只读采集接口/状态，填 community）</em></label>
                <label class="mp"><input type="radio" value="ssh" v-model="form.net_mode" /> SSH <em class="dim">（CLI 管理，可执行只读命令/Web终端）</em></label>
              </div>
            </label>
            <label>厂商
              <select v-model="form.vendor">
                <option value="">未知/其他</option>
                <option value="huawei">华为 Huawei</option>
                <option value="h3c">新华三 H3C</option>
                <option value="cisco">思科 Cisco</option>
                <option value="ruijie">锐捷 Ruijie</option>
                <option value="juniper">Juniper</option>
              </select>
            </label>
          </template>

          <!-- 数据库专属 -->
          <div class="row2" v-if="tab === 'database'">
            <label>数据库类型
              <select v-model="form.db_type" @change="onDbTypeChange">
                <option value="">请选择</option>
                <option value="mysql">MySQL</option>
                <option value="mariadb">MariaDB</option>
                <option value="postgresql">PostgreSQL</option>
                <option value="oracle">Oracle</option>
                <option value="sqlserver">SQL Server</option>
                <option value="redis">Redis</option>
              </select>
            </label>
            <label>数据库名/服务名 <input v-model="form.db_name" :placeholder="dbNameHint" /></label>
          </div>

          <!-- 凭据（RDP模式Windows免凭据；SNMP网络设备只填community） -->
          <div class="row2" v-if="needCreds">
            <label v-if="showUserField">{{ tab === 'database' ? '账号' : '用户名' }}
              <input v-model="form.auth_user" :placeholder="userPlaceholder" /></label>
            <label v-if="tab === 'linux'">认证方式
              <select v-model="form.auth_type">
                <option value="password">密码</option>
                <option value="key">SSH 私钥</option>
              </select>
            </label>
            <label v-else-if="tab === 'windows' && form.win_mode === 'winrm'">WinRM 协议
              <select v-model="form.use_ssl_bool">
                <option :value="false">HTTP (5985)</option>
                <option :value="true">HTTPS (5986)</option>
              </select>
            </label>
          </div>

          <label v-if="needCreds">{{ secretLabel }}
            <textarea v-if="tab === 'linux' && form.auth_type === 'key'" v-model="form.auth_secret" rows="4" placeholder="-----BEGIN OPENSSH PRIVATE KEY-----"></textarea>
            <input v-else v-model="form.auth_secret" type="password" :placeholder="secretPlaceholder" />
            <em class="dim">AES-GCM 加密存储，界面不回显</em>
          </label>
          <div v-else-if="tab === 'windows'" class="rdp-note dim">
            RDP 模式无需录入密码。点击列表中的「远程桌面」下载连接文件，双击后在 mstsc 弹窗输入密码。可预填用户名。
            <input v-model="form.auth_user" placeholder="Administrator（可选，预填进 .rdp 文件）" style="margin-top:4px" />
          </div>

          <div class="row2">
            <label>分组
              <input v-model="form.group_name" list="group-options" placeholder="输入新分组或从下拉选择" />
              <datalist id="group-options">
                <option v-for="g in groupOptions" :key="g" :value="g" />
              </datalist>
            </label>
            <label>标签 <input v-model="form.tags" placeholder="逗号分隔" /></label>
          </div>
          <div class="row2">
            <label>位置 <input v-model="form.location" placeholder="机房/机柜" /></label>
            <label>备注 <input v-model="form.remark" /></label>
          </div>
        </div>
        <div class="modal-actions">
          <button @click="showAdd = false">取消</button>
          <button class="primary" @click="submit" :disabled="busy || !canSubmit">{{ editing ? '保存' : '纳管并检测' }}</button>
        </div>
        <div v-if="addErr" class="err">{{ addErr }}</div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
const demo=import.meta.env.MODE==='demo'
import { featEnabled } from '../features' 
import { ref, computed, onActivated, onDeactivated, watch } from 'vue'
import { api, API_BASE } from '../api'
import ExecDialog from '../components/ExecDialog.vue'
import UiIcon from '../components/UiIcon.vue'

const tabs = [
  { key: 'linux', label: 'Linux 服务器' },
  { key: 'windows', label: 'Windows 服务器' },
  { key: 'database', label: '数据库' },
  { key: 'network', label: '网络设备' },
]
const statusLabels: Record<string, string> = { online: '在线', offline: '离线', unknown: '未检测' }
const DB_PORTS: any = { mysql: 3306, mariadb: 3306, postgresql: 5432, oracle: 1521, sqlserver: 1433, redis: 6379 }
const DEF_PORT: any = { linux: 22, windows: 5985, database: 3306, network: 161 }

const hosts = ref<any[]>([])
const loadState = ref<'loading' | 'ready' | 'error'>('loading')
const tab = ref('linux')
const query = ref('')
const groupFilter = ref<string | null>(null)
const statusFilter = ref('')
const showAdd = ref(false)
const showImport = ref(false)
const execDialog = ref<{ hosts: any[]; ids: number[] } | null>(null)
const editing = ref<any>(null)
const selectedIds = ref<number[]>([])
const busy = ref(false)
const checking = ref<number | null>(null)
const addErr = ref('')

const tabName = computed(() => tabs.find(t => t.key === tab.value)?.label || '资产')
// 某台资产是否支持命令执行（Linux恒可；Windows需winrm；网络设备需ssh；relay中转主机恒可）
function isRelay(h: any) {
  return (h.tags || '').toLowerCase().split(',').map((t: string) => t.trim()).includes('relay')
}
function isExecCapable(h: any) {
  const at = h.asset_type || 'linux'
  if (isRelay(h)) return true
  if (at === 'linux') return true
  if (at === 'windows') return h.win_mode === 'winrm'
  if (at === 'network') return h.net_mode === 'ssh'
  return false
}
const typeHosts = computed(() => hosts.value.filter(h => (h.asset_type || 'linux') === tab.value))
const filterGroups = computed(() => {
  const groups = new Set<string>(typeHosts.value.map(h => h.group_name || ''))
  // 编辑或删除组内最后一条资产后，保留筛选项，避免下拉框变成空白。
  if (groupFilter.value !== null) groups.add(groupFilter.value)
  return [...groups].sort((a, b) => a.localeCompare(b, 'zh-CN'))
})
const hasFilters = computed(() => Boolean(staleOnly.value || query.value || statusFilter.value || groupFilter.value !== null))
const order=ref('default'),staleOnly=ref(false),lastLoaded=ref(0)
const checkAge=(h:any)=>h.last_check?Date.parse(/(Z|[+-]\d\d:?\d\d)$/i.test(h.last_check)?h.last_check:h.last_check+'Z'):0
const stale=(h:any)=>!checkAge(h)||lastLoaded.value-checkAge(h)>86400000
const summary=computed(()=>[
 {label:'全部资产',key:'',n:typeHosts.value.length},
 {label:'在线',key:'online',n:typeHosts.value.filter(h=>h.status==='online').length},
 {label:'离线',key:'offline',n:typeHosts.value.filter(h=>h.status==='offline').length},
 {label:'超 24 小时或未检测',key:'stale',n:typeHosts.value.filter(stale).length}
])
function pickStatus(key:string){
 staleOnly.value=key==='stale'
 statusFilter.value=staleOnly.value?'':key
}
const filtered=computed(()=>{
 const words=query.value.trim().toLowerCase().split(/\s+/).filter(Boolean)
 const list=typeHosts.value.filter(h=>{
   if(groupFilter.value!==null&&(h.group_name||'')!==groupFilter.value)return false
   if(statusFilter.value && (h.status||'unknown')!==statusFilter.value)return false
   if(staleOnly.value&&!stale(h))return false
   const terms=[h.name,h.ip,h.tags,h.group_name,h.port,h.os_name,h.location,h.vendor].join(' ').toLowerCase()
   return words.every(w=>/^#\d+$/.test(w)?String(h.id)===w.slice(1):terms.includes(w))
 })
 if(order.value==='old')list.sort((a,b)=>(checkAge(a)||0)-(checkAge(b)||0))
 if(order.value==='name')list.sort((a,b)=>a.name.localeCompare(b.name,'zh-CN',{numeric:true}))
 if(order.value==='offline')list.sort((a,b)=>Number(b.status==='offline')-Number(a.status==='offline'))
 return list
})
const picked=computed(()=>execHosts.value.filter(h=>execSelected.value.includes(h.id)))
const batch=ref<{name:string,id:number,state:string,detail:string}[]>([])
const checkingBatch=ref(false),stopBatch=ref(false)
const progress=computed(()=>batch.value.filter(x=>x.state==='成功'||x.state==='失败').length)
const failed=computed(()=>batch.value.filter(x=>x.state==='失败'))
async function checkPicked(){
 if(!picked.value.length||busy.value||checkingBatch.value||loadState.value!=='ready')return
 const plans=picked.value.map(h=>({id:h.id,name:h.name+' · '+h.ip,state:'待检测',detail:''}))
 if(!confirm('仅检测下列 '+plans.length+' 台资产，最多 3 台同时进行。\n'+plans.slice(0,8).map(x=>x.name).join('\n')+(plans.length>8?'\n其余 '+(plans.length-8)+' 台详见已选清单。':'')))return
 batch.value=plans;checkingBatch.value=true;stopBatch.value=false
 let index=0
 async function next(){
  while(!stopBatch.value&&index<plans.length){
   const row=batch.value[index++]
   row.state='检测中'
   try{
    const res=await api.post('/api/hosts/'+row.id+'/check')
    row.state=res?.ok?'成功':'失败'
    row.detail=res?.ok?(res.latency_ms!=null?res.latency_ms+' ms':'已响应'):(res?.error||res?.detail||'未返回成功状态')
   }catch(e:any){row.state='失败';row.detail=e.message||'请求失败'}
  }
 }
 try{await Promise.all([next(),next(),next()])}
 finally{
   for(const r of batch.value)if(r.state==='待检测')r.state='已跳过'
   checkingBatch.value=false
   await load()
 }
}

function clearFilters() {
  staleOnly.value=false;order.value='default'
  query.value = ''
  groupFilter.value = null
  statusFilter.value = ''
}

const canExec = computed(() => featEnabled("team_jobs") && typeHosts.value.some(isExecCapable))
const defaultPort = computed(() => {
  if (tab.value === 'database') return DB_PORTS[form.value.db_type] || 3306
  if (tab.value === 'windows') return form.value.win_mode === 'winrm' ? 5985 : 3389
  if (tab.value === 'network') return form.value.net_mode === 'ssh' ? 22 : 161
  return DEF_PORT[tab.value]
})
const execHosts = computed(() => filtered.value.filter(isExecCapable))
const execIds = computed(() => new Set<number>(execHosts.value.map(h => h.id)))
const execSelected = computed(() => selectedIds.value.filter(id => execIds.value.has(id)))
// 列表刷新、筛选或连接方式变更时移除不可见或不再可执行的勾选，清空筛选也不会重新选中。
watch(execIds, () => {
  if (selectedIds.value.length !== execSelected.value.length) selectedIds.value = execSelected.value
})
const allSelected = computed(() => execIds.value.size > 0 && execSelected.value.length === execIds.value.size)
function toggleAll() { selectedIds.value = allSelected.value ? [] : execHosts.value.map(h => h.id) }
function openExec() {
  // 与弹窗中预选 ID 同步保留打开时的可见列表，防止未完成的检测刷新后让已选行消失。
  if (execSelected.value.length) execDialog.value = { hosts: picked.value, ids: [...execSelected.value] }
}

const emptyForm = () => ({
  name: '', ip: '', port: 0, auth_type: 'password', auth_user: '', auth_secret: '',
  group_name: '默认分组', tags: '', db_type: '', db_name: '', use_ssl_bool: false,
  vendor: '', location: '', remark: '', rdp_port: 3389, win_mode: 'rdp', net_mode: 'snmp',
})
const form = ref<any>(emptyForm())

// 已有分组去重列表（第二次创建/编辑时可下拉选择）
const groupOptions = computed(() => {
  const set = new Set<string>()
  hosts.value.forEach(h => { if (h.group_name) set.add(h.group_name) })
  return [...set].sort()
})

// RDP 模式的 Windows 免凭据；其余都要
const needCreds = computed(() => !(tab.value === 'windows' && form.value.win_mode === 'rdp'))
const showUserField = computed(() => !(tab.value === 'network' && form.value.net_mode === 'snmp'))
const userPlaceholder = computed(() => {
  if (tab.value === 'database') return 'root'
  if (tab.value === 'windows') return 'Administrator'
  if (tab.value === 'network') return '设备SSH用户名'
  return 'root'
})
const secretLabel = computed(() =>
  (tab.value === 'network' && form.value.net_mode === 'snmp') ? 'SNMP Community'
  : (tab.value === 'network' ? 'SSH 密码'
  : (tab.value === 'linux' && form.value.auth_type === 'key' ? '私钥内容' : '密码')))
const secretPlaceholder = computed(() =>
  (tab.value === 'network' && form.value.net_mode === 'snmp') ? '如 public / 你的community'
  : (editing.value ? '留空=不修改' : '登录后 AES-GCM 加密存储'))
const dbNameHint = computed(() => form.value.db_type === 'oracle' ? 'service_name（如 orcl）'
  : form.value.db_type === 'redis' ? '可留空' : '数据库名（可留空）')

const canSubmit = computed(() => form.value.name && form.value.ip
  // 编辑时密码留空=不修改；新增时才必填
  && (needCreds.value ? (editing.value || form.value.auth_secret) : true)
  && (tab.value !== 'database' || form.value.db_type))

function offlineCount(key: string) { return hosts.value.filter(h => (h.asset_type || 'linux') === key && h.status === 'offline').length }
function countOf(key: string) { return hosts.value.filter(h => (h.asset_type || 'linux') === key).length }
function switchTab(k: string) {
  if (k === tab.value) return
  selectedIds.value = []
  clearFilters()
  tab.value = k
}
function onDbTypeChange() { if (DB_PORTS[form.value.db_type]) form.value.port = 0 }

// 总览入口在激活后的 nextTick 调用，复用本次刷新，避免用缓存定位离线类型。
let focusOffline = false
function focusQueue() {
  focusOffline = true
  if (loadState.value !== 'loading') void load()
}
defineExpose({ focusQueue })
function applyOfflineFocus() {
  // 表单依赖当前资产类型，弹窗关闭前不切换列表。
  if (!focusOffline || loadState.value !== 'ready' || showAdd.value || showImport.value || execDialog.value) return
  focusOffline = false
  const first = hosts.value.find(h => h.status === 'offline')
  selectedIds.value = []
  clearFilters()
  if (first) switchTab(first.asset_type || 'linux')
  statusFilter.value = 'offline'
}
watch([showAdd, showImport, execDialog], applyOfflineFocus)
// 请求返回前用户手动切换类型或筛选时，以用户当前选择为准。
watch([tab, query, groupFilter, statusFilter], () => { focusOffline = false }, { flush: 'sync' })

let loadSeq = 0
async function load() {
  const seq = ++loadSeq
  loadState.value = 'loading'
  try {
    const rows = await api.get('/api/hosts')
    if (seq !== loadSeq) return
    if (!Array.isArray(rows)) throw new Error('资产列表格式异常')
    lastLoaded.value=Date.now()
    hosts.value = rows
    loadState.value = 'ready'
    applyOfflineFocus()
  } catch {
    // 只报告列表刷新失败，避免已成功的检测、导入或保存被误报为失败。
    if (seq === loadSeq) loadState.value = 'error'
  }
}

function openAdd() {
  editing.value = null
  form.value = emptyForm()
  if (tab.value === 'linux') form.value.auth_user = 'root'
  if (tab.value === 'windows') form.value.auth_user = 'Administrator'
  if (tab.value === 'database') form.value.auth_user = 'root'
  if (tab.value === 'network') form.value.auth_user = 'snmp'
  addErr.value = ''
  showAdd.value = true
}

function openEdit(h: any) {
  editing.value = h
  form.value = { name: h.name, ip: h.ip, port: h.port, auth_type: h.auth_type,
    auth_user: h.auth_user, auth_secret: '', group_name: h.group_name, tags: h.tags,
    db_type: h.db_type, db_name: h.db_name, use_ssl_bool: h.use_ssl,
    vendor: h.vendor, location: h.location, remark: h.remark, rdp_port: h.rdp_port || 3389,
    win_mode: h.win_mode || 'rdp', net_mode: h.net_mode || 'snmp' }
  addErr.value = ''
  showAdd.value = true
}

async function rdp(h: any) {
  // 带 token 拉取 .rdp 文件并触发浏览器下载
  const tok = localStorage.getItem('aibotops_token')
  try {
    const r = await fetch(API_BASE + `/api/hosts/${h.id}/rdp`, { headers: { Authorization: 'Bearer ' + tok } })
    if (!r.ok) { const e = await r.json().catch(() => ({})); throw new Error(e.detail || ('HTTP ' + r.status)) }
    const blob = await r.blob()
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url; a.download = `${h.name}.rdp`; document.body.appendChild(a); a.click()
    a.remove(); URL.revokeObjectURL(url)
  } catch (e: any) { alert('生成 RDP 文件失败：' + e.message) }
}

async function check(h: any) {
  checking.value = h.id
  try {
    const r = await api.post(`/api/hosts/${h.id}/check`)
    await load()
    if (r && !r.ok) {
      const why = r.error || r.detail || '未知原因'
      alert(`「${h.name}」检测失败：${why}`)
    }
  } catch (e: any) {
    alert(`「${h.name}」检测失败：${e.message}`)
  } finally { checking.value = null }
}

async function checkAll() {
  if(!confirm('将检测该类型全部 '+typeHosts.value.length+' 台主机，包括未勾选及筛选外的主机。确认继续？'))return
  busy.value = true
  try {
    const rs: any[] = await api.post('/api/hosts/check-all?asset_type=' + tab.value)
    await load()
    const failed = (rs || []).filter((r: any) => !r.ok)
    if (failed.length) {
      const lines = failed.slice(0, 15).map((r: any) => `· ${r.name}: ${r.error || r.detail || '未知原因'}`)
      alert(`检测完成：${rs.length} 台，失败 ${failed.length} 台\n\n${lines.join('\n')}${failed.length > 15 ? '\n…（其余 ' + (failed.length - 15) + ' 台略）' : ''}`)
    }
  } catch (e: any) { alert('全部检测失败：' + e.message) }
  finally { busy.value = false }
}

// ---- CSV 导入导出 ----
const impFile = ref<File | null>(null)
const impPreview = ref<any>(null)
const impErr = ref('')

async function fetchBlob(path: string, fallbackName: string) {
  const tok = localStorage.getItem('aibotops_token')
  const r = await fetch(API_BASE + path, { headers: { Authorization: 'Bearer ' + tok } })
  if (!r.ok) { const e = await r.json().catch(() => ({})); throw new Error(e.detail || ('HTTP ' + r.status)) }
  const blob = await r.blob()
  const cd = r.headers.get('Content-Disposition') || ''
  const m = /filename\*?=(?:UTF-8'')?"?([^;"]+)"?/i.exec(cd)
  const fname = m ? decodeURIComponent(m[1]) : fallbackName
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url; a.download = fname; document.body.appendChild(a); a.click()
  a.remove(); URL.revokeObjectURL(url)
}

async function exportCsv() {
  try { await fetchBlob('/api/hosts/export.csv', 'hosts.csv') }
  catch (e: any) { alert('导出失败：' + e.message) }
}
async function downloadTemplate() {
  try { await fetchBlob('/api/hosts/import-template', 'template.csv') }
  catch (e: any) { alert('下载失败：' + e.message) }
}
function openImport() {
  showImport.value = true; impFile.value = null; impPreview.value = null; impErr.value = ''
}
async function onFilePick(e: Event) {
  const f = (e.target as HTMLInputElement).files?.[0]
  if (!f) return
  impFile.value = f; impPreview.value = null; impErr.value = ''
  // 干跑预览
  const fd = new FormData()
  fd.append('file', f)
  const tok = localStorage.getItem('aibotops_token')
  try {
    const r = await fetch(API_BASE + '/api/hosts/import?dry_run=true', {
      method: 'POST', headers: { Authorization: 'Bearer ' + tok }, body: fd })
    const d = await r.json()
    if (!r.ok) throw new Error(d.detail || ('HTTP ' + r.status))
    impPreview.value = d
  } catch (err: any) { impErr.value = err.message }
}
async function confirmImport() {
  if (!impFile.value) return
  busy.value = true; impErr.value = ''
  const fd = new FormData()
  fd.append('file', impFile.value)
  const tok = localStorage.getItem('aibotops_token')
  try {
    const r = await fetch(API_BASE + '/api/hosts/import?dry_run=false', {
      method: 'POST', headers: { Authorization: 'Bearer ' + tok }, body: fd })
    const d = await r.json()
    if (!r.ok) throw new Error(d.detail || ('HTTP ' + r.status))
    showImport.value = false
    await load()
    alert(`导入完成：新增 ${d.created.length} 台，跳过 ${d.skipped.length}，错误 ${d.errors.length}。\n密码为空的资产请逐台「编辑」补充凭据后检测。`)
  } catch (e: any) { impErr.value = e.message }
  finally { busy.value = false }
}

async function submit() {
  busy.value = true; addErr.value = ''
  const payload: any = {
    name: form.value.name, ip: form.value.ip, port: form.value.port || 0,
    asset_type: tab.value, group_name: form.value.group_name, tags: form.value.tags,
    location: form.value.location, remark: form.value.remark,
  }
  if (tab.value === 'network') {
    payload.net_mode = form.value.net_mode
    payload.vendor = form.value.vendor
    payload.auth_user = form.value.auth_user || (form.value.net_mode === 'ssh' ? '' : 'snmp')
    if (form.value.auth_secret) payload.auth_secret = form.value.auth_secret
  } else {
    payload.auth_user = form.value.auth_user
    payload.auth_type = form.value.auth_type
    payload.use_ssl = form.value.use_ssl_bool
    if (form.value.auth_secret) payload.auth_secret = form.value.auth_secret
  }
  if (tab.value === 'database') { payload.db_type = form.value.db_type; payload.db_name = form.value.db_name }
  if (tab.value === 'windows') { payload.win_mode = form.value.win_mode; payload.rdp_port = form.value.rdp_port || 3389 }
  try {
    if (editing.value) {
      await api.put(`/api/hosts/${editing.value.id}`, payload)
    } else {
      if (needCreds.value && !form.value.auth_secret) throw new Error('凭据不能为空')
      const created = await api.post('/api/hosts', payload)
      check(created)
    }
    showAdd.value = false
    await load()
  } catch (e: any) { addErr.value = e.message } finally { busy.value = false }
}

async function del(h: any) {
  if (!confirm(`确认删除 ${h.name} (${h.ip})？`)) return
  await api.del(`/api/hosts/${h.id}`)
  await load()
}

function fmtTime(t: string | null) {
  if (!t) return '-'
  return new Date(/(Z|[+-][0-9]{2}:?[0-9]{2})$/.test(t)?t:t+'Z').toLocaleString('zh-CN', { hour12: false })
}

// KeepAlive 首次挂载也会激活，避免首次进入重复查询。
onActivated(load)
onDeactivated(() => {
  ++loadSeq
  focusOffline = false
})
</script>

<style scoped>
button:disabled{cursor:not-allowed;opacity:.55}

.hosts-page { min-width: 0; }
.offline-count { color:var(--red); font-size:12px }
.top, .actions, .filters, .types { display: flex; align-items: center; flex-wrap: wrap; }
.top { justify-content: space-between; gap: 12px; margin-bottom: 16px; }
.top h2 { margin: 0; }
.actions { gap: 8px; }
.actions button, .empty button, .mini { display: inline-flex; align-items: center; justify-content: center; gap: 6px; white-space: nowrap; }
.actions button { padding-inline: 12px; }
.inventory { min-width: 0; padding: 0; overflow: hidden; }
.hosts-ws-tabs { margin: 0; padding: 0 18px; }
.hosts-ws-strip { padding: 12px 18px 0; margin: 0; }
@media(max-width:760px){.hosts-ws-tabs{padding:0 12px}.hosts-ws-strip{padding:10px 12px 0}}
.load-error { display: flex; align-items: center; gap: 10px; padding: 12px 16px; color: var(--red); }
.types { padding-inline: 16px; gap: 0 22px; border-bottom: 1px solid var(--border); }
.types button {
  display: inline-flex; gap: 7px; align-items: center; padding: 13px 0 11px;
  border: 0; border-bottom: 2px solid transparent; border-radius: 0; background: transparent;
  color: var(--text-dim); font-weight: 500; white-space: nowrap; box-shadow: none;
}
.types button:hover, .types button[aria-pressed="true"] { color: var(--neon); }
.types button[aria-pressed="true"] { border-bottom-color: currentColor; font-weight: 600; }
.cnt { font-size: 12px; line-height: 19px; border-radius: 6px; padding: 0 6px; background: var(--panel-2); }
.types button[aria-pressed="true"] .cnt { background: var(--neon-dim); }
.filters { padding: 14px 16px; gap: 10px; border-bottom: 1px solid var(--border); }
.search { position: relative; flex: 0 1 300px; min-width: 0; }
.search svg { position: absolute; left: 11px; top: 50%; transform: translateY(-50%); color: var(--text-dim); pointer-events: none; }
.search input { width: 100%; padding-left: 34px; }
.filters select, .search input { height: 34px; padding-block: 0; background: var(--panel); }
.filters select { min-width: 110px; max-width: 100%; }
.filters .group-filter { width: 148px; text-overflow: ellipsis; }
.clear, .operations .mini { background: transparent; border: 0; box-shadow: none; color: var(--neon); }
.clear { padding: 6px; }
.clear:hover, .operations .mini:hover:enabled { background: var(--neon-dim); }
.result { margin-left: auto; font-size: 12px; white-space: nowrap; }
.result b, .empty b { color: var(--text); font-weight: 600; }
.result, .cnt, .last-check { font-variant-numeric: tabular-nums; }
.table-wrap { width: 100%; overflow-x: auto; }
.table-wrap table { width: 100%; min-width: 920px; }
.table-wrap :is(th, td) { padding: 10px; white-space: nowrap; }
.table-wrap :is(th, td):first-child { padding-left: 16px; }
.table-wrap :is(th, td):last-child { padding-right: 16px; }
.table-wrap th { background: var(--bg-soft); }
.table-wrap tr:last-child td { border-bottom: 0; }
.table-wrap tr.selected td { background: var(--neon-dim); }
.table-wrap .pick { width: 36px; padding-right: 6px; }
.pick input { display: block; width: 14px; height: 14px; padding: 0; margin: 0; accent-color: var(--neon); }
.pick input:enabled { cursor: pointer; }
.name b, .tags, .group, .os, .hw { overflow: hidden; text-overflow: ellipsis; }
.name b { display: inline-block; vertical-align: middle; max-width: 190px; font-weight: 600; }
.tags { max-width: 190px; font-size: 12px; margin-top: 3px; }
.group { max-width: 130px; }
.os, .hw, .last-check { font-size: 12px; }
.os { max-width: 165px; }
.hw { max-width: 175px; }
.status { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; color: var(--text-dim); }
.status::before { content: ''; width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
.status.online { color: var(--green); }
.status.offline, .operations .mini.danger { color: var(--red); }
.operations .mini { padding: 4px 6px; font-size: 13px; min-width: max-content; }
.operations .mini:first-child { margin-left: -6px; }
.operations .mini.danger:hover:enabled { background: color-mix(in srgb, var(--red) 10%, transparent); }
.empty { display: grid; justify-items: center; gap: 14px; padding: 48px 16px; }
.mini { padding: 4px 10px; font-size: 12px; }
.mini-mode { font-size: 11px; padding: 0 5px; margin-left: 6px; vertical-align: middle; }
.mini-mode.orange { background: color-mix(in srgb, var(--yellow) 10%, transparent); color: var(--yellow); }
.mode-pick { display: flex; flex-direction: column; gap: 6px; margin-top: 6px; }
.mp { display: flex; align-items: center; gap: 7px; font-size: 12.5px; color: var(--text) !important; cursor: pointer;
  padding: 7px 10px; background: var(--bg-soft); border: 1px solid var(--border); border-radius: 8px; }
.mp:has(input:checked) { border-color: var(--neon); background: var(--neon-dim); }
.mp input { width: auto !important; margin: 0 !important; }
.mp em { font-style: normal; font-size: 11px; }
.rdp-note { font-size: 12px; line-height: 1.7; background: var(--bg-soft); border: 1px solid var(--border);
  border-radius: 8px; padding: 10px 12px; }
.rdp-note input { width: 100%; box-sizing: border-box; }
.mask { position: fixed; inset: 0; background: rgba(5,8,15,.7); backdrop-filter: blur(3px);
  display: flex; align-items: center; justify-content: center; z-index: 50; }
.modal { width: min(560px, calc(100% - 24px)); max-height: 88vh; overflow-y: auto; }
.modal h3 { margin-bottom: 16px; color: var(--neon); }
.form { display: flex; flex-direction: column; gap: 12px; }
.form label { display: flex; flex-direction: column; gap: 5px; font-size: 12.5px; color: var(--text-dim); }
.form em { font-style: normal; font-size: 10.5px; }
.row2 { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.modal-actions { display: flex; justify-content: flex-end; gap: 10px; margin-top: 18px; }
.err { color: var(--red); font-size: 12.5px; margin-top: 10px; }
.imp-steps { margin-bottom: 12px; }
.imp-steps p { font-size: 12px; line-height: 1.8; margin-bottom: 8px; }
.imp-act { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }
.pick-file { display: inline-flex; align-items: center; cursor: pointer; border: 1px solid var(--border);
  border-radius: 7px; padding: 4px 12px; background: var(--bg-soft); color: var(--text); font-size: 12px; }
.pick-file:hover { border-color: var(--neon); color: var(--neon); }
.imp-preview { border: 1px solid var(--border); border-radius: 9px; padding: 10px 12px; margin-bottom: 10px;
  max-height: 300px; overflow-y: auto; }
.imp-sum { display: flex; gap: 8px; align-items: center; margin-bottom: 8px; flex-wrap: wrap; }
.imp-table { width: 100%; font-size: 12px; }
.imp-table td { padding: 3px 6px; border-bottom: 1px solid var(--border); }
.imp-table .tag { font-size: 9.5px; }
.red { color: var(--red); }
@media (max-width: 920px) {
  .types { gap: 0 16px; }
  .filters { gap: 8px; }
  .search { flex: 1 0 100%; }
  .filters select { flex: 1 1 110px; }
}
@media (max-width: 600px) {
  .actions button { font-size: 12px; padding-inline: 8px; }
  .types { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0 8px; padding-inline: 10px; }
  .types button { font-size: 12px; justify-content: center; gap: 4px; padding-block: 10px; }
  .filters { padding: 12px 10px; }
  .row2 { grid-template-columns: minmax(0, 1fr); }
}
.stat-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;padding:14px 16px 0}
.stat-grid button{background:var(--bg-soft);color:var(--text-dim);padding:12px 16px;display:flex;flex-wrap:wrap;gap:6px;align-items:center;justify-content:space-between;white-space:normal;text-align:left}
.stat-grid strong{font-size:23px;color:var(--text)}.stat-grid .online strong{color:var(--green)}.stat-grid .offline strong,.batch-errors{color:var(--red)}
.stat-grid button[aria-pressed=true]{background:var(--neon-dim);border-color:var(--neon);color:var(--neon)}
.bulk,.batch-line{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.bulk,.batch{padding:12px 16px;background:var(--neon-dim);font-size:13px;line-height:1.8;overflow-wrap:anywhere}
.list-picked,.batch-errors,.batch details{display:block;max-height:155px;overflow:auto}
.list-picked span{display:block}.bulk details[open]{width:100%}summary{cursor:pointer;color:var(--neon)}
.batch progress{width:100%;height:7px;accent-color:var(--neon)}
@media(max-width:850px){.stat-grid{grid-template-columns:repeat(2,minmax(0,1fr));padding:10px;gap:6px}.stat-grid button{padding:9px;font-size:12px}.stat-grid strong{font-size:18px}}
</style>
