<template>
  <div class="page">
    <div class="ws-head">
      <div class="ws-title">
        <h2>安全中心</h2>
        <span v-if="coverage" class="ws-pill" :class="coverage.ready > 0 ? 'ok' : ''">{{ '自动封禁就绪 ' + coverage.ready + ' / ' + coverage.enabled + ' 台' }}</span>
      </div>
      <div class="ws-acts">
        <button @click="loadAll">刷新</button>
      </div>
    </div>

    <div class="ws-tabs" role="tablist" aria-label="安全中心视图">
      <button type="button" role="tab" :class="{ on: tab === 'events' }" :aria-selected="tab === 'events'" @click="tab = 'events'; err = ''">
        安全事件<span v-if="ov?.open" class="ws-cnt alert">{{ ov.open }}</span>
      </button>
      <button type="button" role="tab" :class="{ on: tab === 'stats' }" :aria-selected="tab === 'stats'" @click="tab = 'stats'; err = ''; loadStats()">防护大盘</button>
      <button type="button" role="tab" :class="{ on: tab === 'trace' }" :aria-selected="tab === 'trace'" @click="tab = 'trace'; err = ''">攻击溯源</button>
      <button type="button" role="tab" :class="{ on: tab === 'hosts' }" :aria-selected="tab === 'hosts'" @click="tab = 'hosts'; err = ''; loadHosts()">主机探针</button>
      <button type="button" role="tab" :class="{ on: tab === 'baselines' }" :aria-selected="tab === 'baselines'" @click="tab = 'baselines'; err = ''">系统基线</button>
      <button type="button" role="tab" :class="{ on: tab === 'ledger' }" :aria-selected="tab === 'ledger'" @click="tab = 'ledger'; loadLedger()">封禁台账</button>
    </div>

    <!-- 事件流 -->
    <div v-show="tab === 'events'">
      <div class="ws-strip" v-if="ov">
        <button type="button" :aria-pressed="fStatus==='open'&&!fLevel" @click="pickEvents('open')"><span>待处置</span><b>{{ ov.open }}</b></button>
        <button type="button" class="red" :aria-pressed="fStatus==='open'&&fLevel==='red'" @click="pickEvents('open','red')"><span>红色高危</span><b>{{ ov.red_open }}</b></button>
        <button type="button" :aria-pressed="fStatus==='claimed'" @click="pickEvents('claimed')"><span>已认领</span><b>{{ ov.claimed }}</b></button>
        <div class="green"><span>已办结/误报</span><b>{{ ov.handled }}</b></div>
        <div><span>探针启用</span><b>{{ ov.hosts_enabled }}</b></div>
        <div :class="{ red: ov.hosts_error }"><span>探针异常</span><b>{{ ov.hosts_error }}</b></div>
      </div>
      <details v-if="coverage" class="cov-note">
        <summary>自动封禁策略覆盖：未开启 {{ coverage.off }} · 规则关闭 {{ coverage.rule_off }} · 静默 {{ coverage.muted }} · 待确认 {{ coverage.stale }}<span v-if="coverage.last"> · 最近 {{ fmt(coverage.last.at) }}</span></summary>
        <p>按启用探针的 Linux / Windows 主机统计。仅符合 L6 或 H6 红色规则且未命中豁免条件的事件会触发自动处置，执行结果以封禁台账为准。</p>
      </details>
      <div class="card filters">
        <input class="search7" v-model.trim="draftSearch" maxlength="100" placeholder="主机、对象、规则或 #编号" @keyup.enter="applySearch" />
        <button class="mini" @click="applySearch">查询</button>
        <select v-model="evHours" @change="changeEventPage(0)"><option value="">全部时间</option><option value="24">近 24 小时</option><option value="168">近 7 天</option></select>
        <button v-if="activeSearch" class="mini" @click="draftSearch='';applySearch()">{{ activeSearch }} ×</button>
        <select v-model="fStatus" @change="changeEventPage(0)">
          <option value="">全部状态</option><option value="open">待处置</option>
          <option value="claimed">已认领</option><option value="handled">已办结</option><option value="fp">误报</option>
        </select>
        <select v-model="fLevel" @change="changeEventPage(0)">
          <option value="">全部级别</option><option value="red">红色</option><option value="yellow">黄色</option>
        </select>
        <select v-model="fRule" @change="changeEventPage(0)">
          <option value="">全部规则</option>
          <option v-for="(label, k) in ruleLabels" :key="k" :value="k">{{ k }} {{ label }}</option>
        </select>
        <span v-if="!evLoading && !evError" class="dim small">共 {{ evTotal }} 条</span>
        <span class="right">
          <button class="mini" :disabled="evLoading || !evOffset" @click="changeEventPage(evOffset - 50)">上一页</button>
          <button class="mini" :disabled="evLoading || !!evError || evOffset + 50 >= evTotal" @click="changeEventPage(evOffset + 50)">下一页</button>
        </span>
      </div>
      <div v-if="evLoading" class="card dim empty" role="status">正在加载事件…</div>
      <div v-else-if="evError" class="card err-msg" role="alert">
        {{ evError }} <button class="mini" @click="loadEvents">重试</button>
      </div>
      <div v-else class="card">
        <div v-for="e in events" :key="e.id" class="ev" :class="[e.level, e.status]" @click="openDetail(e)">
          <div class="ev-head">
            <span class="lvl" :class="e.level">{{ e.level === 'red' ? '红' : '黄' }}</span>
            <b>{{ e.rule }}</b><span class="dim">#{{ e.id }}</span><span v-if="e.owner" class="tag">{{ e.owner }} 认领</span>
            <span class="dim small">{{ e.rule_label }}</span>
            <span class="tag" :class="stTag(e.status)">{{ stName(e.status) }}</span>
            <span class="tag gray" v-if="e.suppressed">静默</span>
            <span class="tag gray" v-if="e.fire_count > 1">×{{ e.fire_count }}</span>
            <span class="dim small">{{ e.host_name }} <code>{{ e.obj }}</code></span>
            <span class="dim small right">{{ fmt(e.created_at) }}</span>
          </div>
          <div class="ev-detail dim">{{ e.detail }}</div>
        </div>
        <div v-if="!events.length" class="dim empty">{{ evTotal ? '本页暂无事件，请返回上一页' : '当前筛选条件下暂无事件' }}</div>
      </div>
    </div>

    <!-- 防护大盘（P3：三口径分开——攻击命中/处置动作/存量在封） -->
    <div v-show="tab === 'stats'">
      <div class="card filters">
        <select v-model.number="stHours" @change="loadStats()">
          <option :value="24">近 24 小时</option><option :value="72">近 3 天</option>
          <option :value="168">近 7 天</option><option :value="720">近 30 天</option>
        </select>
        <button class="mini" @click="loadStats()">刷新</button>
        <span class="dim small">口径说明：攻击命中=被打多少次（含重复触发）；处置动作=本平台真实执行的封禁/解封（对账补录单列）；存量在封=当前封着的去重快照（不受时间窗）</span>
      </div>
      <div v-if="err && tab === 'stats'" class="err-msg">{{ err }}</div>
      <template v-if="st">
        <div class="stats stats3">
          <div class="stat red"><b>{{ st.attack.hits }}</b><span>攻击命中（{{ st.attack.events }} 事件 / 红 {{ st.attack.red_events }}）</span></div>
          <div class="stat"><b>{{ st.actions.ban_new }}</b><span>新增封禁（补录 {{ st.actions.backfill }} · 失败 {{ st.actions.ban_fail }} · 白名单跳过 {{ st.actions.whitelist_skip }}）</span></div>
          <div class="stat green"><b>{{ st.actions.lifted }}</b><span>窗口内解封</span></div>
          <div class="stat"><b>{{ st.active.pairs }}</b><span>存量在封（主机×IP 对）</span></div>
          <div class="stat"><b>{{ st.active.ips }}</b><span>在封 IP 去重</span></div>
          <div class="stat"><b>{{ st.health.hits }}</b><span>健康类命中（磁盘/服务/杀软，不计攻击）</span></div>
        </div>
        <div class="dash2">
          <div class="card">
            <b class="small">攻击源 TOP（公网IP，已滤内网）</b>
            <div v-for="s in st.top_sources" :key="s.ip" class="ev yellow" @click="gotoTrace(s.ip)">
              <div class="ev-head">
                <b class="mono">{{ s.ip }}</b>
                <span class="dim small">{{ s.geo || '归属地未知' }}</span>
                <span class="tag red" v-if="s.active_ban">封禁中</span>
                <span class="dim small right">{{ s.hits }} 次命中 · 点击溯源</span>
              </div>
            </div>
            <div v-if="!st.top_sources.length" class="dim empty">窗口内无公网攻击源</div>
          </div>
          <div class="card">
            <b class="small">攻击链五阶段（窗口内命中）</b>
            <div class="chain">
              <div v-for="c in st.chain" :key="c.id" class="chain-step" :class="{ hit: c.hits > 0 }">
                <b>{{ c.name }}</b>
                <span class="dim small">{{ c.rules.join('/') }}</span>
                <span class="chain-n">{{ c.hits }}</span>
              </div>
            </div>
            <b class="small" style="margin-top:10px;display:block">规则命中分布</b>
            <div v-for="r in st.rule_dist" :key="r.rule" class="bar-row">
              <span class="mono small">{{ r.rule }}</span>
              <span class="dim small">{{ ruleLabels[r.rule] || '' }}</span>
              <div class="bar"><i :style="{ width: barW(r.hits) }"></i></div>
              <span class="small">{{ r.hits }}</span>
            </div>
            <div v-if="!st.rule_dist.length" class="dim empty">窗口内无攻击类命中</div>
          </div>
        </div>
        <div class="card">
          <b class="small">最近处置动作（台账下钻）</b>
          <div v-for="t in st.timeline" :key="t.id" class="dim small handle-line">
            {{ fmt(t.ts) }} · <b>{{ t.host_name }}</b> · <code class="mono">{{ t.ip }}</code> · {{ t.action }} ·
            <span :class="t.state === 'active' ? 'err-inline' : ''">{{ banState(t.state) }}</span> · {{ t.source }}
            <span v-if="t.lifted_at"> · 解封 {{ fmt(t.lifted_at) }}</span>
          </div>
          <div v-if="!st.timeline.length" class="dim empty">暂无处置动作</div>
        </div>
      </template>
      <div v-else class="card"><div class="dim empty">加载中…</div></div>
    </div>

    <!-- 溯源（P3：IP/账号 → 事件+台账+登录史+攻击链+归属地） -->
    <div v-show="tab === 'trace'">
      <div class="card filters">
        <input v-model="trTarget" class="mono" placeholder="输入攻击源 IP / 账号 / 关键词，如 45.155.205.99 或 administrator" style="width:340px" @keyup.enter="loadTrace" />
        <select v-model.number="trHours">
          <option :value="168">近 7 天</option><option :value="720">近 30 天</option><option :value="2160">近 90 天</option>
        </select>
        <button class="btn primary" :disabled="busy || !trTarget.trim()" @click="loadTrace">溯源</button>
        <span class="dim small">数据源：平台已采集的安全事件+封禁台账（只读，不登录被管机取证）</span>
      </div>
      <div v-if="err && tab === 'trace'" class="err-msg">{{ err }}</div>
      <template v-if="tr">
        <div class="card">
          <div class="r-head">
            <b class="mono">{{ tr.target }}</b>
            <span class="tag" :class="tr.is_ip ? 'yellow' : 'gray'">{{ tr.is_ip ? 'IP' : '关键词/账号' }}</span>
            <span class="dim small" v-if="tr.geo">{{ tr.geo }}</span>
            <span class="tag red" v-if="tr.active_ban">当前封禁中</span>
            <span class="dim small right">{{ tr.events.length }} 事件 · {{ tr.bans.length }} 台账 · {{ tr.logins.length }} 登录史</span>
          </div>
          <div class="chain" style="margin-top:8px">
            <div v-for="c in tr.chain" :key="c.id" class="chain-step" :class="{ hit: c.hit }">
              <b>{{ c.name }}</b><span class="dim small">{{ c.hit ? '已命中' : '未见' }}</span>
            </div>
          </div>
          <div class="dim small" v-if="tr.hosts.length" style="margin-top:6px">
            涉及主机：<span v-for="h in tr.hosts" :key="h.id" style="margin-right:10px">{{ h.name }} ({{ h.ip }})</span>
          </div>
        </div>
        <div class="dash2">
          <div class="card">
            <b class="small">事件时间线（{{ tr.window_hours / 24 }} 天内，最多100条）</b>
            <div v-for="e in tr.events" :key="e.id" class="ev" :class="e.level" @click="openDetail(e)">
              <div class="ev-head">
                <span class="lvl" :class="e.level">{{ e.level === 'red' ? '红' : '黄' }}</span>
                <b>{{ e.rule }}</b>
                <span class="dim small">{{ ruleLabels[e.rule] || '' }}</span>
                <span class="tag gray" v-if="e.stage">{{ stageName(e.stage) }}</span>
                <span class="tag gray" v-if="e.fire_count > 1">×{{ e.fire_count }}</span>
                <span class="dim small">{{ e.host_name }}</span>
                <span class="dim small right">{{ fmt(e.created_at) }}</span>
              </div>
              <div class="ev-detail dim">{{ e.detail }}</div>
            </div>
            <div v-if="!tr.events.length" class="dim empty">窗口内无相关事件</div>
          </div>
          <div>
            <div class="card">
              <b class="small">封禁台账</b>
              <div v-for="b in tr.bans" :key="b.id" class="ev yellow">
                <div class="ev-head">
                  <span class="tag" :class="b.state === 'active' ? 'red' : 'gray'">{{ banState(b.state) }}</span>
                  <b class="mono">{{ b.ip }}</b>
                  <span class="dim small">{{ b.host_name }} · {{ b.action }} · {{ b.source }}</span>
                  <span class="dim small right">{{ fmt(b.ts) }}</span>
                </div>
                <div v-if="b.lifted_at" class="dim small">解封 {{ fmt(b.lifted_at) }} · {{ b.lifted_by }}</div>
              </div>
              <div v-if="!tr.bans.length" class="dim empty">无关联封禁记录</div>
            </div>
            <div class="card">
              <b class="small">登录史（H8/L8 非白名单成功登录）</b>
              <div v-for="e in tr.logins" :key="e.id" class="dim small handle-line">
                {{ fmt(e.created_at) }} · <b>{{ e.host_name }}</b> · <code class="mono">{{ e.obj }}</code> · {{ e.detail }}
              </div>
              <div v-if="!tr.logins.length" class="dim empty">窗口内无该目标的成功登录记录</div>
            </div>
          </div>
        </div>
      </template>
    </div>

    <!-- 主机探针 -->
    <div v-show="tab === 'hosts'">
      <div class="card">
        <div v-for="h in probeHosts" :key="h.host_id" class="rule" :class="{ off: !h.enabled }">
          <div class="r-head">
            <b>{{ h.host_name }}</b>
            <span class="dim small mono">{{ h.host_ip }} · {{ h.asset_type }}</span>
            <span :class="['tag', h.enabled ? 'green' : 'gray']">{{ h.enabled ? '探针启用' : '停用' }}</span>
            <span class="tag" :class="h.last_status === 'error' ? 'red' : h.last_status === 'baseline' ? 'yellow' : 'green'" v-if="h.last_status">
              {{ ({ ok: '正常', error: '探针异常', baseline: '首轮建基线' } as Record<string, string>)[h.last_status] || h.last_status }}
            </span>
            <span class="right" v-if="canManage">
              <button class="mini" @click="probeNow(h)">立即探测</button>
              <button class="mini" @click="toggleHost(h)">{{ h.enabled ? '停用' : '启用' }}</button>
              <button class="mini" @click="openCfg(h)">配置</button>
            </span>
          </div>
          <div class="dim small r-meta">
            <span>每 {{ h.interval }}s · {{ h.ai_diagnose ? 'AI初诊' : '无AI' }} · 白名单 {{ (h.whitelists || []).length }} 条{{ h.channels ? ' · 渠道#' + h.channels : '' }}</span>
            <span v-if="h.last_probe_at">最近探测 {{ fmt(h.last_probe_at) }}</span>
            <span v-if="h.last_error" class="err-inline">⚠ {{ h.last_error }}</span>
            <span v-if="h.mute_until">静音至 {{ fmt(h.mute_until) }}</span>
          </div>
        </div>
        <div v-if="!probeHosts.length" class="dim empty">暂无 linux/windows 主机。先到主机管理纳管。</div>
      </div>
    </div>

    <!-- 基线浏览 -->
    <div v-show="tab === 'baselines'">
      <div class="card filters">
        <select v-model="blHost" @change="loadBaselines">
          <option :value="0">选择主机…</option>
          <option v-for="h in probeHosts" :key="h.host_id" :value="h.host_id">{{ h.host_name }} ({{ h.host_ip }})</option>
        </select>
        <span class="dim small">首轮只建基线不告警；之后与基线差分才产生事件</span>
      </div>
      <div class="card" v-if="blHost">
        <div v-for="b in baselines" :key="b.kind" class="bl">
          <div class="r-head"><b>{{ b.kind }}</b><span class="dim small right">{{ fmt(b.updated_at) }}</span></div>
          <pre class="h-lines mono">{{ blText(b.value) }}</pre>
        </div>
        <div v-if="!baselines.length" class="dim empty">该主机尚无基线——等首轮探针跑完（或点「立即探测」）</div>
      </div>
      <div class="card" v-else><div class="dim empty">先选择一台主机</div></div>
    </div>

    <!-- 封禁台账（P3：手动封禁 + 一键解封） -->
    <div v-show="tab === 'ledger'">
      <div class="card">
        <div class="toolbar">
          <span class="hint dim">P3 处置联动：暴破自动封禁（可在主机探针配置关闭）+ 手动封禁/解封。白名单与主机自身 IP 永不封；台账留痕供等保审计。</span>
        </div>
        <div class="toolbar" v-if="canManage">
          <select v-model.number="banHostId">
            <option :value="0" disabled>选择主机…</option>
            <option v-for="h in probeHosts" :key="h.host_id" :value="h.host_id">{{ h.host_name }} ({{ h.host_ip }})</option>
          </select>
          <input v-model="banIp" class="mono" placeholder="要封禁的 IPv4，如 1.2.3.4" style="width:200px" />
          <input v-model="banNote" placeholder="封禁原因（必填审计）" style="width:260px" />
          <button class="btn primary" @click="doBan" :disabled="busy || !banHostId || !validIp || !banNote.trim()">封禁 IP</button>
        </div>
        <div v-if="err && tab === 'ledger'" class="err-msg">{{ err }}</div>
        <div v-for="b in ledger" :key="b.id" class="ev yellow">
          <div class="ev-head">
            <span class="tag red" v-if="b.state === 'active'">封禁中</span>
            <span class="tag gray" v-else>{{ b.state }}</span>
            <b class="mono">{{ b.ip }}</b>
            <span class="dim small">{{ b.action }} · {{ b.source }}</span>
            <span class="dim small">{{ b.note }}</span>
            <span class="dim small right">{{ fmt(b.ts) }}</span>
            <button v-if="canManage && b.state === 'active'" class="btn tiny" @click="doUnban(b)" :disabled="busy">解封</button>
          </div>
          <div v-if="b.lifted_at" class="dim small">解封 {{ fmt(b.lifted_at) }} · {{ b.lifted_by }}</div>
        </div>
        <div v-if="!ledger.length" class="dim empty">暂无封禁台账记录</div>
      </div>
    </div>

    <!-- 三级右侧宽抽屉：安全事件取证与闭环处置 -->
    <WsDrawer
      :open="!!detail"
      wide
      :title="detail ? '#' + detail.id + ' · ' + detail.rule + ' ' + detail.rule_label : ''"
      :subtitle="detail ? detail.host_name + ' (' + detail.host_ip + ') · 对象 ' + detail.obj + ' · ' + fmt(detail.created_at) : ''"
      @close="closeEvent()"
    >
      <template #badge v-if="detail">
        <span class="lvl" :class="detail.level">{{ detail.level === 'red' ? '红' : '黄' }}</span>
        <span class="tag" :class="stTag(detail.status)">{{ stName(detail.status) }}</span>
      </template>
      <template v-if="detail">
        <div class="ws-kv">
          <div><small>目标主机</small><b>{{ detail.host_name + ' (' + detail.host_ip + ')' }}</b></div>
          <div><small>涉及对象</small><span class="mono">{{ detail.obj }}</span></div>
          <div><small>累计触发</small><b>{{ detail.fire_count + ' 次' }}</b></div>
          <div><small>发现时间</small><span>{{ fmt(detail.created_at) + (detail.suppressed ? ' · 静默记录' : '') }}</span></div>
        </div>
        <div class="ev-detail">{{ detail.detail }}</div>
        <section class="links7" v-if="detail.links">
          <b>{{ '关联排查 · ' + fmt(detail.links.at) }}</b>
          <div class="dim">同主机事件、同 IP 的 WAF 命中取前后 30 分钟，仅作线索。</div>
          <div>处置台账 <span v-if="!detail.links.ledger.length" class="dim">暂无关联记录</span>
            <div v-for="l in detail.links.ledger" :key="l.id">{{ l.ip }} · {{ banResult[l.state] || l.state }} · {{ fmt(l.ts) }}</div>
          </div>
          <div>同机事件 <span v-if="!detail.links.related.length" class="dim">无</span>
            <button class="mini" v-for="l in detail.links.related" :key="l.id" :disabled="busy" @click="openDetail(l)">#{{ l.id }} {{ l.rule }} · {{ stName(l.status) }}</button>
          </div>
          <div v-if="detail.links.ip">WAF · {{ detail.links.ip }} <span v-if="!detail.links.waf.length" class="dim">无匹配记录</span>
            <div v-for="l in detail.links.waf" :key="l.id">{{ fmt(l.ts) }} · {{ l.site }} · {{ l.rule }} · {{ wafLabel[l.action] || l.action }}</div>
          </div>
          <div>最近巡检 · 未关闭的高危及以上 <span v-if="!detail.links.findings.length" class="dim">{{ detail.links.scan_error ? '本机采集异常，风险未知' : detail.links.scan_id ? '无' : '暂无可用巡检' }}</span>
            <button v-for="l in detail.links.findings" :key="l.id" :disabled="busy" class="mini" @click="openRisk(detail.links.scan_id, l.id)">#{{ l.id }} {{ l.title }} →</button>
          </div>
        </section>
        <div class="ws-drawer-sec" v-if="detail.ai_diagnosis">
          <h4>{{ 'AI 初诊（' + detail.ai_diagnosis_status + '）' }}</h4>
          <pre class="ws-code-box light wrap">{{ detail.ai_diagnosis }}</pre>
        </div>
        <div class="ws-drawer-sec" v-if="detail.evidence">
          <h4>证据摘录（≤4KB）</h4>
          <pre class="ws-code-box wrap">{{ detail.evidence }}</pre>
        </div>
        <div class="ws-drawer-sec" v-if="detail.notified">
          <h4>通知记录</h4>
          <div class="dim small">{{ detail.notified }}</div>
        </div>
        <div class="ws-drawer-sec" v-if="detail.handles && detail.handles.length">
          <h4>处置流水</h4>
          <div v-for="h in detail.handles" :key="h.id" class="dim small handle-line">
            {{ fmt(h.ts) }} · <b>{{ h.by }}</b> → {{ stName(h.state) }}<span v-if="h.note">：{{ h.note }}</span>
          </div>
        </div>
        <div class="ws-drawer-sec" v-if="canManage && ['open', 'claimed', 'handled', 'fp'].includes(detail.status)">
          <h4>处置结论（办结/误报必填）</h4>
          <textarea v-model="handleNote" maxlength="2000" :disabled="busy" rows="2" class="sec-note-area" placeholder="如：已核实为运维跳板机扫描，加白名单；或：确认为爆破，已在防火墙封禁"></textarea>
        </div>
        <div v-if="err" class="err-msg">{{ err }}</div>
      </template>
      <template #footer v-if="detail">
        <template v-if="canManage && ['open', 'claimed', 'handled', 'fp'].includes(detail.status)">
          <button :disabled="busy" @click="openDetail(detail, true)">刷新详情</button>
          <button v-if="detail.status === 'open'" @click="doTransition('claim')" :disabled="busy">认领</button>
          <button class="primary" v-if="['open', 'claimed'].includes(detail.status)" @click="doTransition('handle')" :disabled="busy">办结</button>
          <button v-if="['open', 'claimed'].includes(detail.status)" @click="doTransition('fp')" :disabled="busy">标记误报</button>
          <button v-if="['handled', 'fp'].includes(detail.status)" @click="doTransition('reopen')" :disabled="busy">重新打开</button>
        </template>
        <button @click="closeEvent()">关闭</button>
      </template>
    </WsDrawer>

    <!-- 主机配置弹窗 -->
    <div class="mask" v-if="cfgHost" @click.self="cfgHost = null">
      <div class="dlg">
        <h3>探针配置 · {{ cfgHost.host_name }}</h3>
        <div class="grid3">
          <label class="chk"><input type="checkbox" v-model="cfgForm.enabled" /> 启用探针</label>
          <label>间隔(秒) <input v-model.number="cfgForm.interval" type="number" min="60" max="86400" /></label>
          <label>静音(分钟,0=取消) <input v-model.number="cfgForm.mute_minutes" type="number" min="0" max="10080" /></label>
        </div>
        <label class="chk"><input type="checkbox" v-model="cfgForm.ai_diagnose" /> 事件触发后 AI 初诊</label>
        <div class="dim small">SSH/登录暴破类（L6/L7/H6/H7）不做初诊：证据即失败计数+来源IP，自动封禁已兜底；其余规则照常初诊。</div>
        <label class="chk" title="P3 已生效：暴破 L6/H6红 自动封禁来源IP（白名单与主机自身IP永不封）；关闭=只告警不封"><input type="checkbox" v-model="cfgForm.auto_ban" /> 自动封禁（P3 已生效，默认开）</label>
        <label>白名单（每行一个 IP/CIDR/前缀如 172.22.；内网段永不告警）
          <textarea v-model="cfgForm.whitelistText" rows="4" class="mono"></textarea>
        </label>
        <label>通知渠道（逗号分隔ID，空=全部启用渠道）
          <input v-model="cfgForm.channels" placeholder="如 1,3" />
        </label>
        <div class="sec-block">
          <b class="small">规则开关</b>
          <div class="rule-grid">
            <label v-for="(label, k) in ruleLabels" :key="k" class="chk" :title="label">
              <input type="checkbox" v-model="cfgForm.rules[k]" /> {{ k }}
            </label>
          </div>
        </div>
        <div class="dlg-act">
          <button class="btn" @click="cfgHost = null">取消</button>
          <button class="btn primary" @click="saveCfg" :disabled="busy">保存</button>
        </div>
        <div v-if="err" class="err-msg">{{ err }}</div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { usePagePolling } from '../usePagePolling'
import { api } from '../api'
import { can } from '../auth'
import WsDrawer from '../components/WsDrawer.vue'

const canManage = computed(() => can('monitor_manage'))
const tab = ref('events')
const ov = ref<any>(null)
const coverage=computed(()=>ov.value?.auto_ban_summary)
const coverageLoading=ref(true)
const banResult:Record<string,string>={active:'在封',lifted:'已解封',skipped:'已跳过',failed:'执行失败',error:'执行异常'}
const events = ref<any[]>([])
const evTotal = ref(0)
const evOffset = ref(0)
const evLoading = ref(true)
const evError = ref('')
const draftSearch=ref(''),activeSearch=ref(''),evHours=ref(''),anchor=ref(0)
function applySearch(){activeSearch.value=draftSearch.value;changeEventPage(0)}
function pickEvents(status:string,level=''){
  tab.value='events';fStatus.value=status;fLevel.value=level;fRule.value='';draftSearch.value='';evHours.value='';applySearch()
}
const fStatus = ref('open')
const fLevel = ref('')
const fRule = ref('')
const ruleLabels = ref<Record<string, string>>({})
const probeHosts = ref<any[]>([])
const blHost = ref(0)
const baselines = ref<any[]>([])
const ledger = ref<any[]>([])
const banHostId = ref(0)
const banIp = ref('')
const banNote = ref('')
// 前端 IPv4 校验与后端 _valid_ipv4 同口径（含 0-255 段值校验，拦掉 1.2.3.256 这类）
const validIp = computed(() => {
  const m = banIp.value.trim().match(/^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/)
  return !!m && m.slice(1).every((x: string) => Number(x) <= 255)
})
const detail = ref<any>(null)
const handleNote = ref('')
const cfgHost = ref<any>(null)
const cfgForm = ref<any>({})
const busy = ref(false)
const err = ref('')
// P3 防护大盘 / 溯源
const st = ref<any>(null)
const stHours = ref(24)
const tr = ref<any>(null)
const trTarget = ref('')
const trHours = ref(720)

const fmt = (t: string) => t ? new Date(t.endsWith('Z') ? t : t + 'Z').toLocaleString('zh-CN', { hour12: false, month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }) : '-'
const stName = (s: string) => ({ open: '待处置', claimed: '已认领', handled: '已办结', fp: '误报' }[s] || s)
const stTag = (s: string) => ({ open: 'red', claimed: 'yellow', handled: 'green', fp: 'gray' }[s] || 'gray')
const banState = (s: string) => ({ active: '封禁中', lifted: '已解封', skipped: '跳过', failed: '失败' }[s] || s)
const stageName = (s: string) => ({ recon: '侦察', brute: '暴破', access: '访问', persist: '持久化', impact: '破坏' }[s] || s)
const blText = (v: any) => typeof v === 'string' ? v : JSON.stringify(v, null, 1)
const barW = (n: number) => {
  const mx = Math.max(1, ...(st.value?.rule_dist || []).map((x: any) => x.hits))
  return Math.max(3, Math.round(n / mx * 100)) + '%'
}

// 请求序号防竞态：快速切换时间窗/连点刷新时只接受最新请求的结果；
// 不复用全页 busy（那会禁用封禁/解封等无关按钮）。silent=轮询场景不写 err。
let statsSeq = 0
async function loadStats(silent = false) {
  const seq = ++statsSeq
  try {
    const data = await api.get('/api/sec/stats?hours=' + stHours.value)
    if (seq === statsSeq) st.value = data
  } catch (e: any) {
    if (seq === statsSeq) {
      st.value = null   // 失败清空：不留旧时间窗数据误导
      if (!silent) err.value = e.message || '统计加载失败'
    }
  }
}
let traceSeq = 0
async function loadTrace() {
  const seq = ++traceSeq
  err.value = ''; busy.value = true; tr.value = null   // 先清旧目标数据再请求
  try {
    const data = await api.get('/api/sec/trace?hours=' + trHours.value + '&target=' + encodeURIComponent(trTarget.value.trim()))
    if (seq === traceSeq) tr.value = data
  } catch (e: any) { if (seq === traceSeq) { err.value = e.message || '溯源查询失败'; tr.value = null } }
  finally { if (seq === traceSeq) busy.value = false }
}
function gotoTrace(ip: string) {
  tab.value = 'trace'; trTarget.value = ip
  loadTrace()
}

let evSeq = 0
function changeEventPage(offset: number) {
  evOffset.value = Math.max(0, offset)
  evLoading.value = true
  loadEvents()
}
async function loadEvents() {
  const seq = ++evSeq
  if (evError.value) evLoading.value = true
  evError.value = ''
  const qs = new URLSearchParams({ limit: '50', offset: String(evOffset.value) })
  if (fStatus.value) qs.set('status', fStatus.value)
  if (fLevel.value) qs.set('level', fLevel.value)
  if(activeSearch.value) qs.set('search',activeSearch.value)
  if(evHours.value) qs.set('hours',evHours.value)
  if(evOffset.value && anchor.value) qs.set('anchor',String(anchor.value))
  if (fRule.value) qs.set('rule', fRule.value)
  try {
    const r = await api.get('/api/sec/events?' + qs.toString())
    if (seq !== evSeq) return
    if (!Array.isArray(r?.items) || !Number.isInteger(r.total)) throw new Error('事件数据格式异常')
    events.value = r.items
    evTotal.value = r.total; anchor.value=r.anchor||0;evOffset.value=r.offset??evOffset.value
  } catch (e: any) {
    if (seq === evSeq) evError.value = '事件加载失败' + (e?.message ? '，' + e.message : '')
  } finally {
    if (seq === evSeq) evLoading.value = false
  }
}
async function loadHosts() { probeHosts.value = await api.get('/api/sec/hosts') }
async function loadBaselines() {
  baselines.value = blHost.value ? await api.get('/api/sec/baselines?host_id=' + blHost.value) : []
}
async function loadLedger() { err.value = ''; ledger.value = await api.get('/api/sec/ledger?limit=200') }
async function doBan() {
  err.value = ''; busy.value = true
  try {
    const r = await api.post('/api/sec/ban', { host_id: banHostId.value, ip: banIp.value.trim(), note: banNote.value.trim() })
    if (r && r.ok === false) err.value = r.detail || '封禁失败'
    else { banIp.value = ''; banNote.value = '' }
    await loadLedger()
  } catch (e: any) { err.value = e.message || '封禁失败' }
  finally { busy.value = false }
}
async function doUnban(b: any) {
  err.value = ''; busy.value = true
  try {
    const r = await api.post('/api/sec/unban/' + b.id, {})
    if (r && r.ok === false) err.value = r.detail || '解封失败'
    await loadLedger()
  } catch (e: any) { err.value = e.message || '解封失败' }
  finally { busy.value = false }
}
async function loadAll() {
  const eventsRequest = loadEvents()
  try {
    ov.value = await api.get('/api/sec/overview')
  } catch { ov.value = null } finally {coverageLoading.value=false}
  await eventsRequest
  try {
    if (tab.value === 'hosts') await loadHosts()
    if (tab.value === 'ledger') await loadLedger()
    if (tab.value === 'stats') await loadStats(true)
  } catch (e: any) { /* 轮询失败静默，下轮重试；避免 unhandled rejection 刷屏 */ }
}

const wafLabel:Record<string,string>={block:'拦截',log:'仅记录',blocked:'拦截',logged:'仅记录',cc_banned:'限流封禁'}
let detailSeq=0
function closeEvent(){
  if(busy.value || (handleNote.value.trim() && !confirm('放弃尚未提交的处置说明？'))) return false
  detailSeq++;detail.value=null;handleNote.value='';return true
}
function openRisk(scan:number,id:number){
  if(!closeEvent())return
  sessionStorage.setItem('jy-sec-risk',JSON.stringify([scan,id]))
  window.dispatchEvent(new CustomEvent('aibotops-nav',{detail:'vuln'}))
}
async function openDetail(e:any,keep=false){
  if(busy.value||(!keep&&handleNote.value.trim()&&!confirm('放弃尚未提交的处置说明？')))return
  const seq=++detailSeq;err.value=''
  try{
    const item=await api.get('/api/sec/events/'+e.id)
    if(seq!==detailSeq)return
    detail.value=item
    if(!keep)handleNote.value=''
  }catch(x:any){if(seq===detailSeq)err.value=x.message||'详情加载失败'}
}
async function doTransition(action:string){
  if(busy.value)return
  detailSeq++;busy.value=true;err.value=''
  const d=detail.value
  let saved=false
  try{
    await api.post('/api/sec/events/'+d.id+'/'+action,{note:handleNote.value,expected_status:d.status,expected_fire:d.fire_count,expected_handle:d.handles?.slice(-1)[0]?.id||0})
    saved=true;handleNote.value=''
    detail.value=await api.get('/api/sec/events/'+d.id)
    await loadAll()
  }catch(x:any){err.value=saved?'操作已提交，请刷新详情确认':(x.message||'操作失败，请刷新详情')}
  finally{busy.value=false}
}

async function probeNow(h: any) {
  err.value = ''
  try {
    const r = await api.post('/api/sec/probe-now/' + h.host_id, {})
    if (r && r.ok === false) err.value = r.message || '探针触发失败'
    setTimeout(loadHosts, 8000)
  } catch (e: any) { err.value = e.message || '探针触发失败' }
}
async function toggleHost(h: any) {
  err.value = ''
  try {
    await api.put('/api/sec/cfg/' + h.host_id, { enabled: !h.enabled })
    await loadAll()
  } catch (e: any) { err.value = e.message || '切换失败' }
}
function openCfg(h: any) {
  err.value = ''
  cfgHost.value = h
  const rules: Record<string, boolean> = {}
  for (const k of Object.keys(ruleLabels.value)) rules[k] = h.rule_enabled?.[k] !== false
  cfgForm.value = {
    enabled: h.enabled, interval: h.interval, ai_diagnose: h.ai_diagnose,
    auto_ban: h.auto_ban !== false,
    channels: h.channels || '', mute_minutes: 0, rules,
    whitelistText: (h.whitelists || []).join('\n'),
  }
}
async function saveCfg() {
  busy.value = true; err.value = ''
  try {
    await api.put('/api/sec/cfg/' + cfgHost.value.host_id, {
      enabled: cfgForm.value.enabled, interval: cfgForm.value.interval,
      ai_diagnose: cfgForm.value.ai_diagnose, auto_ban: cfgForm.value.auto_ban,
      channels: cfgForm.value.channels,
      mute_minutes: cfgForm.value.mute_minutes, rule_enabled: cfgForm.value.rules,
      whitelists: cfgForm.value.whitelistText.split('\n').map((x: string) => x.trim()).filter(Boolean),
    })
    cfgHost.value = null
    await loadAll()
  } catch (e: any) { err.value = e.message || '保存失败' }
  finally { busy.value = false }
}

usePagePolling(loadAll, 20000)
onMounted(async () => {
  try { ruleLabels.value = (await api.get('/api/sec/rules')).labels || {} } catch { /* */ }
  await loadHosts()
})

</script>

<style scoped>
.cov-note { margin: 0 0 12px; font-size: 12.5px; color: var(--text-dim); background: var(--panel); border: 1px solid var(--border); border-radius: 8px; padding: 7px 12px; }
.cov-note summary { cursor: pointer; line-height: 1.5; }
.cov-note p { margin: 6px 0 2px; font-size: 12px; line-height: 1.6; }
.top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; }
.hint { font-size: 12px; margin-bottom: 12px; line-height: 1.7; }
.stats { display: grid; grid-template-columns: repeat(6, 1fr); gap: 10px; margin-bottom: 12px; }
.stat { background: var(--panel); border: 1px solid var(--border); border-radius: 10px; padding: 10px 14px; text-align: center; }
.stat b { display: block; font-size: 22px; color: var(--neon); }
.stat span { font-size: 11px; color: var(--text-dim); }
.stat.red b { color: var(--red); }
.stat.green b { color: var(--green); }
.tabs { display: flex; gap: 6px; margin-bottom: 12px; }
.tabs a { padding: 6px 16px; border-radius: 8px; font-size: 13px; cursor: pointer; color: var(--text-dim); border: 1px solid transparent; }
.tabs a:hover { color: var(--text); background: var(--panel); }
.tabs a.on { color: var(--neon); background: var(--neon-dim); border-color: rgba(36,91,205,.25); }
.filters { display: flex; align-items: center; gap: 8px; padding: 10px 14px; margin-bottom: 12px; flex-wrap: wrap; }
.filters select { background: var(--panel); border: 1px solid var(--control); color: var(--text); border-radius: 6px; padding: 5px 8px; font-size: 12.5px; }
.filters .right { margin-left: auto; display: flex; gap: 5px; }
.ev { border: 1px solid var(--border); border-radius: 9px; padding: 9px 12px; margin-bottom: 8px; cursor: pointer; }
.ev:hover { border-color: var(--neon); }
.ev.red { border-left: 3px solid var(--red); }
.ev.yellow { border-left: 3px solid var(--yellow, var(--yellow)); }
.ev.handled, .ev.fp { opacity: .55; }
.ev-head { display: flex; align-items: center; gap: 8px; font-size: 12.5px; flex-wrap: wrap; }
.ev-head .right { margin-left: auto; }
.ev-head code { color: var(--green); font-size: 11px; }
.ev-detail { font-size: 12px; margin-top: 5px; line-height: 1.6; word-break: break-all; }
.lvl { font-size: 10px; padding: 1px 7px; border-radius: 4px; }
.lvl.red { background: rgba(220,38,38,.2); color: var(--red); }
.lvl.yellow { background: rgba(251,191,36,.15); color: var(--yellow); }
.tag { font-size: 10px; padding: 1px 8px; border-radius: 4px; }
.tag.green { background: rgba(19,157,109,.15); color: var(--green); }
.tag.red { background: rgba(248,113,113,.15); color: var(--red); }
.tag.yellow { background: rgba(251,191,36,.15); color: var(--yellow); }
.tag.gray { background: var(--border); color: var(--text-dim); }
.rule { border: 1px solid var(--border); border-radius: 9px; padding: 9px 12px; margin-bottom: 8px; }
.rule.off { opacity: .5; }
.r-head { display: flex; align-items: center; gap: 8px; font-size: 13px; flex-wrap: wrap; }
.r-head .right { margin-left: auto; display: flex; gap: 5px; }
.r-meta { display: flex; flex-direction: column; gap: 2px; margin-top: 6px; }
.err-inline { color: var(--red); }
.bl { margin-bottom: 10px; }
.h-lines { background: var(--panel); border-radius: 6px; padding: 8px 10px; font-size: 11px; color: var(--text);
  white-space: pre-wrap; word-break: break-all; max-height: 200px; overflow: auto; margin: 7px 0 0; }
.h-lines.ai { color: var(--green); }
.empty { text-align: center; padding: 28px; font-size: 12.5px; }
.small { font-size: 11px; }
.mono { font-family: Consolas, monospace; }
.mini { padding: 2px 9px; font-size: 11px; }
.mask { position: fixed; inset: 0; background: rgba(5,8,15,.75); display: flex; align-items: center; justify-content: center; z-index: 50; }
.dlg { background: var(--panel); border: 1px solid var(--control); border-radius: 12px; padding: 22px; width: 560px; max-width: 92vw; max-height: 88vh; overflow-y: auto; }
.dlg.wide { width: 720px; }
.dlg h3 { margin-bottom: 12px; font-size: 15px; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.dlg label { display: flex; flex-direction: column; gap: 5px; font-size: 12.5px; color: var(--text-dim); margin-bottom: 11px; }
.dlg input, .dlg select, .dlg textarea { background: var(--panel); border: 1px solid var(--control); color: var(--text); border-radius: 6px; padding: 7px 10px; font-size: 13px; }
.meta-line { margin-bottom: 8px; }
.meta-line code { color: var(--green); }
.sec-block { margin-top: 12px; }
.handle-line { padding: 3px 0; border-bottom: 1px dashed var(--border); }
.grid3 { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 10px; }
.chk { flex-direction: row !important; align-items: center; gap: 6px !important; }
.rule-grid { display: grid; grid-template-columns: repeat(5, 1fr); gap: 4px; margin-top: 6px; }
.dlg-act { display: flex; justify-content: flex-end; gap: 8px; margin-top: 14px; flex-wrap: wrap; }
.btn { background: var(--bg-soft); border: 1px solid var(--control); color: var(--text); padding: 6px 14px; border-radius: 7px; cursor: pointer; font-size: 13px; }
.btn.primary { background: linear-gradient(135deg, #2563eb, #1d4ed8); border-color: #3b82f6; }
.btn:disabled { opacity: .45; cursor: not-allowed; }
.err-msg { color: var(--red); font-size: 12px; margin-top: 9px; }
/* P3 防护大盘 / 溯源 */
.stats3 { grid-template-columns: repeat(6, 1fr); }
.dash2 { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-bottom: 12px; align-items: start; }
.dash2 .card { margin-bottom: 12px; }
@media (max-width: 1100px) { .dash2 { grid-template-columns: 1fr; } .stats3 { grid-template-columns: repeat(3, 1fr); } }
.chain { display: flex; gap: 6px; margin-top: 8px; flex-wrap: wrap; }
.chain-step { flex: 1; min-width: 90px; border: 1px solid var(--border); border-radius: 8px; padding: 7px 9px;
  display: flex; flex-direction: column; gap: 2px; opacity: .55; position: relative; }
.chain-step b { font-size: 12px; }
.chain-step.hit { opacity: 1; border-color: rgba(248,113,113,.5); background: rgba(248,113,113,.07); }
.chain-step.hit b { color: var(--red); }
.chain-n { position: absolute; top: 6px; right: 8px; font-size: 13px; color: var(--neon); }
.bar-row { display: grid; grid-template-columns: 34px 150px 1fr 46px; gap: 8px; align-items: center; padding: 3px 0; }
.bar { background: var(--panel); border-radius: 4px; height: 10px; overflow: hidden; }
.bar i { display: block; height: 100%; background: linear-gradient(90deg, #2563eb, var(--neon)); border-radius: 4px; }
.coverage{display:flex;align-items:center;gap:6px 18px;flex-wrap:wrap;font-size:13px;padding:14px 16px;border:1px solid var(--border);border-radius:10px;background:var(--panel);margin:10px 0}
.coverage small{flex:1 0 100%;font-size:12px;color:var(--text-dim);line-height:1.7}
@media(max-width:760px){
.stats,.tabs{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px}
.stats3{grid-template-columns:repeat(2,minmax(0,1fr))}
.stat{padding:8px 6px}.stat b{font-size:18px}.stat span{white-space:normal;overflow-wrap:anywhere;line-height:1.35;display:block}
.bar-row{grid-template-columns:34px minmax(0,110px) 1fr 36px;gap:6px}
.search7{min-width:0;width:100%}
.tabs a{padding:6px 0;text-align:center;white-space:nowrap}
.coverage{gap:6px 12px;padding:12px}.coverage strong{width:100%}
}

button.stat{cursor:pointer;color:var(--text);font:inherit}
button.stat:hover{border-color:var(--neon)}
.links7{padding:12px 14px;background:var(--neon-dim);border-radius:9px;margin:12px 0;font-size:13px;line-height:1.7;overflow-wrap:anywhere}
.links7>div+div{margin-top:7px;border-top:1px solid var(--control);padding-top:6px}
.links7 button,.filters .mini{max-width:100%;white-space:normal;overflow-wrap:anywhere}
.links7 button{margin:3px 4px}
.search7{min-width:220px;padding:7px 10px;border:1px solid var(--control);background:var(--panel);color:var(--text);border-radius:6px}
.dlg,.ev-head,.ev{overflow-wrap:anywhere}

.dlg .btn.primary{color:white}
.sec-note-area { width: 100%; border: 1px solid var(--control); border-radius: 7px; padding: 8px 10px; font-size: 13px; background: var(--panel); color: var(--text); resize: vertical; box-sizing: border-box; }
</style>
