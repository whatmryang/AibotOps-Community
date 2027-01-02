<template>
  <div class="page">
    <div class="ws-head">
      <div class="ws-title">
        <h2>文件管理</h2>
        <span v-if="hostId && activeHost" class="ws-pill" :class="dirError ? 'err' : 'ok'">
          {{ dirError ? '目录异常' : 'SFTP · ' + activeHost.name }}
        </span>
      </div>
      <div class="ws-acts">
        <select v-model.number="hostId" class="host-sel" aria-label="选择文件主机" :disabled="busy || showEditor || showDist" @change="onHostChange">
          <option :value="0" disabled>选择主机…</option>
          <option v-for="h in hosts" :key="h.id" :value="h.id">{{ h.name + ' (' + h.ip + ')' }}</option>
        </select>
        <button v-if="hostId" @click="go(path)" :disabled="loading || busy">刷新</button>
      </div>
    </div>

    <div class="card" v-if="hostError">{{ hostError }} <button @click="loadHosts">重新加载</button></div>

    <template v-if="hostId">
      <!-- 统一资源管理器工具栏 -->
      <div class="ws-toolbar file-toolbar">
        <button class="mini" @click="goUp" :disabled="path === '/'" title="返回上级">↑ 上级</button>
        <div class="file-crumbs">
          <button type="button" class="crumb" @click="go('/')">/</button>
          <template v-for="(item, i) in crumbs" :key="i">
            <span class="dim">/</span>
            <button type="button" class="crumb" @click="go('/' + crumbs.slice(0, i + 1).join('/'))">{{ item }}</button>
          </template>
        </div>
        <input v-model="pathInput" class="mono path-input" @keyup.enter="go(pathInput)" placeholder="/etc" />
        <button class="mini primary" @click="go(pathInput)">前往</button>
        <div class="ws-spacer" v-if="!busy && !dirError && !loading && isAdmin">
          <button class="mini" @click="newItem(true)">＋ 目录</button>
          <button class="mini" @click="newItem(false)">＋ 文件</button>
          <button class="mini" @click="toggleUpload()">⇧ 上传</button>
          <button v-if="filtered.some(e => !e.is_dir)" class="mini" @click="openDist">分发文件</button>
        </div>
      </div>

      <div v-if="showUpload" class="ws-toolbar">
        <input type="file" ref="fileInput" />
        <span class="dim small">{{ '上传到 ' + path + '（≤20 MB）' }}</span>
        <div class="ws-spacer">
          <button class="mini" @click="showUpload = false">取消</button>
          <button class="mini primary" @click="doUpload" :disabled="busy">确认上传</button>
        </div>
      </div>

      <div v-if="notice" class="file-note" role="status">{{ notice }}</div>
      <div class="card file-error" v-if="dirError">{{ dirError }} <button class="mini" @click="go(pathInput)">重试</button></div>

      <div v-else class="ws-table-card file-table">
        <div class="file-subbar">
          <span class="dim small">{{ filtered.length + ' / ' + entries.length + ' 项' }}</span>
          <input v-model="query" type="search" placeholder="筛选当前目录文件名" aria-label="筛选当前目录" class="file-filter" />
          <select v-model="sort" aria-label="排序">
            <option value="name">按名称</option>
            <option value="time">最近修改</option>
            <option value="size">大小降序</option>
          </select>
        </div>
        <table>
          <thead>
            <tr><th style="width:44%">名称</th><th>大小</th><th>修改时间</th><th>权限</th><th style="width:210px">操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="e in filtered" :key="e.path" class="ws-row-click" @click="e.is_dir ? go(e.path) : preview(e)">
              <td class="name-cell">
                <span class="fbadge" :class="e.is_dir ? 'dir' : 'file'">{{ e.is_dir ? 'DIR' : 'FILE' }}</span>
                <span class="fname">{{ e.name }}</span>
              </td>
              <td class="dim mono small">{{ e.is_dir ? '—' : fmtSize(e.size) }}</td>
              <td class="dim mono small">{{ e.mtime }}</td>
              <td class="dim mono small">{{ e.mode }}</td>
              <td class="file-ops" @click.stop>
                <button v-if="!e.is_dir" class="mini" @click="preview(e)">预览</button>
                <button v-if="!e.is_dir && !demo" class="mini" @click="dl(e)">下载</button>
                <template v-if="isAdmin">
                  <button v-if="!e.is_dir" class="mini" @click="edit(e)">编辑</button>
                  <button class="mini danger" @click="rm(e)">删除</button>
                </template>
              </td>
            </tr>
            <tr v-if="!filtered.length"><td colspan="5" class="dim empty">{{ loading ? '加载中…' : entries.length ? '没有匹配的文件' : '（空目录）' }}</td></tr>
          </tbody>
        </table>
      </div>

      <!-- 三级右侧宽抽屉：文件检视与编辑 -->
      <WsDrawer
        :open="showEditor"
        wide
        :title="(dirty ? '未保存 · ' : '') + (editing ? '编辑文件' : '文件预览') + (curFile ? ' · ' + curFile.name : '')"
        :subtitle="(activeHost?.name || '') + (curFile ? ' · ' + curFile.path : '')"
        @close="closeEditor()"
      >
        <template #badge>
          <span class="tag" :class="editing ? 'orange' : 'blue'">{{ editing ? '编辑中' : '只读' }}</span>
          <span v-if="editorTruncated" class="tag orange">仅加载前 512 KB</span>
        </template>
        <div class="ws-drawer-sec file-editor-sec">
          <textarea v-model="editorText" class="mono editor" :readonly="!editing || busy" spellcheck="false"></textarea>
        </div>
        <div v-if="savedBackup" class="dim small">{{ '已自动备份：' + savedBackup }}</div>
        <template #footer>
          <button @click="closeEditor()">{{ editing ? '取消' : '关闭' }}</button>
          <template v-if="editing && isAdmin">
            <button @click="editing = false" :disabled="busy" v-if="canEdit">切回只读</button>
            <button class="primary" @click="save" :disabled="busy || !dirty || !canEdit">保存（自动备份）</button>
          </template>
          <button v-else-if="canEdit && isAdmin" class="primary" @click="editing = true">进入编辑</button>
        </template>
      </WsDrawer>

      <!-- 跨机分发弹窗 -->
      <div class="ws-modal-mask" v-if="showDist" @click.self="!busy && (showDist = false)">
        <div class="ws-modal">
          <div class="dlg">
            <h3>批量分发文件</h3>
            <label>源文件
              <select v-model="distSource" :disabled="busy || !!distResult.length" @change="distPath = distSource" class="mono">
                <option v-for="e in entries.filter(x => !x.is_dir)" :key="e.path" :value="e.path">{{ e.name }}</option>
              </select>
            </label>
            <label>目标绝对路径 <input v-model="distPath" :disabled="busy || !!distResult.length" class="mono" placeholder="/etc/nginx/conf.d/app.conf" /></label>
            <label>目标主机（多选）
              <div class="host-picks">
                <label v-for="h in hosts.filter(x => x.id !== hostId && x.asset_type !== 'database')" :key="h.id" class="chk">
                  <input type="checkbox" :value="h.id" v-model="distHosts" :disabled="busy || !!distResult.length" />{{ h.name }}
                </label>
              </div>
            </label>
            <div v-if="distResult.length" class="dist-res">
              <div v-for="r in distResult" :key="r.host_id" :class="r.ok ? 'ok' : 'err'">
                {{ (r.ok ? '成功 ' : r.uncertain ? '结果未知 ' : '失败 ') + r.host + ' · #' + r.host_id }}
                <span class="dim">{{ r.ok ? (r.size + ' B') : r.error }}</span>
              </div>
            </div>
            <div class="dlg-act">
              <button @click="!busy && (showDist = false)">关闭</button>
              <button class="primary" @click="doDist" :disabled="busy || !distSource || !distPath.startsWith('/') || distPath.endsWith('/') || (distResult.length ? !retryIds.length : !distHosts.length)">
                {{ busy ? '分发中…' : distResult.length ? '仅重试失败项' : '确认分发' }}
              </button>
            </div>
          </div>
        </div>
      </div>
    </template>

    <div v-else class="card empty dim">选择上方一台 Linux / SSH 模式网络设备，即可通过 SFTP 安全浏览、预览与编辑文件。</div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { api, API_BASE } from '../api'
import { auth } from '../auth'
import WsDrawer from '../components/WsDrawer.vue'

const hosts = ref<any[]>([])
const hostId = ref(0)
const path = ref('/')
const pathInput = ref('/')
const entries = ref<any[]>([])
const loading = ref(false)
const busy = ref(false)
const showUpload = ref(false)
const showEditor = ref(false)
const showDist = ref(false)
const editing = ref(false)
const editorText = ref('')
const editorTruncated = ref(false)
const editorBinary = ref(false)
const savedBackup = ref('')
const curFile = ref<any>(null)
const fileInput = ref<any>(null)
const distSource = ref('')
const distPath = ref('')
const distHosts = ref<number[]>([])
const distResult = ref<any[]>([])
const demo = import.meta.env.MODE === 'demo'
const isAdmin = computed(() => auth.user?.is_admin)
const canEdit = computed(() => !!version.value && !editorBinary.value && !editorTruncated.value)

const fmtSize = (n: number) => n >= 1048576 ? (n / 1048576).toFixed(1) + ' MB' : n >= 1024 ? (n / 1024).toFixed(1) + ' KB' : n + ' B'

const hostError = ref(''), dirError = ref(''), notice = ref(''), query = ref(''), sort = ref('name'), original = ref(''), version = ref('')
const activeHost = computed(() => hosts.value.find(h => h.id === hostId.value))
const filtered = computed(() => entries.value.filter(e => e.name.toLowerCase().includes(query.value.trim().toLowerCase())).sort((a, b) =>
  Number(b.is_dir) - Number(a.is_dir) || (sort.value === 'size' ? b.size - a.size : sort.value === 'time' ? (b.mtime || '').localeCompare(a.mtime || '') : a.name.localeCompare(b.name, 'zh-CN', { numeric: true }))))
const crumbs = computed(() => path.value.split('/').filter(Boolean))
let seq = 0
const dirty = computed(() => editorText.value !== original.value)
const join = (name: string) => path.value.replace(/\/$/, '') + '/' + name
const validName = (name: string) => name && name.trim() && !['.', '..'].includes(name) && !/[\\/\u0000]/.test(name)
function warnLeave(e: BeforeUnloadEvent) { if (dirty.value && showEditor.value) { e.preventDefault(); e.returnValue = '' } }
onBeforeUnmount(() => { seq++; window.removeEventListener('beforeunload', warnLeave) })
async function loadHosts() {
  try {
    const all = await api.get('/api/hosts')
    hosts.value = all.filter((h: any) => !h.asset_type || h.asset_type === 'linux' || (h.asset_type === 'network' && h.net_mode === 'ssh'))
    hostError.value = ''
  } catch { hostError.value = '主机列表暂不可用' }
}
function onHostChange() {
  showUpload.value = false; showDist.value = false; showEditor.value = false; notice.value = ''; entries.value = []
  path.value = '/'; pathInput.value = '/'; go('/')
}
async function go(p: string, keep = false) {
  if (!hostId.value || busy.value) return
  const key = ++seq
  const id = hostId.value
  const dest = p || '/'
  if (!dest.startsWith('/')) { dirError.value = '请输入绝对路径'; loading.value = false; return }
  loading.value = true; dirError.value = ''; showUpload.value = false
  if (!keep) notice.value = ''
  if (dest !== path.value || !keep) query.value = ''
  pathInput.value = dest
  entries.value = []
  try {
    const r = await api.get('/api/files/' + id + '/ls?path=' + encodeURIComponent(dest))
    if (key !== seq || hostId.value !== id) return
    if (!Array.isArray(r.entries) || typeof r.path !== 'string') throw Error('目录响应异常')
    entries.value = r.entries; path.value = r.path; pathInput.value = r.path
  } catch (e: any) { if (key === seq) dirError.value = e.message || '目录读取异常' }
  finally { if (key === seq) loading.value = false }
}
function goUp() { go('/' + crumbs.value.slice(0, -1).join('/')) }
async function preview(e: any, write = false) {
  if (busy.value || loading.value || dirError.value) return
  const key = ++seq, id = hostId.value
  notice.value = '正在读取 ' + e.name
  try {
    const r = await api.get('/api/files/' + id + '/read?path=' + encodeURIComponent(e.path))
    if (key !== seq || hostId.value !== id) return
    if (typeof r.content !== 'string') throw Error('预览数据不完整')
    curFile.value = { ...e, host: id }; savedBackup.value = ''
    editorBinary.value = !!r.binary; editorTruncated.value = !!r.truncated
    version.value = r.version || ''
    original.value = editorText.value = r.binary ? '二进制或非 UTF-8 文件，请下载查看' : r.content
    editing.value = write && canEdit.value
    showEditor.value = true; notice.value = ''
  } catch (err: any) { if (key === seq) notice.value = err.message || '预览异常' }
}
function edit(e: any) { preview(e, true) }
function closeEditor() {
  if (busy.value || (dirty.value && !confirm('放弃未保存的修改？'))) return
  showEditor.value = false; editorText.value = original.value
}
async function save() {
  if (!dirty.value || busy.value || !canEdit.value || curFile.value.host !== hostId.value) return
  busy.value = true
  try {
    const r = await api.put('/api/files/' + hostId.value + '/write', { path: curFile.value.path, content: editorText.value, backup: true, expected: version.value })
    if (!r.ok || !r.backup || !r.version) throw Error('保存结果不完整，请核对远端文件')
    savedBackup.value = r.backup; version.value = r.version; original.value = editorText.value; editing.value = false
    notice.value = '已保存 ' + curFile.value.path
  } catch (e: any) { alert(e.message || '保存失败，草稿已保留'); return }
  finally { busy.value = false }
  await go(path.value, true)
}
async function dl(e: any) {
  try {
    const resp = await fetch(API_BASE + '/api/files/' + hostId.value + '/download?path=' + encodeURIComponent(e.path), { headers: { Authorization: 'Bearer ' + localStorage.getItem('aibotops_token') } })
    if (!resp.ok) throw Error((await resp.json().catch(() => ({}))).detail || '下载失败')
    const url = URL.createObjectURL(await resp.blob())
    const a = document.createElement('a'); a.href = url; a.download = e.name; a.click()
    window.setTimeout(() => URL.revokeObjectURL(url), 30000)
  } catch (e: any) { alert(e.message) }
}
async function mutate(run: () => Promise<any>, msg: string) {
  if (busy.value || dirError.value || loading.value) return
  ++seq; busy.value = true
  try { await run(); notice.value = msg }
  catch (e: any) { notice.value = '未确认成功 · ' + (e.message || '请刷新目录核对'); return }
  finally { busy.value = false }
  await go(path.value, true)
}
function rm(e: any) {
  if (!confirm('从 ' + activeHost.value.name + ' 删除 ' + e.path + '？' + (e.is_dir ? '仅可删除空目录。' : '操作不可撤销。'))) return
  return mutate(() => api.del('/api/files/' + hostId.value + '/rm?path=' + encodeURIComponent(e.path)), '已删除 ' + e.name)
}
function newItem(folder: boolean) {
  const name = prompt(folder ? '新目录名' : '新文件名')
  if (!name) return
  if (!validName(name) || entries.value.some(e => e.name === name)) return alert('名称无效或已存在')
  const p = join(name)
  return mutate(() => folder ? api.post('/api/files/' + hostId.value + '/mkdir?path=' + encodeURIComponent(p)) : api.put('/api/files/' + hostId.value + '/write', { path: p, content: '', exclusive: true }), '已创建 ' + name)
}
async function doUpload() {
  const f = fileInput.value?.files?.[0]
  if (!f || !validName(f.name) || f.size > 20 * 1024 * 1024) return alert('请选择不超过 20 MB 的有效文件')
  const existing = entries.value.find(e => e.name === f.name)
  if (existing?.is_dir) return alert('已存在同名目录')
  if (existing && !confirm('将覆盖 ' + activeHost.value.name + ' 的 ' + join(f.name) + '，确认上传？')) return
  await mutate(async () => {
    const fd = new FormData(); fd.append('file', f)
    const res = await fetch(API_BASE + '/api/files/' + hostId.value + '/upload?exclusive=' + (!existing) + '&path=' + encodeURIComponent(join('')), { method: 'POST', headers: { Authorization: 'Bearer ' + localStorage.getItem('aibotops_token') }, body: fd })
    const r = await res.json()
    if (!res.ok || !r.ok) throw Error(r.detail || '上传未完成')
  }, '上传完成 · ' + f.name)
}
function toggleUpload() { ++seq; notice.value = ''; showUpload.value = !showUpload.value }
function openDist() {
  ++seq; notice.value = ''
  const first = filtered.value.find(e => !e.is_dir)
  distSource.value = first?.path || ''; distPath.value = distSource.value; distHosts.value = []; distResult.value = []; showDist.value = true
}
const retryIds = computed(() => distResult.value.filter(r => !r.ok && !r.uncertain && r.host_id).map(r => r.host_id))
async function doDist() {
  const ids = distResult.value.length ? retryIds.value : distHosts.value
  if (busy.value || !ids.length || !distSource.value || !distPath.value.startsWith('/') || distPath.value.endsWith('/')) return
  const target = hosts.value.filter(t => ids.includes(t.id)).map(t => t.name + ' · ' + t.ip)
  if (!confirm('从 ' + activeHost.value.name + ' 读取 ' + distSource.value + '，写入下列 ' + ids.length + ' 台主机的 ' + distPath.value + '。同名文件将被覆盖。\n' + target.join('\n'))) return
  busy.value = true
  try {
    const r = await api.post('/api/files/distribute', { host_ids: ids, path: distPath.value, source_host_id: hostId.value, source_path: distSource.value })
    if (!Array.isArray(r.results) || ids.some(id => !r.results.some((x: any) => x.host_id === id))) throw Error()
    distResult.value = [...distResult.value.filter(x => !ids.includes(x.host_id)), ...r.results]
  } catch {
    distResult.value = [...distResult.value.filter(x => !ids.includes(x.host_id)), ...hosts.value.filter(h => ids.includes(h.id)).map(h => ({ host_id: h.id, host: h.name, ok: false, uncertain: true, error: '结果未知，请先核对远端文件' }))]
  } finally { busy.value = false }
}
onMounted(() => { loadHosts(); window.addEventListener('beforeunload', warnLeave) })
</script>

<style scoped>
.host-sel { min-width: 240px; min-height: 34px; }
.file-crumbs { display: inline-flex; align-items: center; gap: 3px; flex-wrap: wrap; padding: 3px 8px; border-radius: 7px; background: var(--bg-soft); border: 1px solid var(--border); font-size: 12.5px; }
.crumb { background: transparent; border: 0; padding: 2px 4px; color: var(--neon); font-family: Consolas, monospace; font-size: 12.5px; cursor: pointer; }
.crumb:hover { text-decoration: underline; }
.path-input { flex: 1 1 160px; min-width: 120px; }
.file-subbar { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; padding: 10px 14px; border-bottom: 1px solid var(--line); background: #fbfcfe; }
.file-filter { margin-left: auto; min-width: 160px; max-width: 260px; min-height: 30px; }
.name-cell { display: flex; align-items: center; gap: 8px; cursor: pointer; color: var(--text); }
.fname { overflow-wrap: anywhere; }
.name-cell:hover .fname { color: var(--neon); }
.fbadge { font-size: 10px; font-weight: 700; padding: 2px 6px; border-radius: 4px; letter-spacing: .03em; flex: none; }
.fbadge.dir { background: #e8f0fe; color: var(--neon); }
.fbadge.file { background: #f1f5f9; color: #52657d; }
.file-ops { display: flex; gap: 5px; white-space: nowrap; }
.file-note { padding: 10px 14px; margin-bottom: 10px; border-radius: 8px; background: var(--neon-dim); color: var(--text); font-size: 13px; }
.file-error { padding: 12px 14px; color: var(--red); font-size: 13px; margin-bottom: 10px; }
.file-editor-sec { flex: 1; display: flex; }
.editor { width: 100%; min-height: 62vh; flex: 1; resize: vertical; background: #0f172a; color: #e2e8f0; border: 1px solid #1e293b; border-radius: 9px; padding: 12px 14px; font-size: 12.5px; line-height: 1.65; white-space: pre; overflow: auto; }
.tag { font-size: 11px; padding: 2px 7px; border-radius: 4px; }
.tag.blue { background: #ecf3ff; color: var(--neon); }
.tag.orange { background: #fff4e2; color: #a85a08; }
.dlg h3 { margin: 0 0 12px; font-size: 16px; }
.dlg { display: flex; flex-direction: column; gap: 10px; }
.dlg label { display: flex; flex-direction: column; gap: 5px; font-size: 12.5px; color: var(--text-dim); }
.dlg input, .dlg select { background: var(--panel); border: 1px solid var(--control); color: var(--text); border-radius: 6px; padding: 7px 10px; font-size: 13px; }
.dlg-act { display: flex; justify-content: flex-end; gap: 8px; margin-top: 8px; }
.host-picks { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 4px; }
.chk { flex-direction: row !important; align-items: center; gap: 5px !important; font-size: 12.5px; }
.dist-res { margin-top: 6px; font-size: 12.5px; display: flex; flex-direction: column; gap: 4px; }
.dist-res .ok { color: var(--green); }
.dist-res .err { color: var(--red); }
.empty { text-align: center; padding: 34px !important; font-size: 13px; }
.small { font-size: 11.5px; }
.mini { padding: 3px 9px; font-size: 11.5px; }
.mini.primary { background: var(--neon); border-color: var(--neon); color: #fff; }
.mini.danger { color: var(--red); }
.mono { font-family: Consolas, monospace; }
@media (max-width: 740px) {
  .host-sel { width: 100%; min-width: 0; }
  .file-filter { margin-left: 0; max-width: none; width: 100%; }
}
</style>
