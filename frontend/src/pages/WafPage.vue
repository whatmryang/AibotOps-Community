<template>
  <div class="page">
    <div class="ws-head">
      <div class="ws-title">
        <h2>WAF 防火墙</h2>
        <span class="ws-pill" v-if="platform" :class="stats.heartbeat?.known ? (stats.heartbeat.online===stats.heartbeat.known ? 'ok' : 'err') : ''">
          <template v-if="stats.heartbeat?.known">网关 {{ stats.heartbeat.online }}/{{ stats.heartbeat.known }} 在线</template>
          <template v-else>网关暂无节点数据</template>
        </span>
      </div>
      <div class="ws-acts">
        <button class="btn primary" @click="showSite = true" v-if="isAdmin">＋接入站点</button>
      </div>
    </div>

    <p role="alert" class="err7" v-if="pageErr">{{ pageErr }} <button class="btn" @click="loadAll">刷新</button></p>
    <div class="ws-tabs" role="tablist" aria-label="WAF 模块">
      <button type="button" role="tab" v-for="t in primaryTabs" :aria-selected="activeGroup===t.key" :key="t.key" :class="{ on: activeGroup === t.key }" @click="switchGroup(t.key)">
        {{ t.label }}
        <span v-if="t.cnt !== undefined" class="ws-cnt">{{ t.cnt }}</span>
      </button>
    </div>

    <div v-if="activeGroup === 'rules_group'" class="ws-seg" role="group" aria-label="防护规则类型">
      <button type="button" v-for="s in ruleSegs" :key="s.key" :aria-pressed="tab === s.key" :class="{ on: tab === s.key }" @click="switchTab(s.key)">
        {{ s.label }}<span class="ws-cnt">{{ s.cnt }}</span>
      </button>
    </div>
    <div v-if="activeGroup === 'access_group'" class="ws-seg" role="group" aria-label="访问与限流策略">
      <button type="button" v-for="s in accessSegs" :key="s.key" :aria-pressed="tab === s.key" :class="{ on: tab === s.key }" @click="switchTab(s.key)">
        {{ s.label }}<span v-if="s.cnt !== undefined" class="ws-cnt">{{ s.cnt }}</span>
      </button>
    </div>

    <!-- ============ 概览 ============ -->
    <template v-if="tab === 'overview'">
      <div class="stat-row">
        <div class="stat-card">
          <div class="s-num">{{ stats.total_24h ?? '—' }}</div>
          <div class="s-lab dim">24h 攻击事件</div>
        </div>
        <div class="stat-card">
          <div class="s-num blk">{{ stats.blocked_24h ?? '—' }}</div>
          <div class="s-lab dim">已拦截</div>
        </div>
        <div class="stat-card wide">
          <div class="s-lab dim">TOP 攻击源（24h）</div>
          <div class="top-list">
            <span v-for="t in (stats.top_ips || []).slice(0, 5)" :key="t.ip" class="top-item">
              {{ t.ip }} <b>×{{ t.count }}</b>
              <a class="lnk" @click="filterIp(t.ip)">查事件</a>
            </span>
            <span v-if="!(stats.top_ips || []).length" class="dim">暂无攻击</span>
          </div>
        </div>
        <div class="stat-card wide">
          <div class="s-lab dim">TOP 命中规则（24h）</div>
          <div class="top-list">
            <span v-for="t in (stats.top_rules || []).slice(0, 5)" :key="t.rule" class="top-item">
              {{ t.rule }} <b>×{{ t.count }}</b>
            </span>
            <span v-if="!(stats.top_rules || []).length" class="dim">暂无命中</span>
          </div>
        </div>
      </div>

      <!-- 防护站点 -->
      <h3 class="sec">防护站点
        <span class="dim cnt">域名解析到网关 8100，按 Host 匹配站点后检测 + 回源</span>
      </h3>
      <div class="scroll7"><table class="tbl">
        <thead><tr><th>域名</th><th>回源</th><th>模式</th><th>CC限流</th><th>DDoS 防护</th><th>事件</th><th>状态</th><th></th></tr></thead>
        <tbody>
          <tr v-for="s in sites" :key="s.id">
            <td class="mono">{{ s.domain }}</td>
            <td class="mono dim">{{ s.upstream }}</td>
            <td>
              <span class="mode" :class="s.mode">{{ modeName(s.mode) }}</span>
              <select v-if="isAdmin" class="mini-sel" :value="s.mode" @change="setMode(s, ($event.target as HTMLSelectElement).value)">
                <option value="off">关闭</option><option value="monitor">观察</option><option value="block">拦截</option>
              </select>
            </td>
            <td class="dim">{{ s.cc_enabled ? `${s.cc_limit} 次/分` : '关' }}</td>
            <td class="dim">{{ s.ddos_enabled ? `${s.ddos_rps} 次/秒` : '关' }}</td>
            <td>{{ s.events_24h }}</td>
            <td><span :class="s.enabled ? 'ok' : 'dim'">{{ s.enabled ? '启用' : '停用' }}</span></td>
            <td><a v-if="isAdmin" class="lnk danger" @click="delSite(s)">删除</a></td>
          </tr>
          <tr v-if="!sites.length"><td colspan="8" class="dim empty">暂无站点，点右上「＋接入站点」</td></tr>
        </tbody>
      </table></div>
    </template>

    <!-- ============ CC / DDOS 防护设置（按站点） ============ -->
    <template v-if="tab === 'cc' || tab === 'ddos'">
      <div class="cat-desc">
        <template v-if="tab === 'cc'">
          <b>CC 防护</b>：限制单 IP <b>每分钟</b>请求次数（针对慢速持续攻击）。超限后该 IP 被封禁，期间所有请求直接返回 429。
        </template>
        <template v-else>
          <b>DDOS 防护（L7 应用层洪水）</b>：限制单 IP <b>每秒</b>请求数（针对瞬时突刺洪水），触发立即封禁。<br />
          注：L3/L4 流量型 DDOS 需在云厂商 / 上游防火墙清洗，WAF 数据面只负责应用层。
        </template>
      </div>
      <div class="scroll7"><table class="tbl">
        <thead><tr><th>站点</th><th>启用</th>
          <th>{{ tab === 'cc' ? '频率上限（次/分钟）' : '频率上限（次/秒）' }}</th>
          <th>封禁时长（秒）</th></tr></thead>
        <tbody>
          <tr v-for="s in sites" :key="s.id">
            <td class="mono">{{ s.domain }}</td>
            <template v-if="tab === 'cc'">
              <td><input type="checkbox" :checked="s.cc_enabled" @change="saveRate(s, 'cc_enabled', ($event.target as HTMLInputElement).checked)" :disabled="!isAdmin" /></td>
              <td><input type="number" class="rate-inp" :value="s.cc_limit" @change="saveRate(s, 'cc_limit', +($event.target as HTMLInputElement).value)" :disabled="!isAdmin" /></td>
              <td><input type="number" class="rate-inp" :value="s.cc_ban_seconds" @change="saveRate(s, 'cc_ban_seconds', +($event.target as HTMLInputElement).value)" :disabled="!isAdmin" /></td>
            </template>
            <template v-else>
              <td><input type="checkbox" :checked="s.ddos_enabled" @change="saveRate(s, 'ddos_enabled', ($event.target as HTMLInputElement).checked)" :disabled="!isAdmin" /></td>
              <td><input type="number" class="rate-inp" :value="s.ddos_rps" @change="saveRate(s, 'ddos_rps', +($event.target as HTMLInputElement).value)" :disabled="!isAdmin" /></td>
              <td><input type="number" class="rate-inp" :value="s.ddos_ban_seconds" @change="saveRate(s, 'ddos_ban_seconds', +($event.target as HTMLInputElement).value)" :disabled="!isAdmin" /></td>
            </template>
          </tr>
          <tr v-if="!sites.length"><td colspan="4" class="dim empty">暂无站点，先在「概览与站点」接入</td></tr>
        </tbody>
      </table></div>
      <h3 class="sec">{{ tab === 'cc' ? 'CC' : 'DDOS' }} 封禁事件（最近）</h3>
      <div class="scroll7"><table class="tbl ev">
        <thead><tr><th>时间</th><th>攻击源</th><th>请求</th><th>触发规则</th></tr></thead>
        <tbody>
          <tr v-for="e in rateEvents" :key="e.id">
            <td class="dim nowrap">{{ eventTime(e.ts) }}</td>
            <td class="mono">{{ e.client_ip }}</td>
            <td class="mono uri">{{ e.method }} {{ e.uri }}</td>
            <td><span class="act cc_banned">{{ e.rule_name }}</span></td>
          </tr>
          <tr v-if="!rateEvents.length"><td colspan="4" class="dim empty">暂无封禁事件</td></tr>
        </tbody>
      </table></div>
    </template>

    <!-- ============ 规则分类页（基础/高级/黑名单/白名单） ============ -->
    <template v-if="ruleTab">
      <div class="cat-desc">
        <template v-if="ruleTab === 'basic'"><b>基础规则</b>：高置信度核心攻击特征（SQL注入 / XSS / 命令注入 / 路径遍历），误报少，建议常开。</template>
        <template v-else-if="ruleTab === 'advanced'"><b>高级规则</b>：启发式特征（扫描器UA / 探测路径 / 编码绕过 / 反序列化 / SSRF / Log4j / SSTI）。评分制：单请求累计危险分 ≥10 拦截，可能有误报，按需启停。</template>
        <template v-else-if="ruleTab === 'ip_black'"><b>IP 黑名单</b>：命中直接拦截（403）。支持 单IP / CIDR 网段，可加端口限定——如 <code>1.2.3.4:443</code> 仅拦该 IP 走 HTTPS 端口的请求，<code>10.0.0.0/8:80</code> 仅拦该网段的 80 端口请求；不带端口则任意端口生效。</template>
        <template v-else><b>IP 白名单</b>：命中直接放行，跳过全部检测（用于监控拨测、办公网出口、误封快速解封）。同样支持 单IP / CIDR / 端口限定（如 <code>1.2.3.4:80</code>）。</template>
      </div>
      <div class="sec">
        <button v-if="isAdmin" class="btn sm" @click="openRuleModal(ruleTab)">＋ 添加{{ tabLabel(ruleTab) }}</button>
        <button v-if="platform && (ruleTab === 'basic' || ruleTab === 'advanced')" class="btn sm" @click="initBuiltin">⇅ 同步内置规则</button>
        <span class="dim cnt">共 {{ rules.length }} 条 · 启用 {{ rules.filter((r: any) => r.enabled).length }}</span>
      </div>
      <div class="scroll7"><table class="tbl">
        <thead><tr>
          <th>名称</th>
          <th>{{ (ruleTab === 'ip_black' || ruleTab === 'ip_white') ? 'IP / 网段[:端口]' : '匹配内容' }}</th>
          <th>危险分</th><th>来源</th><th>状态</th><th></th>
        </tr></thead>
        <tbody>
          <tr v-for="r in rules" :key="r.id" :class="{ off: !r.enabled, pending: r.created_by === 'ai' && !r.enabled }">
            <td><div class="dim">{{ scopeName(r.site_id) }}</div>{{ r.name }} <span v-if="r.created_by === 'ai' && !r.enabled" class="ai-tag" title="AI 创建，待人工审核">AI待审</span></td>
            <td class="mono pat" :title="r.pattern">{{ r.pattern }}</td>
            <td>{{ r.score }}</td>
            <td class="dim">{{ r.builtin ? '内置' : (r.created_by === 'ai' ? 'AI' : '自定义') }}</td>
            <td><span :class="r.enabled ? 'ok' : 'dim'">{{ r.enabled ? '启用' : '停用' }}</span></td>
            <td class="acts">
              <a class="lnk" @click="toggleRule(r)" v-if="isAdmin && (platform||r.site_id)">{{ r.enabled ? '停用' : '启用' }}</a>
              <a class="lnk danger" @click="delRule(r)" v-if="isAdmin && (platform||r.site_id) && !r.builtin">删除</a>
            </td>
          </tr>
          <tr v-if="!rules.length"><td colspan="6" class="dim empty">
            {{ (ruleTab === 'ip_black' || ruleTab === 'ip_white') ? '暂无名单，点上方按钮添加' : '暂无规则，可点「同步内置规则」' }}
          </td></tr>
        </tbody>
      </table></div>
    </template>

    <!-- ============ 攻击事件 ============ -->
    <template v-if="tab === 'events'">
      <form class="sec feed7" @submit.prevent="loadEvents()">
        <select class="mini-sel" v-model="site" @change="loadEvents()"><option value="">全部站点</option><option v-for="x in sites" :key="x.id" :value="String(x.id)">{{ x.domain }}</option></select>
        <select class="mini-sel" v-model="hours" @change="loadEvents()"><option value="">全部时间</option><option value="24">近 24 小时</option><option value="168">近 7 天</option></select>
        <input class="mini-sel" v-model.trim="ipDraft" maxlength="64" placeholder="精确来源 IP"/>
        <input class="mini-sel" v-model.trim="ruleDraft" maxlength="128" placeholder="规则名称"/>
        <button class="btn primary" type="submit">查询</button>
        <button class="btn" type="button" @click="filterIp('')">重置</button>
      </form>
      <p v-if="feedErr" class="err7" role="alert">{{ feedErr }}</p>
      <h3 class="sec">攻击事件
        <span class="dim cnt">{{ feedBusy?'加载中':feedErr?'查询失败':'共 '+total+' 条' }}</span>
        <button class="btn sm" :disabled="pageNo<=1||feedBusy" @click="loadEvents(pageNo-1,true)">上一页</button>
        <span>第 {{ pageNo }} 页</span>
        <button class="btn sm" :disabled="pageNo*30>=total||feedBusy||!!feedErr" @click="loadEvents(pageNo+1,true)">下一页</button>
        <select v-model="evCat" class="mini-sel" @change="loadEvents()">
          <option value="">全部分类</option>
          <option value="basic">基础规则</option><option value="advanced">高级规则</option>
          <option value="ip_black">IP 黑名单</option><option value="cc">CC 防护</option><option value="ddos">DDoS 防护</option>
        </select>
        <select v-model="evAction" class="mini-sel" @change="loadEvents()">
          <option value="">全部动作</option><option value="blocked">已拦截</option>
          <option value="logged">仅记录</option><option value="cc_banned">限流封禁</option>
        </select>
      </h3>
      <div class="scroll7"><table class="tbl ev">
        <thead><tr><th>时间</th><th>攻击源</th><th>请求</th><th>分类</th><th>命中规则</th><th>匹配内容</th><th>分数</th><th>动作</th></tr></thead>
        <tbody>
          <tr v-for="e in events" :key="e.id">
            <td class="dim nowrap">{{ eventTime(e.ts) }}</td>
            <td class="mono"><div class="dim">{{ scopeName(e.site_id) }}</div>{{ e.client_ip }}</td>
            <td class="mono uri" :title="e.uri + (e.ua ? '\nUA: ' + e.ua : '')">{{ e.method }} {{ e.uri }}</td>
            <td><span class="cat-tag" :class="e.rule_category || 'advanced'">{{ catName(e.rule_category || e.rule_type) }}</span></td>
            <td>{{ e.rule_name }}</td>
            <td class="mono matched" :title="e.matched">{{ e.matched }}</td>
            <td>{{ e.score }}</td>
            <td><span class="act" :class="e.action">{{ actName(e.action) }}</span></td>
          </tr>
          <tr v-if="!events.length&&!feedErr&&!feedBusy"><td colspan="8" class="dim empty">暂无攻击事件</td></tr>
        </tbody>
      </table></div>
    </template>

    <!-- ============ OpenResty 数据面部署 ============ -->
    <template v-if="tab === 'dataplane'">
      <div class="cat-desc">
        <b>OpenResty 数据面</b>：把 WAF 部署为独立反向代理，真正接管站点流量（生产推荐，性能远高于内置 ASGI 网关）。
        数据面无状态：每 10 秒从本控制面拉取站点+规则快照，命中事件每 5 秒批量回传（下方"攻击事件"可见）。
        控制面不可达时按最后快照继续防护，不会拖死业务。
      </div>
      <h3 class="sec">部署步骤
        <span class="dim cnt">三步接入，支持多节点横向扩展</span>
      </h3>
      <div class="dp-steps">
        <div class="dp-step"><b>1. 下载部署包</b>
          <p class="dim">包含 nginx.conf + Lua 引擎 + Docker 一键编排，Token 已注入（含密钥，勿传公开仓库）</p>
          <button class="btn primary" v-if="isAdmin" @click="downloadBundle">下载部署包 (.tar.gz)</button>
        </div>
        <div class="dp-step"><b>2. 目标机启动</b>
          <p class="dim mono dp-cmd">tar xzf aibotops_waf_dataplane_*.tar.gz<br/>cd aibotops-waf-dataplane && docker compose up -d --build<br/>curl http://127.0.0.1:8180/waf_health</p>
        </div>
        <div class="dp-step"><b>3. 接入站点流量</b>
          <p class="dim">在「概览与站点」添加站点（domain=客户端访问域名，upstream=业务真实地址），把 DNS/LB 指向数据面 IP:8180。建议先 monitor 观察再切 block</p>
        </div>
      </div>
      <h3 class="sec">数据面节点
        <span class="dim cnt">60 秒内有心跳视为在线 · 下发规则 {{ dpInfo.enabled_rules ?? '-' }} 条 / 站点 {{ dpInfo.enabled_sites ?? '-' }} 个</span>
        <button class="btn mini-btn" v-if="isAdmin" @click="rotateToken">轮换 Token</button>
      </h3>
      <div class="scroll7"><table class="tbl">
        <thead><tr><th>节点</th><th>来源IP</th><th>最后心跳</th><th>状态</th></tr></thead>
        <tbody>
          <tr v-for="n in dpInfo.nodes" :key="n.node">
            <td class="mono">{{ n.node }}</td>
            <td class="mono dim">{{ n.ip }}</td>
            <td class="dim">{{ n.last_seen }}</td>
            <td><span :class="n.online ? 'ok' : 'dim'">{{ n.online ? '● 在线' : '○ 离线' }}</span></td>
          </tr>
          <tr v-if="!(dpInfo.nodes || []).length"><td colspan="4" class="dim empty">尚无数据面节点接入（部署后自动出现）</td></tr>
        </tbody>
      </table></div>
      <div class="dim small" style="margin-top:8px">当前 Token（脱敏）：<span class="mono">{{ dpInfo.token || '…' }}</span>（数据面用此 Token 拉配置/回传事件，泄露时点轮换后需更新各节点 compose 环境变量并重启）</div>
    </template>

    <!-- 站点弹窗 -->
    <div class="mask" v-if="showSite" @click.self="showSite = false">
      <div class="dlg">
        <h3>接入站点</h3>
        <label>域名（匹配请求 Host 头）<input v-model="siteForm.domain" placeholder="www.example.com" /></label>
        <label>回源地址<input v-model="siteForm.upstream" placeholder="http://127.0.0.1:5000" /></label>
        <label>防护模式
          <select v-model="siteForm.mode">
            <option value="monitor">观察（只记录不拦截，上线初期建议）</option>
            <option value="block">拦截（命中高危规则返回403）</option>
            <option value="off">关闭</option>
          </select>
        </label>
        <div class="rate-block">
          <label class="row2"><span>CC限流 <input type="checkbox" v-model="siteForm.cc_enabled" /></span>
            <span>每分钟 <input type="number" v-model.number="siteForm.cc_limit" class="num" /> 次</span>
            <span>封 <input type="number" v-model.number="siteForm.cc_ban_seconds" class="num" /> 秒</span></label>
          <label class="row2"><span>DDoS 防护 <input type="checkbox" v-model="siteForm.ddos_enabled" /></span>
            <span>每秒 <input type="number" v-model.number="siteForm.ddos_rps" class="num" /> 次</span>
            <span>封 <input type="number" v-model.number="siteForm.ddos_ban_seconds" class="num" /> 秒</span></label>
        </div>
        <div class="dlg-act">
          <button class="btn" @click="showSite = false">取消</button>
          <button class="btn primary" @click="saveSite">保存</button>
        </div>
      </div>
    </div>

    <!-- 规则弹窗（按当前分类预置规则类型） -->
    <div class="mask" v-if="showRule" @click.self="showRule = false">
      <div class="dlg">
        <h3>添加{{ tabLabel(ruleTab) }}</h3>
        <label>生效范围<select v-model="ruleSite"><option :value="null" disabled>请选择站点</option><option v-for="x in sites" :key="x.id" :value="x.id">{{ x.domain }}</option><option v-if="platform" :value="0">全局 · 全部站点</option></select></label>
        <template v-if="ruleTab === 'ip_black' || ruleTab === 'ip_white'">
          <label>名称<input v-model="ruleForm.name" :placeholder="ruleTab === 'ip_black' ? '如：封禁扫描器网段' : '如：办公网出口'" /></label>
          <label>IP / 网段（可选端口限定）
            <input v-model="ruleForm.pattern" class="mono" placeholder="1.2.3.4 / 10.0.0.0/8 / 1.2.3.4:443" />
            <em class="dim">带端口 = 仅该端口的请求生效；不带 = 任意端口</em></label>
        </template>
        <template v-else>
          <label>名称<input v-model="ruleForm.name" placeholder="如：拦截恶意Payload" /></label>
          <label>匹配内容（正则）<input v-model="ruleForm.pattern" class="mono" placeholder="正则表达式" /></label>
          <label>检测位置
            <select v-model="ruleForm.target">
              <option value="auto">自动（URI+参数+UA+Body）</option>
              <option value="uri">仅URI</option><option value="args">仅查询参数</option>
              <option value="body">仅请求体</option><option value="headers">仅请求头</option>
              <option value="ua">仅UA</option>
            </select>
          </label>
          <label class="row2">
            <span>危险分（单请求累计≥10拦截）<input type="number" v-model.number="ruleForm.score" class="num" /></span>
          </label>
        </template>
        <div class="dlg-act">
          <button class="btn" @click="showRule = false">取消</button>
          <button class="btn primary" @click="saveRule">保存并启用</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { featEnabled } from '../features' 
import { ref, computed } from 'vue'
import { usePagePolling } from '../usePagePolling'
import { api, API_BASE } from '../api'
import { auth,isPlatformAdmin } from '../auth'

const isAdmin = computed(() => auth.user?.is_admin)
const sites = ref<any[]>([])
const rules = ref<any[]>([])
const events = ref<any[]>([])
const rateEvents = ref<any[]>([])
const stats = ref<any>({})
const cntOf = ref<any>({})
const tab = ref('overview')
const evAction = ref('')
const evCat = ref('')
const showSite = ref(false)
const showRule = ref(false)
const platform=computed(()=>isPlatformAdmin())
const pageErr=ref(''),feedErr=ref(''),ruleSite=ref<number|null>(null)
const feedBusy=ref(false),pageNo=ref(1),total=ref(0),anchor=ref(0)
const ipDraft=ref(''),ruleDraft=ref(''),site=ref(''),hours=ref('')
const scopeName=(id:number)=>id?(sites.value.find((x:any)=>x.id===id)?.domain||'站点 #'+id):'全局'
let requestSeq=0,feedQuery=''
function filterIp(ip:string){
  ipDraft.value=ip;ruleDraft.value=evCat.value=evAction.value=hours.value=site.value=''
  tab.value='events';loadEvents()
}

const siteForm = ref({ domain: '', upstream: '', mode: 'monitor', cc_enabled: true, cc_limit: 120,
  cc_ban_seconds: 600, ddos_enabled: true, ddos_rps: 15, ddos_ban_seconds: 300 })
const ruleForm = ref<any>({ name: '', rule_type: 'regex', pattern: '', target: 'auto', score: 10, category: 'advanced' })



const RULE_TABS = ['basic', 'advanced', 'ip_black', 'ip_white']
const ruleTab = computed(() => RULE_TABS.includes(tab.value) ? tab.value : '')
const ruleSegs = computed(() => [
  { key: 'basic', label: '基础规则', cnt: cntOf.value.basic ?? 0 },
  { key: 'advanced', label: '高级规则', cnt: cntOf.value.advanced ?? 0 },
])
const accessSegs = computed(() => [
  { key: 'ip_black', label: 'IP 黑名单', cnt: cntOf.value.ip_black ?? 0 },
  { key: 'ip_white', label: 'IP 白名单', cnt: cntOf.value.ip_white ?? 0 },
  { key: 'cc', label: 'CC 频率限制' },
  { key: 'ddos', label: 'DDoS 洪水防护' },
])
const primaryTabs = computed(() => [
  { key: 'overview', label: '站点与概览' },
  { key: 'events', label: '攻击事件' },
  { key: 'rules_group', label: '防护规则', cnt: (cntOf.value.basic ?? 0) + (cntOf.value.advanced ?? 0) },
  { key: 'access_group', label: '访问与限流', cnt: (cntOf.value.ip_black ?? 0) + (cntOf.value.ip_white ?? 0) },
  { key: 'dataplane', label: '网关数据面' },
].filter(t => platform.value || t.key !== 'dataplane') as any[])
const activeGroup = computed(() => {
  if (tab.value === 'basic' || tab.value === 'advanced') return 'rules_group'
  if (['ip_black', 'ip_white', 'cc', 'ddos'].includes(tab.value)) return 'access_group'
  return tab.value
})
function switchGroup(group: string) {
  if (group === 'rules_group') {
    if (tab.value !== 'basic' && tab.value !== 'advanced') switchTab('basic')
  } else if (group === 'access_group') {
    if (!['ip_black', 'ip_white', 'cc', 'ddos'].includes(tab.value)) switchTab('ip_black')
  } else {
    switchTab(group)
  }
}

const modeName = (m: string) => (({ off: '关闭', monitor: '观察', block: '拦截' }) as any)[m] || m
const eventTime=(s:string)=>s?new Date(/Z$|[+-]\d\d:\d\d$/.test(s)?s:s+'Z').toLocaleString('zh-CN',{hour12:false,month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit'}):'—'
const actName = (a: string) => (({ block:'已拦截',log:'仅记录',blocked: '已拦截', logged: '仅记录', cc_banned: '限流封禁' }) as any)[a] || a
const catName = (c: string) => (({ basic: '基础', advanced: '高级', ip_black: '黑名单', ip_white: '白名单',
  cc: 'CC', ddos: 'DDOS', regex: '正则', ua_block: 'UA', ua: 'UA' }) as any)[c] || c
const tabLabel = (t: string) => (({ basic: '基础规则', advanced: '高级规则', ip_black: 'IP 黑名单', ip_white: 'IP 白名单' }) as any)[t] || '规则'

async function loadCounts(){
  const all:any[]=await api.get('/api/waf/rules')
  const counts:Record<string,number>={}
  for(const c of RULE_TABS)counts[c]=all.filter(r=>r.category===c).length
  cntOf.value=counts
  rules.value=all.filter(r=>r.category===ruleTab.value)
}

async function loadEvents(to=1,keep=false){
  const seq=++requestSeq
  if(!keep){
    const q=new URLSearchParams({category:evCat.value,action:evAction.value,client_ip:ipDraft.value,rule:ruleDraft.value,hours:hours.value||'0'})
    if(site.value)q.set('site_id',site.value)
    feedQuery=q.toString();anchor.value=0;events.value=[];total.value=0;pageNo.value=1
  }
  feedBusy.value=true;feedErr.value=''
  try{
    const r=await api.get('/api/waf/events?'+feedQuery+'&page='+to+'&limit=30&anchor='+(to>1?anchor.value:0))
    if(seq!==requestSeq)return
    pageNo.value=r.page;anchor.value=r.anchor;events.value=r.items;total.value=r.total
  }catch(e:any){if(seq===requestSeq){feedErr.value=e.message||'事件读取失败';events.value=[]}}
  finally{if(seq===requestSeq)feedBusy.value=false}
}

async function loadRateEvents(){
  const cat=tab.value
  const rows=await api.get('/api/waf/events?limit=100&action=cc_banned&category='+cat)
  if(tab.value===cat)rateEvents.value=rows
}

async function loadAll() {
  try {
    stats.value = await api.get('/api/waf/stats')
    sites.value = await api.get('/api/waf/sites')
    await loadCounts()
    pageErr.value=''
    if(tab.value==='events'&&!feedBusy.value)await loadEvents(pageNo.value,!!feedQuery)
    if (tab.value === 'cc' || tab.value === 'ddos') await loadRateEvents()
  } catch(e:any){ pageErr.value='数据刷新失败，部分内容可能过期。'+(e.message||'') }
}

function switchTab(k: string) { rules.value=[];rateEvents.value=[];tab.value = k; loadAll(); if (k === 'dataplane') loadDpInfo() }

// ---- OpenResty 数据面 ----
const dpInfo = ref<any>({ nodes: [] })
async function loadDpInfo() {
  if(!featEnabled("waf_dataplane"))return
  try { dpInfo.value = await api.get('/api/waf/dataplane/info') } catch { dpInfo.value = { nodes: [] } }
}
async function downloadBundle() {
  const tok = localStorage.getItem('aibotops_token')
  const r = await fetch(API_BASE + '/api/waf/dataplane/bundle', { headers: { Authorization: 'Bearer ' + tok } })
  if (!r.ok) { alert('下载失败 HTTP ' + r.status); return }
  const blob = await r.blob()
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = 'aibotops_waf_dataplane.tar.gz'
  a.click()
  URL.revokeObjectURL(a.href)
}
async function rotateToken() {
  if (!confirm('轮换后旧 Token 立即失效，所有已部署数据面节点需更新 docker-compose.yml 环境变量并重启。确认轮换？')) return
  try {
    const r = await api.post('/api/waf/dataplane/rotate-token')
    alert('新 Token：' + r.token + '\n请更新各数据面节点的 compose 环境变量 WAF_DP_TOKEN 后重启')
    loadDpInfo()
  } catch (e: any) { alert('轮换失败：' + (e.message || e)) }
}

async function initBuiltin() {
  const r = await api.post('/api/waf/rules/init-builtin')
  alert(`内置规则同步完成：新增 ${r.added}，更新 ${r.updated}，共 ${r.total} 条`)
  loadAll()
}

async function saveSite() {
  if (!siteForm.value.domain || !siteForm.value.upstream) return alert('域名和回源地址必填')
  try {
    await api.post('/api/waf/sites', siteForm.value)
    showSite.value = false
    siteForm.value = { domain: '', upstream: '', mode: 'monitor', cc_enabled: true, cc_limit: 120,
      cc_ban_seconds: 600, ddos_enabled: true, ddos_rps: 15, ddos_ban_seconds: 300 }
    loadAll()
  } catch (e: any) { alert(e.message || '保存失败') }
}

function _sitePayload(s: any, override: any = {}) {
  return { domain: s.domain, upstream: s.upstream, mode: s.mode,
    cc_enabled: s.cc_enabled, cc_limit: s.cc_limit, cc_ban_seconds: s.cc_ban_seconds,
    ddos_enabled: s.ddos_enabled, ddos_rps: s.ddos_rps, ddos_ban_seconds: s.ddos_ban_seconds,
    enabled: s.enabled, ...override }
}

async function saveRate(s: any, field: string, value: any) {
  try {
    await api.put(`/api/waf/sites/${s.id}`, _sitePayload(s, { [field]: value }))
    loadAll()
  } catch (e: any) { alert(e.message || '保存失败') }
}

async function setMode(s: any, mode: string) {
  await api.put(`/api/waf/sites/${s.id}`, _sitePayload(s, { mode }))
  loadAll()
}

async function delSite(s: any) {
  if (!confirm(`删除站点 ${s.domain}？`)) return
  await api.del(`/api/waf/sites/${s.id}`)
  loadAll()
}

function openRuleModal(cat: string) {
  ruleForm.value = (cat === 'ip_black' || cat === 'ip_white')
    ? { name: '', rule_type: cat, pattern: '', target: 'ip', score: 100, category: cat }
    : { name: '', rule_type: 'regex', pattern: '', target: 'auto', score: 10, category: cat }
  ruleSite.value=null;showRule.value = true
}

async function saveRule() {
  const f = ruleForm.value
  if (!f.name || !f.pattern) return alert('名称和匹配内容必填')
  try {
    if(ruleSite.value===null)return alert('请指定生效站点')
    if(!confirm('确认在「'+scopeName(ruleSite.value)+'」启用此规则？'))return
    await api.post('/api/waf/rules',{...f,enabled:true,severity:'high',site_id:ruleSite.value})
    showRule.value = false
    loadAll()
  } catch (e: any) { alert(e.message || '保存失败') }
}

async function toggleRule(r:any){
  if(!confirm('确认'+(r.enabled?'停用':'启用')+'「'+r.name+'」？范围：'+scopeName(r.site_id)))return
  try{await api.put('/api/waf/rules/'+r.id+'/toggle?expected='+r.enabled)}
  catch(e:any){alert(e.message||'更新失败')}
  await loadAll()
}
async function delRule(r: any) {
  if (!confirm(`删除「${scopeName(r.site_id)}」的规则 ${r.name}？`)) return
  await api.del(`/api/waf/rules/${r.id}`)
  loadAll()
}

usePagePolling(loadAll, 15000)

</script>

<style scoped>
.page-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px; }
.head-act { display: flex; gap: 8px; align-items: center; }
.gw-hint { font-size: 12px; }
.gw-hint .ok { color: var(--green); }
.gw-hint .err { color: var(--red); }
.waf-tabs { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 16px; }
.waf-tabs button { display: flex; align-items: center; gap: 6px; padding: 7px 14px; font-size: 13px;
  color: var(--text-dim); cursor: pointer; border-radius: 8px; border: 1px solid var(--border); background: var(--panel); user-select: none; }
.waf-tabs button:hover { border-color: var(--control); color: var(--text); }
.waf-tabs button.on { color: var(--neon); border-color: #2563eb; background: var(--panel); box-shadow:none; }
.waf-tabs .ti { font-size: 14px; }
.waf-tabs .cnt { font-style: normal; font-size: 11px; background: var(--bg-soft); border-radius: 8px; padding: 0 7px; color: var(--text-dim); }
.dp-steps { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; margin: 10px 0 18px; }
.dp-step { background: var(--panel); border: 1px solid var(--border); border-radius: 10px; padding: 14px; }
.dp-step b { font-size: 13px; color: var(--text); }
.dp-step p { font-size: 12px; margin: 8px 0 10px; line-height: 1.7; }
.dp-cmd { font-size: 11px; background: var(--bg); border-radius: 6px; padding: 8px; color: var(--green); line-height: 1.9; }
.cat-desc { font-size: 12.5px; line-height: 1.8; background: var(--panel); border: 1px solid var(--border); border-left: 3px solid #2563eb;
  border-radius: 8px; padding: 10px 14px; margin-bottom: 14px; color: var(--text-dim); }
.cat-desc code { background: var(--panel); padding: 1px 6px; border-radius: 4px; color: var(--neon); font-family: 'JetBrains Mono', monospace; }
.stat-row { display: grid; grid-template-columns: 120px 120px 1fr 1fr; gap: 12px; margin-bottom: 20px; }
.stat-card { background: var(--panel); border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; }
.s-num { font-size: 30px; font-weight: 700; color: var(--text); font-family: 'JetBrains Mono', monospace; }
.s-num.blk { color: var(--red); }
.s-lab { font-size: 12px; margin-top: 2px; }
.top-list { display: flex; flex-wrap: wrap; gap: 6px 14px; margin-top: 8px; font-size: 12px; }
.top-item { font-family: 'JetBrains Mono', monospace; color: var(--text-dim); }
.top-item b { color: var(--yellow); }
.ban { margin-left: 4px; color: var(--red); cursor: pointer; font-size: 11px; }
.ban:hover { text-decoration: underline; }
.sec { font-size: 14px; margin: 18px 0 8px; display: flex; align-items: center; gap: 10px; }
.cnt { font-weight: 400; font-size: 12px; }
.tbl { width: 100%; border-collapse: collapse; font-size: 12.5px; background: var(--panel); border-radius: 10px; overflow: hidden; }
.tbl th { text-align: left; padding: 8px 10px; color: var(--text-dim); font-weight: 500; background: var(--panel); border-bottom: 1px solid var(--border); }
.tbl td { padding: 7px 10px; border-bottom: 1px solid var(--bg-soft); vertical-align: top; }
.tbl tr.off td { opacity: 0.45; }
.tbl tr.pending td { background: rgba(251, 191, 36, 0.05); }
.mono { font-family: 'JetBrains Mono', monospace; }
.pat, .matched { max-width: 220px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.uri { max-width: 260px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.nowrap { white-space: nowrap; }
.empty { text-align: center; padding: 18px; }
.mode { padding: 1px 8px; border-radius: 4px; font-size: 11px; margin-right: 6px; }
.mode.block { background: rgba(248,113,113,.15); color: var(--red); }
.mode.monitor { background: rgba(251,191,36,.15); color: var(--yellow); }
.mode.off { background: var(--border); color: var(--text-dim); }
.cat-tag { font-size: 10.5px; padding: 1px 7px; border-radius: 4px; white-space: nowrap; }
.cat-tag.basic { background: rgba(19,157,109,.15); color: var(--green); }
.cat-tag.advanced { background: rgba(83,101,181,.15); color: var(--purple); }
.cat-tag.ip_black { background: rgba(248,113,113,.15); color: var(--red); }
.cat-tag.ip_white { background: rgba(96,165,250,.15); color: var(--neon); }
.cat-tag.cc { background: rgba(251,191,36,.15); color: var(--yellow); }
.cat-tag.ddos { background: rgba(251,146,60,.15); color: var(--yellow); }
.act.blocked, .act.cc_banned { color: var(--red); }
.act.logged { color: var(--yellow); }
.ai-tag { background: rgba(96,165,250,.18); color: var(--neon); font-size: 10px; padding: 1px 6px; border-radius: 4px; margin-left: 4px; }
.ok { color: var(--green); }
.rate-inp { width: 90px; background: var(--panel); border: 1px solid var(--control); color: var(--text); border-radius: 6px; padding: 4px 8px; font-size: 12px; }
.mini-sel { background: var(--panel); border: 1px solid var(--control); color: var(--text); border-radius: 5px; padding: 2px 6px; font-size: 11px; }
.lnk { color: var(--neon); cursor: pointer; margin-right: 8px; font-size: 12px; }
.lnk.danger { color: var(--red); }
.acts { white-space: nowrap; }
.btn.sm { padding: 3px 10px; font-size: 12px; }
.mask { position: fixed; inset: 0; background: rgba(5,8,15,.7); display: flex; align-items: center; justify-content: center; z-index: 50; }
.dlg { background: var(--panel); border: 1px solid var(--control); border-radius: 12px; padding: 22px; width: 480px; max-width: 92vw; }
.dlg h3 { margin-bottom: 14px; font-size: 15px; }
.dlg label { display: block; font-size: 12px; color: var(--text-dim); margin-bottom: 10px; }
.dlg input[type=text], .dlg input:not([type]), .dlg input[type=number], .dlg select {
  width: 100%; margin-top: 4px; background: var(--panel); border: 1px solid var(--control); color: var(--text);
  border-radius: 6px; padding: 7px 10px; font-size: 13px; box-sizing: border-box; }
.dlg .num { width: 70px; display: inline-block; margin: 0 4px; }
.dlg .row2 { display: flex; gap: 14px; align-items: center; }
.dlg .row2 span { white-space: nowrap; }
.dlg .row2 input[type=checkbox] { width: auto; margin-left: 4px; }
.dlg em { font-style: normal; font-size: 11px; display: block; margin-top: 4px; }
.rate-block { border-top: 1px dashed var(--border); padding-top: 10px; margin-top: 4px; }
.dlg-act { display: flex; justify-content: flex-end; gap: 8px; margin-top: 14px; }
.btn { background: var(--bg-soft); border: 1px solid var(--control); color: var(--text); padding: 6px 14px; border-radius: 7px; cursor: pointer; font-size: 13px; }
.btn.primary { background: linear-gradient(135deg, #2563eb, #1d4ed8); border-color: #3b82f6; }
.ev td { font-size: 12px; }

.scroll7{max-width:100%;overflow:auto}
.err7{color:var(--red);margin:10px 0}
.sec,.page-head,.head-act,.waf-tabs{flex-wrap:wrap;gap:8px}
.feed7{padding:12px;border-radius:10px;background:var(--panel);border:1px solid var(--border)}
.feed7 .mini-sel{max-width:100%;height:34px;border-radius:6px}
@media(max-width:900px){
.stat-row{grid-template-columns:repeat(2,minmax(0,1fr))}
.stat-card.wide{grid-column:1/-1}
.page,.stat-card,.head-act,.feed7 input,.dlg{min-width:0;max-width:100%;overflow-wrap:anywhere}
.feed7 input{width:100%}
.dlg{max-width:94vw}
}

.scroll7 .tbl{min-width:820px;overflow-wrap:normal;word-break:normal}
.scroll7 .tbl td.mono{white-space:nowrap;max-width:260px;text-overflow:ellipsis;overflow:hidden}
.scroll7 .tbl th{white-space:nowrap}
.top-item .lnk{margin-left:8px}
.dlg{max-height:90vh;overflow:auto}
.btn.primary{color:white}
@media(max-width:900px){.scroll7{border:1px solid var(--border);border-radius:10px}
.scroll7 .tbl.ev th,.scroll7 .tbl.ev td{padding:9px 7px}
.scroll7 .tbl.ev td:nth-child(2){min-width:120px}
.dlg .row2{flex-wrap:wrap}}

.waf-tabs button.on{background:var(--neon-dim);border-color:#bcd2fc;font-weight:600}
@media(max-width:680px){
 .page .waf-tabs{display:grid;grid-template-columns:repeat(3, minmax(0,1fr));gap:6px}
 .waf-tabs button{font-size:12px;justify-content:center;gap:3px;text-align:center;padding:8px 2px;min-height:38px}
 .waf-tabs .cnt{padding:0 3px}
}
</style>
