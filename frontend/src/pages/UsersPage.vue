<template>
  <div class="page">
    <div class="ws-head">
      <div class="ws-title">
        <h2>账号与权限</h2>
        <span class="ws-pill" v-if="view==='list' && !loading">{{ total }} 人</span>
      </div>
      <div class="ws-acts">
        <button v-if="!demo && view==='list'" class="btn primary" @click="openCreate">新建用户</button>
      </div>
    </div>
    <div class="ws-tabs" role="tablist" aria-label="账号与权限视图">
      <button type="button" role="tab" :class="{ on: view==='list' }" :aria-selected="view==='list'" @click="view='list'">用户列表</button>
      <button type="button" role="tab" :class="{ on: view==='matrix' }" :aria-selected="view==='matrix'" @click="view='matrix'">角色权限对比</button>
      <button v-if="showOrgsTab" type="button" role="tab" :class="{ on: view==='orgs' }" :aria-selected="view==='orgs'" @click="view='orgs'">租户与配额</button>
    </div>
    <p v-if="demo && view!=='orgs'" class="dim">只读样例 · 自建实例的管理员可创建用户、调整角色、重置密码和停用账号。</p>
    <p v-if="error && view!=='orgs'" class="error" role="alert">{{error}} <button @click="load()">重试</button></p>
    <p v-if="notice && view!=='orgs'" class="grant" role="status">{{notice}}</p>
    <OrgsPage v-if="view==='orgs' && showOrgsTab" class="ws-embedded" />
    <div class="card matrix" v-else-if="view==='matrix'">
      <div class="dim">当前内置权限 · 平台全局配置仅限平台管理员。实际操作还受组织范围和产品版本约束。</div>
      <label class="only"><input type="checkbox" v-model="diffOnly"/> 仅看所选角色的差异</label>
      <template v-if="diffOnly">
        <select v-model="left"><option v-for="r in roles" :key="r.role" :value="r.role">{{ r.label }}</option></select>
        与 <select v-model="right"><option v-for="r in roles" :key="r.role" :value="r.role">{{ r.label }}</option></select>
      </template>
      <table><thead><tr><th>权限</th><th v-for="r in columns" :key="r.role">{{ r.label }} · {{ r.perms.length }}</th></tr></thead>
      <tbody><tr v-for="k in keys" :key="k"><td>{{ names[k]||k }}</td><td v-for="r in columns" :key="r.role"><b v-if="r.perms.includes(k)" class="grant">允许</b><span class="dim" v-else>—</span></td></tr></tbody></table>
      <p v-if="!keys.length" class="dim">当前无权限差异</p>
    </div>
    <template v-else>
    <div class="cards">
      <button v-for="r in roles" :key="r.role" :class="{selected:role===r.role}" @click="role=role===r.role?'':r.role;load()">
        <b>{{r.label}}</b><span class="dim">{{r.perms.length}} 项操作权限</span>
      </button>
    </div>
    <div class="card">
      <form class="filters" @submit.prevent="load()">
        <input v-model.trim="q" placeholder="用户名或邮箱" type="search"/>
        <select v-model="state" @change="load()"><option value="">全部状态</option><option value="enabled">启用</option><option value="disabled">已停用</option><option value="unverified">邮箱未验证</option><option value="never">从未登录</option></select>
        <input v-if="platform&&featEnabled('multitenant')" type="number" min="1" v-model="org" placeholder="组织编号" style="width:110px"/>
        <button type="submit">查询</button><button type="button" @click="role=state=q=org='';load()">重置</button>
        <span class="dim">{{loading?'加载中…':'共 '+total+' 人'}}</span>
      </form>
      <div class="people">
        <article v-for="u in users" :key="u.id">
          <div><b>{{u.username}}</b><span v-if="u.id===me?.id" class="tag cyan">我</span><span class="tag" :class="u.is_active?'green':'red'">{{u.is_active?'启用':'已停用'}}</span>
            <p class="dim">{{u.email}} <span v-if="!u.email_verified">· 未验证</span></p></div>
          <div>{{label(u.role)}}<span v-if="featEnabled('multitenant')"> · 组织 #{{u.org_id}}</span><p class="dim">{{u.source==='cnaibot'?'导入账号':'本地账号'}}</p></div>
          <div class="dim">最近登录<p>{{u.last_login_at?fmt(u.last_login_at):'从未登录'}}</p></div>
          <div v-if="!demo" class="actions">
            <button class="mini" @click="trace(u)">变更记录</button>
            <button class="mini" v-if="editable(u)" @click="plan(u,'role')">改角色</button>
            <button class="mini" v-if="editable(u)||me?.id===u.id" @click="plan(u,'reset')">重置密码</button>
            <button class="mini" v-if="editable(u)" @click="plan(u,'active')">{{u.is_active?'停用':'启用'}}</button>
            <button class="mini danger" v-if="editable(u)&&!u.is_active&&u.source!=='cnaibot'" @click="plan(u,'delete')">删除</button>
          </div>
        </article>
      </div>
      <div class="empty dim" v-if="!loading&&!error&&!users.length">没有符合条件的用户</div>
      <div class="pager"><button :disabled="loading||num<=1" @click="load(num-1)">上一页</button> 第 {{num}} 页 <button :disabled="loading||num*30>=total" @click="load(num+1)">下一页</button></div>
    </div>
    </template>
    <div v-if="target" class="mask" @click.self="close">
      <div class="dlg" role="dialog">
        <h3>{{verbs[verb]}} · {{target.username}}</h3>
        <p class="dim">组织 #{{target.org_id}} · 当前角色为{{label(target.role)}}</p>
        <template v-if="verb==='role'">
          <label>新角色<select v-model="next"><option v-for="r in choices" :key="r.role" :value="r.role">{{ r.label }}</option></select></label>
          <p class="grant">新增 · {{difference(next,target.role)}}</p>
          <p class="danger">收回 · {{difference(target.role,next)}}</p>
          <p class="dim">保存后按新角色校验后续请求。已打开的终端不会自动断开。</p>
        </template>
        <template v-else-if="verb==='reset'">
          <label>新密码<input type="password" autocomplete="new-password" v-model="pw" maxlength="128" placeholder="10 至 128 位"/></label>
          <label>再次输入<input type="password" autocomplete="new-password" v-model="repeat"/></label>
          <p class="dim">重置密码不会主动注销已登录会话。</p>
        </template>
        <label v-else-if="verb==='delete'">删除无法撤销，请输入用户名确认<input v-model="confirmName"/></label>
        <p v-else>{{target.is_active?'停用后将拒绝新的登录和受保护接口请求。':'确认恢复该账号的访问权限？'}}</p>
        <p class="error" v-if="problem">{{problem}}</p>
        <div class="dlg-act"><button :disabled="busy" @click="close">取消</button><button class="btn primary" :disabled="busy||invalid" @click="commit">确认{{verbs[verb]}}</button></div>
      </div>
    </div>
    <!-- 新建弹窗 -->
    <div class="mask" v-if="showCreate" @click.self="close">
      <div class="dlg">
        <h3>新建用户</h3>
        <p class="dim">新用户将加入当前组织 #{{me?.org_id||1}}</p><template v-if="!createdPw"><label>用户名<input v-model="form.username" placeholder="3-20 字符" /></label>
        <label>邮箱<input v-model="form.email" type="email" placeholder="user@example.com" /></label>
        <label>初始密码<input v-model="form.password" type="password" autocomplete="new-password" maxlength="128" placeholder="10 位起，留空自动生成（随创建响应返回一次）" /></label>
        <label>角色
          <select v-model="form.role">
            <option v-for="r in choices" :key="r.role" :value="r.role">{{ r.label }}（{{ r.perms.length }}项权限）</option>
          </select>
        </label>
        <label class="chk"><input type="checkbox" v-model="form.send_verify" /> 发送邮箱验证邮件</label>
        </template><p v-if="problem" class="error">{{problem}}</p><div v-if="createdPw" class="created-pw">
          创建成功。{{emailNote}}<div v-if="createdPw!=='manual'"><button @click="reveal=!reveal">{{reveal?'隐藏':'查看初始密码（关闭后不可查看）'}}</button><code v-if="reveal">{{ createdPw }}</code></div>
        </div>
        <div class="dlg-act">
          <button class="btn" @click="close" :disabled="busy">关闭</button>
          <button class="btn primary" v-if="!createdPw" @click="doCreate" :disabled="busy || !form.username || !form.email">创建</button>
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

const demo=import.meta.env.MODE==='demo'
const samples=demo?{"roles": [{"role": "admin", "label": "管理员", "perms": ["asset_manage", "cron_manage", "exec_approve", "exec_submit", "file_write", "kb_write", "monitor_manage", "report_manage", "service_manage", "settings_manage", "term_open", "user_manage", "vuln_manage", "waf_manage"]}, {"role": "operator", "label": "运维", "perms": ["asset_manage", "cron_manage", "exec_approve", "exec_submit", "file_write", "kb_write", "monitor_manage", "report_manage", "service_manage", "term_open", "vuln_manage", "waf_manage"]}, {"role": "dev", "label": "开发", "perms": ["exec_submit", "file_write", "kb_write", "term_open"]}, {"role": "viewer", "label": "只读", "perms": []}], "all_perms": ["asset_manage", "exec_submit", "exec_approve", "file_write", "term_open", "monitor_manage", "waf_manage", "cron_manage", "vuln_manage", "report_manage", "service_manage", "kb_write", "user_manage", "settings_manage"]}:null
const users = ref<any[]>([])
const roles = ref<any[]>([])
const q = ref('')
const busy = ref(false)
const showCreate = ref(false)
const createdPw = ref('')
const form = ref<any>({ username: '', email: '', password: '', role: 'viewer', send_verify: true })
const me=computed(()=>auth.user),platform=computed(()=>isPlatformAdmin())
const fmt=(t:string)=>new Date(t+'Z').toLocaleString('zh-CN',{hour12:false})
const names:Record<string,string>={asset_manage:'资产管理',exec_submit:'提交任务',exec_approve:'审批任务',file_write:'文件写入',term_open:'Web 终端',monitor_manage:'监控告警',waf_manage:'WAF 管理',cron_manage:'定时任务',vuln_manage:'漏洞处置',report_manage:'报表管理',service_manage:'服务拨测',kb_write:'知识库写入',user_manage:'用户管理',settings_manage:'系统管理'}
const state=ref(''),role=ref(''),org=ref(''),total=ref(0),num=ref(1),loading=ref(false),error=ref('')
const view = ref<'list' | 'matrix' | 'orgs'>('list')
const showOrgsTab = computed(() => !demo && platform.value && featEnabled('multitenant'))
const matrix = computed({ get: () => view.value === 'matrix', set: (v: boolean) => { view.value = v ? 'matrix' : 'list' } })
const diffOnly=ref(false),left=ref('operator'),right=ref('dev'),all=ref<string[]>([])
function onUsersTab(e: Event) {
  const target = (e as CustomEvent).detail
  if (target === 'orgs' && showOrgsTab.value) view.value = 'orgs'
  else if (target === 'matrix') view.value = 'matrix'
  else view.value = 'list'
}
const choices=computed(()=>roles.value.filter(r=>platform.value||r.role!=='admin'))
const columns=computed(()=>roles.value.filter(r=>!diffOnly.value||[left.value,right.value].includes(r.role)))
const perms=(r:string):string[]=>roles.value.find(x=>x.role===r)?.perms||[]
const label=(r:string)=>roles.value.find(x=>x.role===r)?.label||r
const keys=computed(()=>all.value.filter(k=>!diffOnly.value||perms(left.value).includes(k)!==perms(right.value).includes(k)))
const difference=(a:string,b:string)=>perms(a).filter(k=>!perms(b).includes(k)).map(k=>names[k]||k).join('、')||'无'
const editable=(u:any)=>me.value?.id!==u.id&&(platform.value||u.role!=='admin')
const notice=ref(''),problem=ref(''),reveal=ref(false),emailNote=ref(''),target=ref<any>(null),verb=ref(''),next=ref(''),pw=ref(''),repeat=ref(''),confirmName=ref('')
const verbs:Record<string,string>={role:'变更角色',reset:'重置密码',delete:'删除',active:'变更状态'}
const invalid=computed(()=>verb.value==='reset'?(pw.value.trim().length<10||pw.value!==repeat.value):verb.value==='delete'?confirmName.value!==target.value.username:verb.value==='role'&&next.value===target.value.role)
let seq=0
async function load(to=1){
 const n=++seq;loading.value=true;error.value=''
 const params=new URLSearchParams({page:String(to),role:role.value,state:state.value,q:q.value,org:String(org.value||0)})
 try{
  if(demo && samples){
   roles.value=samples.roles;all.value=samples.all_perms
   users.value=samples.roles.map((r,i)=>({id:91+i,username:['系统管理员','值班运维','研发同事','审计观察员'][i],role:r.role,email:r.role+'@example.invalid',is_active:i!==3,email_verified:true,source:'local',org_id:1,last_login_at:null}))
     .filter(u=>(!role.value||role.value===u.role)&&(!q.value||(u.username+' '+u.email).includes(q.value.trim()))&&(!state.value||state.value==='never'||(state.value==='enabled'&&u.is_active)||(state.value==='disabled'&&!u.is_active)))
   total.value=users.value.length;num.value=1
   return
  }
  const [result,acl]=await Promise.all([api.get('/api/users?'+params),api.get('/api/users/roles')])
  if(n!==seq)return
  users.value=result.items;total.value=result.total;num.value=result.page;roles.value=acl.roles;all.value=acl.all_perms
 }catch(e:any){if(n===seq){users.value=[];total.value=0;error.value=e.message||'数据读取失败'}}
 finally{if(n===seq)loading.value=false}
}
function close(){
 if(busy.value)return
 target.value=null;showCreate.value=false;reveal.value=false
 createdPw.value=pw.value=repeat.value=confirmName.value=problem.value=form.value.password=''
}
function plan(u:any,what:string){notice.value="";close();target.value=u;verb.value=what;next.value=u.role}
function openCreate(){if(demo)return;close();form.value={username:'',email:'',password:'',role:'viewer',send_verify:true};showCreate.value=true}
async function doCreate(){if(demo)return;
 if(busy.value)return
 busy.value=true;problem.value=''
 try{
  const r=await api.post('/api/users',form.value)
  if(!showCreate.value)return
  form.value.password='';createdPw.value=r.initial_password||'manual'
  emailNote.value=form.value.send_verify?(r.verify_emailed?'验证邮件已发送':'验证邮件未发出，请核对邮箱配置'):'未发送验证邮件'
  await load()
 }catch(e:any){problem.value=e.message||'创建失败'}
 finally{busy.value=false}
}
async function commit(){if(demo)return;
 if(invalid.value||busy.value)return
 const u=target.value,url='/api/users/'+u.id,expected=u.version
 busy.value=true;problem.value=''
 try{
  if(verb.value==='reset')await api.post(url+'/reset-password',{expected,new_password:pw.value})
  else if(verb.value==='delete')await api.del(url+'?expected='+encodeURIComponent(expected))
  else await api.put(url,verb.value==='role'?{expected,role:next.value}:{expected,is_active:!u.is_active})
  notice.value=u.username+" · "+verbs[verb.value]+"已完成";busy.value=false;close();await load(num.value)
 }catch(e:any){problem.value=e.message||'变更失败';await load(num.value)}
 finally{busy.value=false}
}
function trace(u:any){
 sessionStorage.setItem('account-audit',String(u.id))
 window.dispatchEvent(new CustomEvent('aibotops-nav',{detail:'audit'}))
}
onActivated(()=>{window.addEventListener('aibotops-users-tab',onUsersTab);load(num.value)})
onDeactivated(()=>{window.removeEventListener('aibotops-users-tab',onUsersTab);seq++;showCreate.value=false;pw.value=repeat.value=form.value.password=createdPw.value="";close()})
</script>

<style scoped>
.top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; }
.acts { display: flex; gap: 10px; }
.search { width: 220px; }
.role-card { display: flex; gap: 10px; padding: 12px 16px; margin-bottom: 12px; flex-wrap: wrap; }
.role-chip { font-size: 12.5px; padding: 4px 12px; border-radius: 8px; border: 1px solid var(--border); cursor: default; }
.role-chip em { font-style: normal; font-size: 10.5px; margin-left: 4px; }
.rc-admin { color: var(--red); border-color: rgba(248,113,113,.4); }
.rc-operator { color: var(--neon); border-color: rgba(36,91,205,.4); }
.rc-dev { color: var(--purple); border-color: rgba(83,101,181,.4); }
.rc-viewer { color: var(--text-dim); }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th { text-align: left; color: var(--text-dim); font-weight: 500; padding: 8px; border-bottom: 1px solid var(--border); font-size: 11.5px; }
td { padding: 8px; border-bottom: 1px solid var(--bg-soft); }
tr.inactive td { opacity: .5; }
.small { font-size: 11.5px; }
.role-sel { padding: 3px 8px; font-size: 12px; }
.tag { font-size: 10px; padding: 1px 7px; border-radius: 4px; margin-left: 6px; }
.tag.green { background: rgba(19,157,109,.15); color: var(--green); }
.tag.red { background: rgba(248,113,113,.15); color: var(--red); }
.tag.cyan { background: rgba(36,91,205,.15); color: var(--neon); }
.mini { padding: 3px 9px; font-size: 11.5px; margin-right: 4px; }
.mini.danger { color: var(--red); }
.empty { text-align: center; padding: 26px; }
.pager { padding: 10px 4px 2px; }
.mask { position: fixed; inset: 0; background: rgba(5,8,15,.7); display: flex; align-items: center; justify-content: center; z-index: 50; }
.dlg { background: var(--panel); border: 1px solid var(--control); border-radius: 12px; padding: 22px; width: 460px; max-width: 92vw; }
.dlg h3 { margin-bottom: 14px; font-size: 15px; }
.dlg label { display: flex; flex-direction: column; gap: 5px; font-size: 12.5px; color: var(--text-dim); margin-bottom: 11px; }
.dlg label.chk { flex-direction: row; align-items: center; gap: 7px; }
.dlg input, .dlg select { background: var(--panel); border: 1px solid var(--control); color: var(--text); border-radius: 6px; padding: 7px 10px; font-size: 13px; }
.dlg-act { display: flex; justify-content: flex-end; gap: 8px; margin-top: 12px; }
.btn { background: var(--bg-soft); border: 1px solid var(--control); color: var(--text); padding: 6px 14px; border-radius: 7px; cursor: pointer; font-size: 13px; }
.btn.primary { background: linear-gradient(135deg, #2563eb, #1d4ed8); border-color: #3b82f6; }
.btn:disabled { opacity: .45; cursor: not-allowed; }
.created-pw { font-size: 12.5px; color: var(--green); background: rgba(19,157,109,.08); padding: 8px 12px; border-radius: 8px; margin-top: 6px; }
.created-pw code { color: var(--yellow); user-select: all; }

.cards{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin-bottom:14px}
.cards button{text-align:left;padding:14px;background:var(--panel);border-radius:10px;border:1px solid var(--border)}
.cards button.selected{border-color:var(--neon);background:var(--neon-dim)}
.cards b{display:block;margin-bottom:5px;font-size:15px}
.top,.filters,.actions,.acts,.pager{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.filters,.pager,.dlg p,.only{margin:12px 0}
.pager,.actions{justify-content:flex-end}
.filters input,.filters select,.matrix select{padding:7px;border-radius:6px;border:1px solid var(--control);color:var(--text);background:var(--panel);max-width:100%}
.people article{padding:15px 0;border-bottom:1px solid var(--border);display:grid;align-items:center;gap:10px;grid-template-columns:1.2fr .8fr 1fr minmax(230px,1.6fr);font-size:13px}
.people article p{margin-top:5px;font-size:12px}
.people article>div,.dlg{overflow-wrap:anywhere;min-width:0}
.grant{color:var(--green)}.error,.danger{color:var(--red)}
.btn.primary{color:#fff}.dlg{max-height:90vh;overflow:auto}.dlg p,.only,.pager,.dim{font-size:13px;line-height:1.6}
.only{display:block}.matrix th:not(:first-child),.matrix td:not(:first-child){text-align:center}
@media(max-width:900px){.cards,.people article{grid-template-columns:repeat(2,minmax(0,1fr))}.people article>div:first-child,.actions{grid-column:1/-1}.actions{justify-content:flex-start}.matrix td,.matrix th{padding:8px 2px;font-size:11px}.filters input{max-width:100%}.card{padding:10px}}

p.grant{font-size:13px;margin:10px 0}
</style>
