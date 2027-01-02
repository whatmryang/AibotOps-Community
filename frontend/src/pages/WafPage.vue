<template>
  <div class="page sl-waf">
    <!-- 顶部标题与全局状态栏 -->
    <div class="ws-head">
      <div class="ws-title">
        <h2>WAF 防火墙</h2>
        <span class="ws-pill" :class="enabledSitesCount > 0 ? 'ok' : ''">
          {{ sites.length ? ('防护应用 ' + enabledSitesCount + ' / ' + sites.length + ' 在线') : '暂无防护应用' }}
        </span>
        <span class="ws-pill" v-if="platform" :class="stats.heartbeat?.known ? (stats.heartbeat.online === stats.heartbeat.known ? 'ok' : 'err') : ''">
          {{ stats.heartbeat?.known ? ('网关节点 ' + stats.heartbeat.online + ' / ' + stats.heartbeat.known + ' 在线') : '网关待接入' }}
        </span>
      </div>
      <div class="ws-acts">
        <button v-if="sectionEnabled('site_ops')" class="btn" type="button" @click="goSiteOps">站点与反代编排 ↗</button>
        <button class="btn" type="button" @click="loadAll">刷新</button>
        <button class="btn primary" type="button" v-if="isAdmin" @click="openCreateSite">＋ 添加防护应用</button>
      </div>
    </div>

    <p role="alert" class="err7" v-if="pageErr">
      {{ pageErr }}
      <button class="btn sm" type="button" @click="loadAll">刷新</button>
    </p>

    <!-- 一级页签（参考雷池 SafeLine WAF 信息架构） -->
    <div class="ws-tabs" role="tablist" aria-label="WAF 模块">
      <button v-for="t in mainTabs" :key="t.key" type="button" role="tab"
        :aria-selected="tab === t.key" :class="{ on: tab === t.key }"
        @click="switchMainTab(t.key)">
        {{ t.label }}
        <span v-if="t.cnt !== undefined" class="ws-cnt" :class="{ alert: t.alert }">{{ t.cnt }}</span>
      </button>
    </div>

    <!-- ==================== 1. 数据统计（安全态势驾驶舱） ==================== -->
    <template v-if="tab === 'overview'">
      <div class="sl-kpis">
        <div class="sl-kpi">
          <div class="sl-kpi-lbl">24h 攻击检测</div>
          <div class="sl-kpi-val mono">{{ stats.total_24h ?? 0 }}</div>
          <div class="sl-kpi-sub">近 24 小时命中检测请求</div>
        </div>
        <div class="sl-kpi is-danger">
          <div class="sl-kpi-lbl">已拦截攻击</div>
          <div class="sl-kpi-val mono">{{ stats.blocked_24h ?? 0 }}</div>
          <div class="sl-kpi-sub">403 规则阻断 + 429 频率封禁</div>
        </div>
        <div class="sl-kpi is-ok">
          <div class="sl-kpi-lbl">有效拦截率</div>
          <div class="sl-kpi-val mono">{{ blockRateText }}</div>
          <div class="sl-kpi-bar"><i :style="{ width: blockRatePct + '%' }"></i></div>
          <div class="sl-kpi-sub">{{ '观察记录 ' + logged24h + ' 次' }}</div>
        </div>
        <button type="button" class="sl-kpi is-link" @click="switchMainTab('sites')">
          <div class="sl-kpi-lbl">防护中应用</div>
          <div class="sl-kpi-val mono">{{ enabledSitesCount + ' / ' + sites.length }}</div>
          <div class="sl-kpi-sub">{{ '拦截模式 ' + blockModeSitesCount + ' · 观察模式 ' + monitorModeSitesCount }}</div>
        </button>
        <button type="button" class="sl-kpi is-link" @click="switchMainTab('rules')">
          <div class="sl-kpi-lbl">生效防护规则</div>
          <div class="sl-kpi-val mono">{{ enabledAllRulesCount + ' / ' + allRules.length }}</div>
          <div class="sl-kpi-sub">{{ '检测规则 ' + detectionRuleCount + ' · 黑白名单 ' + aclRuleCount }}</div>
        </button>
      </div>

      <div class="sl-charts">
        <!-- 24h 趋势图 -->
        <section class="sl-card">
          <div class="sl-card-head">
            <h3>24 小时攻击与拦截趋势</h3>
            <div class="sl-legend">
              <span><i class="dot blk"></i>已拦截</span>
              <span><i class="dot log"></i>观察记录</span>
            </div>
          </div>
          <div class="sl-chart-wrap">
            <svg class="sl-svg" viewBox="0 0 600 176" role="img" aria-label="24 小时攻击与拦截趋势">
              <!-- 网格线与 Y 轴刻度 -->
              <g v-for="g in chartGrid" :key="g.y">
                <line x1="34" :y1="g.y" x2="590" :y2="g.y" class="sl-grid" />
                <text x="28" :y="g.y + 4" text-anchor="end" class="sl-tick">{{ g.label }}</text>
              </g>
              <!-- 24 小时堆叠柱状 -->
              <g v-for="(b, idx) in hourlyBuckets" :key="b.key">
                <title>{{ b.label + ' · 拦截 ' + b.blocked + ' / 记录 ' + b.logged }}</title>
                <rect :x="barX(idx)" :y="146 - barH(b.blocked)" :width="15" :height="barH(b.blocked)" rx="2" class="sl-bar-blk" />
                <rect v-if="b.logged > 0" :x="barX(idx)" :y="146 - barH(b.blocked) - barH(b.logged)" :width="15" :height="barH(b.logged)" rx="2" class="sl-bar-log" />
                <text v-if="idx % 4 === 0 || idx === 23" :x="barX(idx) + 7.5" y="166" text-anchor="middle" class="sl-tick">{{ b.label }}</text>
              </g>
            </svg>
            <div v-if="!recentTotal24h" class="sl-chart-empty">
              <span>近 24 小时无攻击波峰 · 防护引擎实时值守中</span>
            </div>
          </div>
        </section>

        <!-- 攻击类型分布 -->
        <section class="sl-card">
          <div class="sl-card-head">
            <h3>攻击类型分布（24h）</h3>
            <span class="dim small">{{ '共 ' + distTotal + ' 次命中' }}</span>
          </div>
          <div class="sl-dist">
            <div v-for="v in attackDistribution" :key="v.key" class="sl-dist-row">
              <div class="sl-dist-meta">
                <span class="sl-dist-name">{{ v.label }}</span>
                <span class="mono small">{{ v.count + ' (' + v.pct + '%)' }}</span>
              </div>
              <div class="sl-track">
                <i :style="{ width: v.pct + '%', background: v.color }"></i>
              </div>
            </div>
          </div>
        </section>
      </div>

      <div class="sl-boards">
        <!-- TOP 攻击源 IP -->
        <section class="sl-card">
          <div class="sl-card-head">
            <h3>TOP 攻击源 IP（24h）</h3>
            <button type="button" class="sl-link" @click="switchMainTab('acl')">黑白名单 →</button>
          </div>
          <div v-if="(stats.top_ips || []).length" class="sl-rank-list">
            <div v-for="(t, i) in (stats.top_ips || []).slice(0, 6)" :key="t.ip" class="sl-rank-row">
              <span class="sl-rank-no" :class="{ top: i < 3 }">{{ '#' + (i + 1) }}</span>
              <span class="mono sl-rank-ip">{{ t.ip }}</span>
              <div class="sl-track sm">
                <i :style="{ width: topIpWidth(t.count) + '%' }"></i>
              </div>
              <b class="mono sl-rank-cnt">{{ '×' + t.count }}</b>
              <div class="sl-rank-acts">
                <button type="button" class="sl-link" @click="filterIp(t.ip)">查日志</button>
                <button v-if="isAdmin" type="button" class="sl-link danger" @click="quickAcl(t.ip, 'ip_black', 0)">拉黑</button>
              </div>
            </div>
          </div>
          <div v-else class="sl-empty">近 24 小时暂无攻击源记录</div>
        </section>

        <!-- 最新攻击实时流 -->
        <section class="sl-card">
          <div class="sl-card-head">
            <h3>最新攻击实时流</h3>
            <button type="button" class="sl-link" @click="switchMainTab('events')">查看全部 →</button>
          </div>
          <div v-if="latestEvents.length" class="sl-feed">
            <button v-for="e in latestEvents" :key="e.id" type="button" class="sl-feed-row" @click="openEventDrawer(e)">
              <span class="sl-feed-time mono dim">{{ shortTime(e.ts) }}</span>
              <span class="sl-act-pill" :class="e.action">{{ actName(e.action) }}</span>
              <span class="mono sl-feed-ip">{{ e.client_ip }}</span>
              <span class="mono sl-feed-uri">{{ e.method + ' ' + e.uri }}</span>
              <span class="sl-rule-chip">{{ e.rule_name }}</span>
            </button>
          </div>
          <div v-else class="sl-empty">暂无最近攻击事件</div>
        </section>
      </div>
    </template>

    <!-- ==================== 2. 防护应用（反代站点卡片） ==================== -->
    <template v-if="tab === 'sites'">
      <div class="sl-toolbar">
        <div class="ws-seg" role="group" aria-label="站点防护模式筛选">
          <button type="button" :class="{ on: siteModeFilter === 'all' }" :aria-pressed="siteModeFilter === 'all'" @click="siteModeFilter = 'all'">
            {{ '全部 ' + sites.length }}
          </button>
          <button type="button" :class="{ on: siteModeFilter === 'block' }" :aria-pressed="siteModeFilter === 'block'" @click="siteModeFilter = 'block'">
            {{ '拦截模式 ' + blockModeSitesCount }}
          </button>
          <button type="button" :class="{ on: siteModeFilter === 'monitor' }" :aria-pressed="siteModeFilter === 'monitor'" @click="siteModeFilter = 'monitor'">
            {{ '观察模式 ' + monitorModeSitesCount }}
          </button>
          <button type="button" :class="{ on: siteModeFilter === 'off' }" :aria-pressed="siteModeFilter === 'off'" @click="siteModeFilter = 'off'">
            {{ '已关闭 ' + offModeSitesCount }}
          </button>
        </div>
        <div class="sl-toolbar-right">
          <input class="sl-search" v-model.trim="siteKeyword" placeholder="搜索防护域名或上游回源地址…" aria-label="搜索防护应用" />
          <button v-if="isAdmin" class="btn primary" type="button" @click="openCreateSite">＋ 添加防护应用</button>
        </div>
      </div>

      <div v-if="filteredSites.length" class="sl-app-grid">
        <article v-for="s in filteredSites" :key="s.id" class="sl-app-card" :class="{ disabled: !s.enabled }">
          <div class="sl-app-head">
            <div class="sl-app-title">
              <span class="sl-dot" :class="s.enabled ? 'ok' : 'off'"></span>
              <b class="mono sl-app-domain">{{ s.domain }}</b>
              <span class="sl-ev-pill" :class="{ hot: (s.events_24h ?? 0) > 0 }">{{ '24h 攻击 ' + (s.events_24h ?? 0) }}</span>
            </div>
            <div v-if="isAdmin" class="sl-mode-seg" role="group" aria-label="防护模式">
              <button type="button" :class="{ on: s.mode === 'block', blk: s.mode === 'block' }" @click="setMode(s, 'block')">拦截</button>
              <button type="button" :class="{ on: s.mode === 'monitor', mon: s.mode === 'monitor' }" @click="setMode(s, 'monitor')">观察</button>
              <button type="button" :class="{ on: s.mode === 'off' }" @click="setMode(s, 'off')">关闭</button>
            </div>
            <span v-else class="mode" :class="s.mode">{{ modeName(s.mode) }}</span>
          </div>

          <div class="sl-route">
            <div class="sl-ep">
              <small>监听域名</small>
              <code class="mono">{{ s.domain }}</code>
            </div>
            <span class="sl-arrow" aria-hidden="true">──▶</span>
            <div class="sl-ep">
              <small>上游服务器</small>
              <code class="mono">{{ s.upstream }}</code>
            </div>
          </div>

          <div class="sl-policy-tags">
            <span class="sl-ptag" :class="s.mode">
              {{ s.mode === 'block' ? '语义与规则：阻断' : (s.mode === 'monitor' ? '语义与规则：仅记录' : '语义与规则：停用') }}
            </span>
            <span class="sl-ptag" :class="{ on: s.cc_enabled }">
              {{ s.cc_enabled ? ('CC 限流：' + s.cc_limit + ' 次/分') : 'CC 限流：关' }}
            </span>
            <span class="sl-ptag" :class="{ on: s.ddos_enabled }">
              {{ s.ddos_enabled ? ('DDoS 防护：' + s.ddos_rps + ' 次/秒') : 'DDoS 防护：关' }}
            </span>
          </div>

          <div class="sl-app-foot">
            <span class="dim small">{{ s.enabled ? '代理转发已启用' : '站点已停用' }}</span>
            <div class="sl-app-acts">
              <button class="btn sm" type="button" @click="filterSiteEvents(s)">攻击日志</button>
              <button v-if="isAdmin" class="btn sm" type="button" @click="openEditSite(s)">策略配置</button>
              <button v-if="isAdmin" class="btn sm danger-txt" type="button" @click="delSite(s)">删除</button>
            </div>
          </div>
        </article>
      </div>
      <div v-else class="sl-card sl-empty-lg">
        <b>{{ sites.length ? '没有匹配的防护应用' : '尚未接入任何防护应用' }}</b>
        <p class="dim">将域名流量代理至 WAF 网关（端口 8100），配置上游服务器后即可启用语义分析、规则拦截与频率限制。</p>
        <button v-if="isAdmin && !sites.length" class="btn primary" type="button" @click="openCreateSite">＋ 添加防护应用</button>
      </div>
    </template>

    <!-- ==================== 3. 攻击事件（统一筛选 + 右侧详情抽屉） ==================== -->
    <template v-if="tab === 'events'">
      <form class="sl-card sl-filter-card" @submit.prevent="loadEvents()">
        <select class="sl-inp" v-model="site" @change="loadEvents()" aria-label="防护应用筛选">
          <option value="">全部应用</option>
          <option v-for="x in sites" :key="x.id" :value="String(x.id)">{{ x.domain }}</option>
        </select>
        <select class="sl-inp" v-model="hours" @change="loadEvents()" aria-label="时间窗口筛选">
          <option value="">全部时间</option>
          <option value="24">近 24 小时</option>
          <option value="168">近 7 天</option>
        </select>
        <select v-model="evCat" class="sl-inp" @change="loadEvents()" aria-label="攻击分类筛选">
          <option value="">全部分类</option>
          <option value="basic">基础核心规则</option>
          <option value="advanced">高级启发式规则</option>
          <option value="ip_black">IP 黑名单</option>
          <option value="cc">CC 频率限制</option>
          <option value="ddos">DDoS 洪水防护</option>
        </select>
        <select v-model="evAction" class="sl-inp" @change="loadEvents()" aria-label="处置动作筛选">
          <option value="">全部动作</option>
          <option value="blocked">已拦截</option>
          <option value="logged">仅记录</option>
          <option value="cc_banned">限流封禁</option>
        </select>
        <input class="sl-inp sl-inp-ip mono" v-model.trim="ipDraft" maxlength="64" placeholder="攻击源 IP" aria-label="攻击源 IP" />
        <input class="sl-inp sl-inp-rule" v-model.trim="ruleDraft" maxlength="128" placeholder="规则名称" aria-label="规则名称" />
        <button class="btn primary" type="submit">查询</button>
        <button class="btn" type="button" @click="resetEventFilters">重置</button>
      </form>

      <p v-if="feedErr" class="err7" role="alert">{{ feedErr }}</p>

      <div class="sl-table-bar">
        <div class="sl-table-info">
          <b>{{ feedBusy ? '加载中…' : feedErr ? '查询失败' : ('共 ' + total + ' 条攻击记录') }}</b>
          <span class="dim small">点击任意行查看 HTTP 请求报文与命中载荷</span>
        </div>
        <div class="sl-pager">
          <button class="btn sm" type="button" :disabled="pageNo <= 1 || feedBusy" @click="loadEvents(pageNo - 1, true)">上一页</button>
          <span class="dim small">{{ '第 ' + pageNo + ' 页' }}</span>
          <button class="btn sm" type="button" :disabled="pageNo * 30 >= total || feedBusy || !!feedErr" @click="loadEvents(pageNo + 1, true)">下一页</button>
        </div>
      </div>

      <div class="scroll7 sl-table-wrap">
        <table class="tbl ev">
          <thead>
            <tr>
              <th>时间</th>
              <th>攻击源 IP</th>
              <th>防护应用</th>
              <th>请求路径</th>
              <th>攻击类型 / 规则</th>
              <th>危险分</th>
              <th>处置动作</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="e in events" :key="e.id" class="sl-click-row" :class="{ selected: selectedEvent?.id === e.id }" @click="openEventDrawer(e)">
              <td class="dim nowrap mono">{{ eventTime(e.ts) }}</td>
              <td class="mono nowrap">{{ e.client_ip }}</td>
              <td class="mono dim nowrap">{{ scopeName(e.site_id) }}</td>
              <td class="mono uri" :title="e.method + ' ' + e.uri">{{ e.method + ' ' + e.uri }}</td>
              <td>
                <div class="sl-rule-cell">
                  <span class="cat-tag" :class="e.rule_category || 'advanced'">{{ catName(e.rule_category || e.rule_type) }}</span>
                  <span class="sl-rule-name">{{ e.rule_name }}</span>
                </div>
              </td>
              <td class="mono">{{ e.score }}</td>
              <td><span class="sl-act-pill" :class="e.action">{{ actName(e.action) }}</span></td>
              <td class="nowrap">
                <button type="button" class="sl-link" @click.stop="openEventDrawer(e)">详情</button>
              </td>
            </tr>
            <tr v-if="!events.length && !feedErr && !feedBusy">
              <td colspan="8" class="dim empty">当前筛选条件下暂无攻击事件</td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>

    <!-- ==================== 4. 语义与规则（引擎矩阵 + 规则列表） ==================== -->
    <template v-if="tab === 'rules'">
      <div class="sl-vec-grid">
        <button v-for="v in vectorModules" :key="v.key" type="button" class="sl-vec-card"
          :class="{ on: vecFilter === v.key }" @click="vecFilter = vecFilter === v.key ? '' : v.key">
          <div class="sl-vec-head">
            <b>{{ v.label }}</b>
            <span class="sl-vec-badge" :class="v.status">{{ v.statusText }}</span>
          </div>
          <p class="dim small">{{ v.desc }}</p>
          <div class="sl-vec-foot">
            <span class="sl-vec-tier">{{ v.tier }}</span>
            <span class="mono small">{{ '启用 ' + v.enabled + ' / ' + v.total }}</span>
          </div>
        </button>
      </div>

      <div class="sl-toolbar">
        <div class="ws-seg" role="group" aria-label="规则范围切换">
          <button type="button" :class="{ on: ruleScope === 'all' }" :aria-pressed="ruleScope === 'all'" @click="ruleScope = 'all'">全部检测规则</button>
          <button type="button" :class="{ on: ruleScope === 'basic' }" :aria-pressed="ruleScope === 'basic'" @click="ruleScope = 'basic'">基础核心规则</button>
          <button type="button" :class="{ on: ruleScope === 'advanced' }" :aria-pressed="ruleScope === 'advanced'" @click="ruleScope = 'advanced'">高级启发式规则</button>
          <button type="button" :class="{ on: ruleScope === 'custom' }" :aria-pressed="ruleScope === 'custom'" @click="ruleScope = 'custom'">自定义 / AI 待审</button>
        </div>
        <div class="sl-toolbar-right">
          <input class="sl-search" v-model.trim="ruleKeyword" placeholder="搜索规则名称或匹配正则…" aria-label="搜索防护规则" />
          <button v-if="platform" class="btn" type="button" @click="initBuiltin">⇅ 同步内置规则库</button>
          <button v-if="isAdmin" class="btn primary" type="button" @click="openRuleModal('advanced')">＋ 新建自定义规则</button>
        </div>
      </div>

      <div class="scroll7 sl-table-wrap">
        <table class="tbl">
          <thead>
            <tr>
              <th>规则名称</th>
              <th>生效范围</th>
              <th>检测位置</th>
              <th>匹配特征</th>
              <th>危险分</th>
              <th>来源</th>
              <th>状态</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in filteredDetectionRules" :key="r.id" :class="{ off: !r.enabled, pending: r.created_by === 'ai' && !r.enabled }">
              <td>
                <b>{{ r.name }}</b>
                <span v-if="r.created_by === 'ai' && !r.enabled" class="ai-tag">AI 待审</span>
              </td>
              <td class="dim mono nowrap">{{ scopeName(r.site_id) }}</td>
              <td><span class="sl-target-pill">{{ targetName(r.target) }}</span></td>
              <td class="mono pat" :title="r.pattern">{{ r.pattern }}</td>
              <td class="mono">{{ r.score }}</td>
              <td class="dim nowrap">{{ sourceName(r) }}</td>
              <td><span class="sl-status-dot" :class="r.enabled ? 'ok' : 'off'">{{ r.enabled ? '启用' : '停用' }}</span></td>
              <td class="acts">
                <button type="button" class="sl-link" @click="toggleRule(r)" v-if="isAdmin && (platform || r.site_id)">{{ r.enabled ? '停用' : '启用' }}</button>
                <button type="button" class="sl-link danger" @click="delRule(r)" v-if="isAdmin && (platform || r.site_id) && !r.builtin">删除</button>
              </td>
            </tr>
            <tr v-if="!filteredDetectionRules.length">
              <td colspan="8" class="dim empty">
                {{ detectionRuleCount ? '当前筛选条件下没有匹配的规则' : '尚未同步内置规则库，可点击「同步内置规则库」一键初始化' }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>

    <!-- ==================== 5. 黑白名单（ACL 精准管控） ==================== -->
    <template v-if="tab === 'acl'">
      <div class="sl-priority">
        <span>匹配优先级：</span>
        <b class="ok">IP 白名单（直接放行）</b>
        <span class="dim">❯</span>
        <b class="blk">IP 黑名单（直接 403）</b>
        <span class="dim">❯</span>
        <b>频率限制（429）</b>
        <span class="dim">❯</span>
        <span>语义与特征规则（累计 ≥10 分阻断）</span>
      </div>

      <div class="sl-toolbar">
        <div class="ws-seg" role="group" aria-label="黑白名单切换">
          <button type="button" :class="{ on: aclKind === 'ip_black' }" :aria-pressed="aclKind === 'ip_black'" @click="aclKind = 'ip_black'">
            {{ 'IP 黑名单 ' + (cntOf.ip_black ?? 0) }}
          </button>
          <button type="button" :class="{ on: aclKind === 'ip_white' }" :aria-pressed="aclKind === 'ip_white'" @click="aclKind = 'ip_white'">
            {{ 'IP 白名单 ' + (cntOf.ip_white ?? 0) }}
          </button>
        </div>
        <div class="sl-toolbar-right">
          <button v-if="isAdmin" class="btn primary" type="button" @click="openRuleModal(aclKind)">
            {{ aclKind === 'ip_black' ? '＋ 添加 IP 黑名单' : '＋ 添加 IP 白名单' }}
          </button>
        </div>
      </div>

      <div class="cat-desc">
        <template v-if="aclKind === 'ip_black'">
          命中 IP 黑名单直接返回 403。支持单 IP、CIDR 网段及端口限定（如 <code>198.51.100.10:443</code> 仅拦截该 IP 的 HTTPS 请求）。
        </template>
        <template v-else>
          命中 IP 白名单跳过全部检测直接放行（适用于办公网出口、健康拨测及误封紧急放行）。同样支持单 IP、CIDR 与端口限定。
        </template>
      </div>

      <div class="scroll7 sl-table-wrap">
        <table class="tbl">
          <thead>
            <tr>
              <th>名称</th>
              <th>生效范围</th>
              <th>IP / CIDR[:端口]</th>
              <th>来源</th>
              <th>状态</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in aclRules" :key="r.id" :class="{ off: !r.enabled }">
              <td><b>{{ r.name }}</b></td>
              <td class="dim mono nowrap">{{ scopeName(r.site_id) }}</td>
              <td class="mono pat">{{ r.pattern }}</td>
              <td class="dim nowrap">{{ sourceName(r) }}</td>
              <td><span class="sl-status-dot" :class="r.enabled ? 'ok' : 'off'">{{ r.enabled ? '启用' : '停用' }}</span></td>
              <td class="acts">
                <button type="button" class="sl-link" @click="toggleRule(r)" v-if="isAdmin && (platform || r.site_id)">{{ r.enabled ? '停用' : '启用' }}</button>
                <button type="button" class="sl-link danger" @click="delRule(r)" v-if="isAdmin && (platform || r.site_id)">删除</button>
              </td>
            </tr>
            <tr v-if="!aclRules.length">
              <td colspan="6" class="dim empty">
                {{ aclKind === 'ip_black' ? '暂无 IP 黑名单规则' : '暂无 IP 白名单规则' }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>

    <!-- ==================== 6. 频率限制（CC / L7 DDoS） ==================== -->
    <template v-if="tab === 'rate'">
      <div class="sl-toolbar">
        <div class="ws-seg" role="group" aria-label="频率限制类型">
          <button type="button" :class="{ on: rateKind === 'cc' }" :aria-pressed="rateKind === 'cc'" @click="switchRateKind('cc')">高频 CC 防护（按分钟）</button>
          <button type="button" :class="{ on: rateKind === 'ddos' }" :aria-pressed="rateKind === 'ddos'" @click="switchRateKind('ddos')">L7 DDoS 突刺防护（按秒）</button>
        </div>
      </div>

      <div class="cat-desc">
        <template v-if="rateKind === 'cc'">
          限制单 IP <b>每分钟</b>请求次数（针对慢速持续刷接口、撞库与爬虫）。超限后封禁该 IP 并返回 429。
        </template>
        <template v-else>
          限制单 IP <b>每秒</b>突发请求数（针对 L7 应用层洪水突刺）。注：L3/L4 流量型 DDoS 需由云厂商或上游防火墙清洗。
        </template>
      </div>

      <div class="scroll7 sl-table-wrap">
        <table class="tbl">
          <thead>
            <tr>
              <th>防护应用</th>
              <th>启用</th>
              <th>{{ rateKind === 'cc' ? '频率上限（次/分钟）' : '频率上限（次/秒）' }}</th>
              <th>封禁时长（秒）</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="s in sites" :key="s.id">
              <td class="mono"><b>{{ s.domain }}</b></td>
              <template v-if="rateKind === 'cc'">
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
            <tr v-if="!sites.length">
              <td colspan="4" class="dim empty">暂无防护应用，请先在「防护应用」添加</td>
            </tr>
          </tbody>
        </table>
      </div>

      <h3 class="sec">{{ rateKind === 'cc' ? '近期 CC 限流封禁事件' : '近期 DDoS 洪水封禁事件' }}</h3>
      <div class="scroll7 sl-table-wrap">
        <table class="tbl ev">
          <thead><tr><th>时间</th><th>攻击源 IP</th><th>请求路径</th><th>触发规则</th></tr></thead>
          <tbody>
            <tr v-for="e in rateEvents" :key="e.id" class="sl-click-row" @click="openEventDrawer(e)">
              <td class="dim nowrap mono">{{ eventTime(e.ts) }}</td>
              <td class="mono">{{ e.client_ip }}</td>
              <td class="mono uri">{{ e.method + ' ' + e.uri }}</td>
              <td><span class="sl-act-pill cc_banned">{{ e.rule_name }}</span></td>
            </tr>
            <tr v-if="!rateEvents.length">
              <td colspan="4" class="dim empty">暂无封禁事件</td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>

    <!-- ==================== 7. 网关节点（OpenResty 数据面，平台管理员） ==================== -->
    <template v-if="tab === 'dataplane' && platform">
      <div class="cat-desc">
        <b>OpenResty 数据面</b>：将 WAF 部署为独立反向代理网关，每 10 秒自动拉取站点与规则快照，命中事件每 5 秒批量回传。控制面不可达时按最后快照继续防护，不影响业务连续性。
      </div>
      <div class="dp-steps">
        <div class="dp-step">
          <b>1. 下载部署包</b>
          <p class="dim">包含 nginx.conf、Lua 检测引擎与 Docker Compose 编排，Token 已预注入。</p>
          <button class="btn primary" v-if="isAdmin" type="button" @click="downloadBundle">下载部署包 (.tar.gz)</button>
        </div>
        <div class="dp-step">
          <b>2. 目标机启动</b>
          <p class="dim mono dp-cmd">tar xzf aibotops_waf_dataplane_*.tar.gz<br />cd aibotops-waf-dataplane &amp;&amp; docker compose up -d --build<br />curl http://127.0.0.1:8180/waf_health</p>
        </div>
        <div class="dp-step">
          <b>3. 接入站点流量</b>
          <p class="dim">在「防护应用」添加域名与上游地址，将 DNS / LB 指向网关 IP:8180，建议先观察模式再切换拦截。</p>
        </div>
      </div>

      <h3 class="sec">数据面节点
        <span class="dim cnt">{{ '下发规则 ' + (dpInfo.enabled_rules ?? '-') + ' · 站点 ' + (dpInfo.enabled_sites ?? '-') }}</span>
        <button class="btn sm" v-if="isAdmin" type="button" @click="rotateToken">轮换 Token</button>
      </h3>
      <div class="scroll7 sl-table-wrap">
        <table class="tbl">
          <thead><tr><th>节点</th><th>来源 IP</th><th>最后心跳</th><th>状态</th></tr></thead>
          <tbody>
            <tr v-for="n in dpInfo.nodes" :key="n.node">
              <td class="mono">{{ n.node }}</td>
              <td class="mono dim">{{ n.ip }}</td>
              <td class="dim mono">{{ n.last_seen }}</td>
              <td><span class="sl-status-dot" :class="n.online ? 'ok' : 'off'">{{ n.online ? '在线' : '离线' }}</span></td>
            </tr>
            <tr v-if="!(dpInfo.nodes || []).length">
              <td colspan="4" class="dim empty">尚无数据面节点接入</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="dim small" style="margin-top:10px">
        <span>当前 Token（脱敏）：</span>
        <span class="mono">{{ dpInfo.token || '…' }}</span>
      </div>
    </template>

    <!-- ==================== 右侧攻击事件取证抽屉（SafeLine Drawer） ==================== -->
    <div v-if="selectedEvent" class="sl-drawer-mask" @click.self="selectedEvent = null">
      <aside class="sl-drawer" role="dialog" aria-modal="true" aria-label="攻击事件详情">
        <div class="sl-drawer-head">
          <div class="sl-drawer-title">
            <span class="sl-act-pill" :class="selectedEvent.action">{{ actName(selectedEvent.action) }}</span>
            <span class="sl-score-pill mono">{{ '危险分 ' + selectedEvent.score }}</span>
            <span class="dim mono small">{{ '#' + selectedEvent.id }}</span>
          </div>
          <button type="button" class="sl-drawer-x" aria-label="关闭详情抽屉" @click="selectedEvent = null">×</button>
        </div>

        <div class="sl-drawer-body">
          <div class="sl-meta-card">
            <div class="sl-meta-route">
              <div>
                <small class="dim">攻击源 IP</small>
                <div class="mono sl-meta-val">{{ selectedEvent.client_ip }}</div>
              </div>
              <span class="sl-arrow">──▶</span>
              <div>
                <small class="dim">目标应用</small>
                <div class="mono sl-meta-val">{{ scopeName(selectedEvent.site_id) }}</div>
              </div>
            </div>
            <div class="sl-meta-grid">
              <div><small class="dim">发生时间</small><div class="mono">{{ eventTime(selectedEvent.ts) }}</div></div>
              <div><small class="dim">命中规则</small><div><b>{{ selectedEvent.rule_name }}</b></div></div>
              <div><small class="dim">攻击分类</small><div><span class="cat-tag" :class="selectedEvent.rule_category || 'advanced'">{{ catName(selectedEvent.rule_category || selectedEvent.rule_type) }}</span></div></div>
              <div><small class="dim">检测类型</small><div class="mono">{{ selectedEvent.rule_type || '—' }}</div></div>
            </div>
          </div>

          <section class="sl-drawer-sec">
            <h4>命中攻击载荷</h4>
            <div class="sl-payload mono">{{ selectedEvent.matched || '基于访问频率或 IP 名单触发，无正则特征片段' }}</div>
          </section>

          <section class="sl-drawer-sec">
            <h4>HTTP 请求报文还原</h4>
            <pre class="sl-packet mono">{{ reconstructedPacket }}</pre>
          </section>
        </div>

        <div class="sl-drawer-foot">
          <button type="button" class="btn" @click="filterFromDrawer">筛选此 IP 全部攻击</button>
          <template v-if="isAdmin">
            <button type="button" class="btn" @click="quickAcl(selectedEvent.client_ip, 'ip_white', selectedEvent.site_id || 0)">加入白名单放行</button>
            <button type="button" class="btn danger-solid" @click="quickAcl(selectedEvent.client_ip, 'ip_black', selectedEvent.site_id || 0)">一键加入黑名单</button>
          </template>
        </div>
      </aside>
    </div>

    <!-- ==================== 添加 / 编辑防护应用弹窗 ==================== -->
    <div class="mask" v-if="showSite" @click.self="showSite = false">
      <div class="dlg">
        <h3>{{ editingSiteId === null ? '添加防护应用' : '编辑防护应用' }}</h3>
        <label>防护域名（匹配请求 Host 头）<input v-model.trim="siteForm.domain" placeholder="www.example.com" /></label>
        <label>上游服务器地址（回源）<input v-model.trim="siteForm.upstream" placeholder="http://127.0.0.1:8080" /></label>
        <label>防护模式
          <select v-model="siteForm.mode">
            <option value="monitor">观察模式（只记录不拦截，上线初期推荐）</option>
            <option value="block">拦截模式（命中高危规则返回 403）</option>
            <option value="off">关闭防护（仅转发）</option>
          </select>
        </label>
        <label class="chk-line">
          <input type="checkbox" v-model="siteForm.enabled" />
          <span>启用站点代理转发</span>
        </label>
        <div class="rate-block">
          <label class="row2">
            <span>CC 限流 <input type="checkbox" v-model="siteForm.cc_enabled" /></span>
            <span>每分钟 <input type="number" v-model.number="siteForm.cc_limit" class="num" /> 次</span>
            <span>封 <input type="number" v-model.number="siteForm.cc_ban_seconds" class="num" /> 秒</span>
          </label>
          <label class="row2">
            <span>DDoS 防护 <input type="checkbox" v-model="siteForm.ddos_enabled" /></span>
            <span>每秒 <input type="number" v-model.number="siteForm.ddos_rps" class="num" /> 次</span>
            <span>封 <input type="number" v-model.number="siteForm.ddos_ban_seconds" class="num" /> 秒</span>
          </label>
        </div>
        <div class="dlg-act">
          <button class="btn" type="button" @click="showSite = false">取消</button>
          <button class="btn primary" type="button" @click="saveSite">保存配置</button>
        </div>
      </div>
    </div>

    <!-- ==================== 添加规则 / 黑白名单弹窗 ==================== -->
    <div class="mask" v-if="showRule" @click.self="showRule = false">
      <div class="dlg">
        <h3>{{ ruleModalTitle }}</h3>
        <label>生效范围
          <select v-model="ruleSite">
            <option :value="null" disabled>请选择防护应用</option>
            <option v-for="x in sites" :key="x.id" :value="x.id">{{ x.domain }}</option>
            <option v-if="platform" :value="0">全局 · 全部应用</option>
          </select>
        </label>
        <template v-if="ruleForm.category === 'ip_black' || ruleForm.category === 'ip_white'">
          <label>规则名称<input v-model.trim="ruleForm.name" :placeholder="ruleForm.category === 'ip_black' ? '如：封禁恶意扫描网段' : '如：办公网出口放行'" /></label>
          <label>IP / 网段（可选端口限定）
            <input v-model.trim="ruleForm.pattern" class="mono" placeholder="198.51.100.10 / 203.0.113.0/24 / 198.51.100.10:443" />
            <em class="dim">带端口表示仅对该端口生效；不带端口表示全部端口生效。</em>
          </label>
        </template>
        <template v-else>
          <label>规则分类
            <select v-model="ruleForm.category">
              <option value="basic">基础核心规则</option>
              <option value="advanced">高级启发式规则</option>
            </select>
          </label>
          <label>规则名称<input v-model.trim="ruleForm.name" placeholder="如：拦截自定义敏感参数注入" /></label>
          <label>匹配内容（正则表达式）<input v-model="ruleForm.pattern" class="mono" placeholder="正则表达式" /></label>
          <label>检测位置
            <select v-model="ruleForm.target">
              <option value="auto">自动（URI + 参数 + UA + Body）</option>
              <option value="uri">仅 URI</option>
              <option value="args">仅查询参数</option>
              <option value="body">仅请求体</option>
              <option value="headers">仅请求头</option>
              <option value="ua">仅 User-Agent</option>
            </select>
          </label>
          <label class="row2">
            <span>危险分（单请求累计 ≥10 拦截）<input type="number" v-model.number="ruleForm.score" class="num" /></span>
          </label>
        </template>
        <div class="dlg-act">
          <button class="btn" type="button" @click="showRule = false">取消</button>
          <button class="btn primary" type="button" @click="saveRule">保存并启用</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import { featEnabled } from '../features'
import { sectionEnabled } from '../commercial'
function goSiteOps() {
  window.dispatchEvent(new CustomEvent('aibotops-nav', { detail: 'site_ops' }))
}
import { usePagePolling } from '../usePagePolling'
import { api, API_BASE } from '../api'
import { auth, isPlatformAdmin } from '../auth'

const isAdmin = computed(() => auth.user?.is_admin)
const platform = computed(() => isPlatformAdmin())

const tab = ref('overview')
const sites = ref<any[]>([])
const allRules = ref<any[]>([])
const events = ref<any[]>([])
const recent24hEvents = ref<any[]>([])
const rateEvents = ref<any[]>([])
const stats = ref<any>({})
const cntOf = ref<Record<string, number>>({})
const pageErr = ref('')
const feedErr = ref('')
const feedBusy = ref(false)
const pageNo = ref(1)
const total = ref(0)
const anchor = ref(0)

// 筛选状态
const siteModeFilter = ref('all')
const siteKeyword = ref('')
const evAction = ref('')
const evCat = ref('')
const ipDraft = ref('')
const ruleDraft = ref('')
const site = ref('')
const hours = ref('')
const vecFilter = ref('')
const ruleScope = ref('all')
const ruleKeyword = ref('')
const aclKind = ref<'ip_black' | 'ip_white'>('ip_black')
const rateKind = ref<'cc' | 'ddos'>('cc')

// 抽屉与弹窗
const selectedEvent = ref<any | null>(null)
const showSite = ref(false)
const editingSiteId = ref<number | null>(null)
const showRule = ref(false)
const ruleSite = ref<number | null>(null)

const blankSite = () => ({
  domain: '', upstream: '', mode: 'monitor', enabled: true,
  cc_enabled: true, cc_limit: 120, cc_ban_seconds: 600,
  ddos_enabled: true, ddos_rps: 15, ddos_ban_seconds: 300,
})
const siteForm = ref<any>(blankSite())
const ruleForm = ref<any>({ name: '', rule_type: 'regex', pattern: '', target: 'auto', score: 10, category: 'advanced' })

const RULE_CATS = ['basic', 'advanced', 'ip_black', 'ip_white']
const enabledSitesCount = computed(() => sites.value.filter(s => s.enabled).length)
const blockModeSitesCount = computed(() => sites.value.filter(s => s.mode === 'block').length)
const monitorModeSitesCount = computed(() => sites.value.filter(s => s.mode === 'monitor').length)
const offModeSitesCount = computed(() => sites.value.filter(s => s.mode === 'off').length)
const detectionRuleCount = computed(() => (cntOf.value.basic ?? 0) + (cntOf.value.advanced ?? 0))
const aclRuleCount = computed(() => (cntOf.value.ip_black ?? 0) + (cntOf.value.ip_white ?? 0))
const enabledAllRulesCount = computed(() => allRules.value.filter(r => r.enabled).length)

const mainTabs = computed(() => [
  { key: 'overview', label: '数据统计' },
  { key: 'sites', label: '防护应用', cnt: sites.value.length },
  { key: 'events', label: '攻击事件', cnt: stats.value.total_24h || undefined, alert: (stats.value.total_24h ?? 0) > 0 },
  { key: 'rules', label: '语义与规则', cnt: detectionRuleCount.value },
  { key: 'acl', label: '黑白名单', cnt: aclRuleCount.value },
  { key: 'rate', label: '频率限制' },
  { key: 'dataplane', label: '网关节点' },
].filter(t => platform.value || t.key !== 'dataplane') as any[])

const blockRatePct = computed(() => {
  const t = Number(stats.value.total_24h || 0)
  if (!t) return 100
  const b = Number(stats.value.blocked_24h || 0)
  return Math.min(100, Math.max(0, Math.round((b / t) * 1000) / 10))
})
const blockRateText = computed(() => blockRatePct.value + '%')
const logged24h = computed(() => Math.max(0, Number(stats.value.total_24h || 0) - Number(stats.value.blocked_24h || 0)))

function normalizeList(res: any): any[] {
  if (Array.isArray(res)) return res
  if (res && Array.isArray(res.items)) return res.items
  return []
}

function parseTs(s: string) {
  if (!s) return null
  const iso = /Z$|[+-]\d\d:\d\d$/.test(s) ? s : s + 'Z'
  const d = new Date(iso)
  return isNaN(d.getTime()) ? null : d
}

// ---- 24 小时 SVG 堆叠趋势图 ----
const hourlyBuckets = computed(() => {
  const now = new Date()
  const endHour = new Date(now.getFullYear(), now.getMonth(), now.getDate(), now.getHours(), 0, 0, 0).getTime()
  const buckets = Array.from({ length: 24 }, (_, idx) => {
    const t = endHour - (23 - idx) * 3600_000
    const d = new Date(t)
    const hh = String(d.getHours()).padStart(2, '0') + ':00'
    return { key: t, label: hh, blocked: 0, logged: 0 }
  })
  for (const e of recent24hEvents.value) {
    const d = parseTs(e.ts)
    if (!d) continue
    const hTime = new Date(d.getFullYear(), d.getMonth(), d.getDate(), d.getHours(), 0, 0, 0).getTime()
    const idx = Math.round((hTime - (endHour - 23 * 3600_000)) / 3600_000)
    if (idx < 0 || idx > 23) continue
    if (e.action === 'logged' || e.action === 'log') buckets[idx].logged += 1
    else buckets[idx].blocked += 1
  }
  return buckets
})
const recentTotal24h = computed(() => hourlyBuckets.value.reduce((s, b) => s + b.blocked + b.logged, 0))
const chartMax = computed(() => {
  const m = Math.max(...hourlyBuckets.value.map(b => b.blocked + b.logged), 0)
  return m <= 4 ? 4 : Math.ceil(m / 4) * 4
})
const chartGrid = computed(() => {
  const max = chartMax.value
  return [0, 0.25, 0.5, 0.75, 1].map(f => ({
    y: Math.round(146 - f * 124),
    label: String(Math.round(max * f)),
  }))
})
const barX = (idx: number) => 42 + idx * 22.8
const barH = (val: number) => (val <= 0 ? 0 : Math.max(3, Math.round((val / chartMax.value) * 124)))

// ---- 攻击向量分类与分布 ----
const VECTOR_DEFS = [
  { key: 'sqli', label: 'SQL 注入', color: '#dc2626', match: (r: string) => /^SQLi-/i.test(r) },
  { key: 'xss', label: 'XSS 跨站脚本', color: '#ea580c', match: (r: string) => /^XSS-/i.test(r) },
  { key: 'cmd', label: '命令执行 / RCE', color: '#7c3aed', match: (r: string) => /^CMD-/i.test(r) },
  { key: 'lfi', label: '路径遍历与敏感文件', color: '#2563eb', match: (r: string) => /^(LFI|Path)-/i.test(r) },
  { key: 'adv', label: '高阶漏洞利用', color: '#0891b2', match: (r: string) => /^Adv-/i.test(r) },
  { key: 'rate_acl', label: '扫描器与频率/黑名单', color: '#d97706', match: () => true },
]
function classifyRuleName(name: string, cat = '') {
  if (cat === 'cc' || cat === 'ddos' || cat === 'ip_black') return 'rate_acl'
  for (const d of VECTOR_DEFS) {
    if (d.match(name || '')) return d.key
  }
  return 'rate_acl'
}
const attackDistribution = computed(() => {
  const counts: Record<string, number> = { sqli: 0, xss: 0, cmd: 0, lfi: 0, adv: 0, rate_acl: 0 }
  if (recent24hEvents.value.length) {
    for (const e of recent24hEvents.value) {
      counts[classifyRuleName(e.rule_name || '', e.rule_category || '')] += 1
    }
  } else {
    for (const r of (stats.value.top_rules || [])) {
      counts[classifyRuleName(r.rule || '')] += Number(r.count || 0)
    }
  }
  const sum = Object.values(counts).reduce((a, b) => a + b, 0)
  return VECTOR_DEFS.map(d => ({
    key: d.key,
    label: d.label,
    color: d.color,
    count: counts[d.key],
    pct: sum ? Math.round((counts[d.key] / sum) * 100) : 0,
  }))
})
const distTotal = computed(() => attackDistribution.value.reduce((s, d) => s + d.count, 0))

const topIpWidth = (cnt: number) => {
  const max = Math.max(...(stats.value.top_ips || []).map((x: any) => Number(x.count || 0)), 1)
  return Math.max(8, Math.round((cnt / max) * 100))
}
const latestEvents = computed(() => recent24hEvents.value.slice(0, 6))

// ---- 防护应用过滤 ----
const filteredSites = computed(() => {
  const kw = siteKeyword.value.toLowerCase()
  return sites.value.filter(s => {
    if (siteModeFilter.value !== 'all' && s.mode !== siteModeFilter.value) return false
    if (kw && !String(s.domain).toLowerCase().includes(kw) && !String(s.upstream).toLowerCase().includes(kw)) return false
    return true
  })
})

// ---- 语义与规则引擎矩阵 ----
const VEC_CARDS = [
  { key: 'sqli', label: 'SQL 注入防护', desc: '覆盖联合查询、盲注、延时注入与敏感表探测。', tier: '高置信核心', match: (r: any) => /^SQLi-/i.test(r.name) },
  { key: 'xss', label: 'XSS 跨站脚本', desc: '拦截脚本标签、事件属性、伪协议及内嵌恶意载荷。', tier: '高置信核心', match: (r: any) => /^XSS-/i.test(r.name) },
  { key: 'cmd', label: '命令与代码执行', desc: '识别管道注入、反弹 Shell、系统文件读取与代码执行。', tier: '高置信核心', match: (r: any) => /^CMD-/i.test(r.name) },
  { key: 'lfi', label: '路径遍历与敏感文件', desc: '防护目录穿越、伪协议包含、.env/.git 与后台探测。', tier: '核心防护', match: (r: any) => /^(LFI|Path)-/i.test(r.name) },
  { key: 'scanner', label: '恶意扫描器与爬虫', desc: '识别 sqlmap、nikto、dirbuster 等自动化扫描特征。', tier: '特征识别', match: (r: any) => /^UA-/i.test(r.name) },
  { key: 'adv', label: '高阶漏洞与反序列化', desc: '覆盖 Log4Shell、SSRF、XXE、SSTI 与反序列化魔数。', tier: '启发式评分', match: (r: any) => /^Adv-/i.test(r.name) || (r.category === 'advanced' && !/^(UA|Path)-/i.test(r.name)) },
]
const detectionRules = computed(() => allRules.value.filter(r => r.category === 'basic' || r.category === 'advanced'))
const vectorModules = computed(() => VEC_CARDS.map(c => {
  const rows = detectionRules.value.filter(c.match)
  const en = rows.filter(r => r.enabled).length
  const status = !rows.length ? 'none' : (en === rows.length ? 'ok' : (en > 0 ? 'warn' : 'off'))
  const statusText = !rows.length ? '未初始化' : (en === rows.length ? '已启用' : (en > 0 ? '部分启用' : '已停用'))
  return { ...c, total: rows.length, enabled: en, status, statusText }
}))
const filteredDetectionRules = computed(() => {
  const kw = ruleKeyword.value.toLowerCase()
  const vc = VEC_CARDS.find(c => c.key === vecFilter.value)
  return detectionRules.value.filter(r => {
    if (vc && !vc.match(r)) return false
    if (ruleScope.value === 'basic' && r.category !== 'basic') return false
    if (ruleScope.value === 'advanced' && r.category !== 'advanced') return false
    if (ruleScope.value === 'custom' && r.builtin && r.created_by !== 'ai') return false
    if (kw && !String(r.name).toLowerCase().includes(kw) && !String(r.pattern).toLowerCase().includes(kw)) return false
    return true
  })
})
const aclRules = computed(() => allRules.value.filter(r => r.category === aclKind.value))
const ruleModalTitle = computed(() => {
  if (ruleForm.value.category === 'ip_black') return '添加 IP 黑名单'
  if (ruleForm.value.category === 'ip_white') return '添加 IP 白名单'
  return '新建自定义防护规则'
})

// ---- 报文还原（抽屉） ----
const reconstructedPacket = computed(() => {
  const e = selectedEvent.value
  if (!e) return ''
  const host = scopeName(e.site_id)
  return [
    `${e.method || 'GET'} ${e.uri || '/'} HTTP/1.1`,
    `Host: ${host === '全局' ? 'unknown-host' : host}`,
    `X-Real-IP: ${e.client_ip || '-'}`,
    `User-Agent: ${e.ua || '-'}`,
    `Accept: */*`,
    `Connection: close`,
  ].join('\n')
})

// ---- 显示名称映射 ----
const scopeName = (id: number) => id ? (sites.value.find((x: any) => x.id === id)?.domain || ('站点 #' + id)) : '全局'
const modeName = (m: string) => ({ off: '已关闭', monitor: '观察模式', block: '拦截模式' } as any)[m] || m
const actName = (a: string) => ({ block: '已拦截', blocked: '已拦截', log: '仅记录', logged: '仅记录', cc_banned: '限流封禁' } as any)[a] || a
const catName = (c: string) => ({ basic: '基础核心', advanced: '高级启发式', ip_black: '黑名单', ip_white: '白名单', cc: 'CC 限流', ddos: 'DDoS 防护', regex: '正则特征', ua_block: 'UA 识别', ua: 'UA 识别' } as any)[c] || c
const targetName = (t: string) => ({ auto: '全局自动', uri: 'URI 路径', args: '查询参数', body: '请求体', headers: '请求头', ua: 'User-Agent', ip: '来源 IP' } as any)[t] || t
const sourceName = (r: any) => r.builtin ? '内置引擎' : (r.created_by === 'ai' ? 'AI 生成' : '自定义')
const eventTime = (s: string) => {
  const d = parseTs(s)
  return d ? d.toLocaleString('zh-CN', { hour12: false, month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit' }) : '—'
}
const shortTime = (s: string) => {
  const d = parseTs(s)
  return d ? d.toLocaleTimeString('zh-CN', { hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit' }) : '—'
}

// ---- 数据加载与交互 ----
let requestSeq = 0
let feedQuery = ''

async function loadCounts() {
  const all = normalizeList(await api.get('/api/waf/rules'))
  allRules.value = all
  const counts: Record<string, number> = {}
  for (const c of RULE_CATS) counts[c] = all.filter(r => r.category === c).length
  cntOf.value = counts
}

async function loadEvents(to = 1, keep = false) {
  const seq = ++requestSeq
  if (!keep) {
    const q = new URLSearchParams({
      category: evCat.value, action: evAction.value,
      client_ip: ipDraft.value, rule: ruleDraft.value, hours: hours.value || '0',
    })
    if (site.value) q.set('site_id', site.value)
    feedQuery = q.toString()
    anchor.value = 0; events.value = []; total.value = 0; pageNo.value = 1
  }
  feedBusy.value = true; feedErr.value = ''
  try {
    const r = await api.get('/api/waf/events?' + feedQuery + '&page=' + to + '&limit=30&anchor=' + (to > 1 ? anchor.value : 0))
    if (seq !== requestSeq) return
    if (Array.isArray(r)) {
      events.value = r; total.value = r.length; pageNo.value = 1; anchor.value = 0
    } else {
      pageNo.value = r.page || 1; anchor.value = r.anchor || 0
      events.value = Array.isArray(r.items) ? r.items : []
      total.value = r.total ?? events.value.length
    }
  } catch (e: any) {
    if (seq === requestSeq) { feedErr.value = e.message || '事件读取失败'; events.value = [] }
  } finally {
    if (seq === requestSeq) feedBusy.value = false
  }
}

async function loadRateEvents() {
  const cat = rateKind.value
  const res = await api.get('/api/waf/events?limit=100&action=cc_banned&category=' + cat)
  if (rateKind.value === cat) rateEvents.value = normalizeList(res)
}

const dpInfo = ref<any>({ nodes: [] })
async function loadDpInfo() {
  if (!featEnabled('waf_dataplane')) return
  try { dpInfo.value = await api.get('/api/waf/dataplane/info') } catch { dpInfo.value = { nodes: [] } }
}

async function loadAll() {
  try {
    const [stRes, siRes] = await Promise.all([
      api.get('/api/waf/stats'),
      api.get('/api/waf/sites'),
    ])
    stats.value = stRes || {}
    sites.value = normalizeList(siRes)
    await loadCounts()
    try {
      recent24hEvents.value = normalizeList(await api.get('/api/waf/events?hours=24&limit=200'))
    } catch { /* 保持已有缓存 */ }
    pageErr.value = ''
    if (tab.value === 'events' && !feedBusy.value) await loadEvents(pageNo.value, !!feedQuery)
    if (tab.value === 'rate') await loadRateEvents()
    if (tab.value === 'dataplane') await loadDpInfo()
  } catch (e: any) {
    pageErr.value = '数据刷新失败，部分内容可能过期。' + (e.message || '')
  }
}

function switchMainTab(k: string) {
  tab.value = k
  if (k === 'events' && !events.value.length) loadEvents()
  if (k === 'rate') loadRateEvents()
  if (k === 'dataplane') loadDpInfo()
}
function switchRateKind(k: 'cc' | 'ddos') {
  rateKind.value = k
  loadRateEvents()
}
function openEventDrawer(e: any) { selectedEvent.value = e }
function filterIp(ip: string) {
  ipDraft.value = ip; ruleDraft.value = ''; evCat.value = ''; evAction.value = ''; hours.value = ''; site.value = ''
  tab.value = 'events'
  loadEvents()
}
function filterSiteEvents(s: any) {
  site.value = String(s.id); ipDraft.value = ''; ruleDraft.value = ''; evCat.value = ''; evAction.value = ''; hours.value = '24'
  tab.value = 'events'
  loadEvents()
}
function resetEventFilters() {
  ipDraft.value = ''; ruleDraft.value = ''; evCat.value = ''; evAction.value = ''; hours.value = ''; site.value = ''
  loadEvents()
}
function filterFromDrawer() {
  if (!selectedEvent.value) return
  const ip = selectedEvent.value.client_ip
  selectedEvent.value = null
  filterIp(ip)
}

function openCreateSite() {
  editingSiteId.value = null
  siteForm.value = blankSite()
  showSite.value = true
}
function openEditSite(s: any) {
  editingSiteId.value = s.id
  siteForm.value = {
    domain: s.domain, upstream: s.upstream, mode: s.mode, enabled: !!s.enabled,
    cc_enabled: !!s.cc_enabled, cc_limit: s.cc_limit, cc_ban_seconds: s.cc_ban_seconds,
    ddos_enabled: !!s.ddos_enabled, ddos_rps: s.ddos_rps, ddos_ban_seconds: s.ddos_ban_seconds,
  }
  showSite.value = true
}
async function saveSite() {
  if (!siteForm.value.domain || !siteForm.value.upstream) return alert('域名和回源地址必填')
  try {
    if (editingSiteId.value === null) await api.post('/api/waf/sites', siteForm.value)
    else await api.put(`/api/waf/sites/${editingSiteId.value}`, siteForm.value)
    showSite.value = false
    editingSiteId.value = null
    await loadAll()
  } catch (e: any) { alert(e.message || '保存失败') }
}
function _sitePayload(s: any, override: any = {}) {
  return {
    domain: s.domain, upstream: s.upstream, mode: s.mode,
    cc_enabled: s.cc_enabled, cc_limit: s.cc_limit, cc_ban_seconds: s.cc_ban_seconds,
    ddos_enabled: s.ddos_enabled, ddos_rps: s.ddos_rps, ddos_ban_seconds: s.ddos_ban_seconds,
    enabled: s.enabled, ...override,
  }
}
async function saveRate(s: any, field: string, value: any) {
  try {
    await api.put(`/api/waf/sites/${s.id}`, _sitePayload(s, { [field]: value }))
    await loadAll()
  } catch (e: any) { alert(e.message || '保存失败') }
}
async function setMode(s: any, mode: string) {
  if (s.mode === mode) return
  try {
    await api.put(`/api/waf/sites/${s.id}`, _sitePayload(s, { mode }))
    await loadAll()
  } catch (e: any) { alert(e.message || '切换失败') }
}
async function delSite(s: any) {
  if (!confirm(`删除防护应用 ${s.domain}？`)) return
  await api.del(`/api/waf/sites/${s.id}`)
  await loadAll()
}

function openRuleModal(cat: string) {
  ruleForm.value = (cat === 'ip_black' || cat === 'ip_white')
    ? { name: '', rule_type: cat, pattern: '', target: 'ip', score: 100, category: cat }
    : { name: '', rule_type: 'regex', pattern: '', target: 'auto', score: 10, category: cat }
  ruleSite.value = platform.value ? 0 : (sites.value[0]?.id ?? null)
  showRule.value = true
}
function quickAcl(ip: string, cat: 'ip_black' | 'ip_white', siteId: number) {
  ruleForm.value = {
    name: (cat === 'ip_black' ? '封禁来源 ' : '放行来源 ') + ip,
    rule_type: cat, pattern: ip, target: 'ip', score: 100, category: cat,
  }
  ruleSite.value = platform.value ? siteId : (siteId || sites.value[0]?.id || null)
  showRule.value = true
}
async function saveRule() {
  const f = ruleForm.value
  if (!f.name || !f.pattern) return alert('名称和匹配内容必填')
  if (ruleSite.value === null) return alert('请选择生效范围')
  if (!confirm('确认在「' + scopeName(ruleSite.value) + '」启用此规则？')) return
  try {
    await api.post('/api/waf/rules', { ...f, enabled: true, severity: 'high', site_id: ruleSite.value })
    showRule.value = false
    selectedEvent.value = null
    await loadAll()
  } catch (e: any) { alert(e.message || '保存失败') }
}
async function toggleRule(r: any) {
  if (!confirm('确认' + (r.enabled ? '停用' : '启用') + '「' + r.name + '」？范围：' + scopeName(r.site_id))) return
  try { await api.put('/api/waf/rules/' + r.id + '/toggle?expected=' + r.enabled) }
  catch (e: any) { alert(e.message || '更新失败') }
  await loadAll()
}
async function delRule(r: any) {
  if (!confirm(`删除「${scopeName(r.site_id)}」的规则 ${r.name}？`)) return
  await api.del(`/api/waf/rules/${r.id}`)
  await loadAll()
}
async function initBuiltin() {
  try {
    const r = await api.post('/api/waf/rules/init-builtin')
    alert(`内置规则同步完成：新增 ${r.added}，更新 ${r.updated}，共 ${r.total} 条`)
    await loadAll()
  } catch (e: any) { alert(e.message || '同步失败') }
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
  if (!confirm('轮换后旧 Token 立即失效，所有已部署数据面节点需更新环境变量并重启。确认轮换？')) return
  try {
    const r = await api.post('/api/waf/dataplane/rotate-token')
    alert('新 Token：' + r.token + '\n请更新各数据面节点的 WAF_DP_TOKEN 后重启')
    await loadDpInfo()
  } catch (e: any) { alert('轮换失败：' + (e.message || e)) }
}

usePagePolling(loadAll, 15000)
</script>

<style scoped>
.sl-waf { display: block; min-width: 0; }
.mono { font-family: 'JetBrains Mono', Consolas, monospace; }
.err7 { color: var(--red); margin: 8px 0 12px; font-size: 13px; }

/* ---- KPI 驾驶舱 ---- */
.sl-kpis { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 12px; margin-bottom: 14px; }
.sl-kpi {
  background: var(--panel); border: 1px solid var(--border); border-radius: 12px;
  padding: 14px 16px; display: flex; flex-direction: column; gap: 5px;
  text-align: left; color: var(--text); font: inherit; min-width: 0;
}
.sl-kpi.is-link { cursor: pointer; transition: border-color .15s, box-shadow .15s; }
.sl-kpi.is-link:hover { border-color: var(--neon); box-shadow: 0 2px 10px rgba(37, 99, 235, .08); }
.sl-kpi-lbl { font-size: 12px; color: var(--text-dim); font-weight: 500; }
.sl-kpi-val { font-size: 26px; font-weight: 700; line-height: 1.2; color: var(--text); }
.sl-kpi.is-danger .sl-kpi-val { color: var(--red); }
.sl-kpi.is-ok .sl-kpi-val { color: var(--green); }
.sl-kpi-sub { font-size: 11.5px; color: var(--text-dim); line-height: 1.4; }
.sl-kpi-bar { height: 4px; border-radius: 99px; background: var(--bg-soft); overflow: hidden; margin: 1px 0; }
.sl-kpi-bar i { display: block; height: 100%; background: var(--green); border-radius: 99px; }

/* ---- 通用卡片与图表 ---- */
.sl-card {
  background: var(--panel); border: 1px solid var(--border); border-radius: 12px;
  padding: 16px 18px; min-width: 0;
}
.sl-card-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 12px; flex-wrap: wrap; }
.sl-card-head h3 { font-size: 14.5px; font-weight: 600; margin: 0; }
.sl-legend { display: flex; gap: 14px; font-size: 12px; color: var(--text-dim); }
.sl-legend span { display: inline-flex; align-items: center; gap: 5px; }
.sl-legend .dot { width: 8px; height: 8px; border-radius: 2px; display: inline-block; }
.sl-legend .dot.blk { background: #2563eb; }
.sl-legend .dot.log { background: #f59e0b; }

.sl-charts { display: grid; grid-template-columns: minmax(0, 1.65fr) minmax(0, 1fr); gap: 14px; margin-bottom: 14px; }
.sl-chart-wrap { position: relative; width: 100%; }
.sl-svg { width: 100%; height: auto; display: block; }
.sl-grid { stroke: var(--border); stroke-width: 1; stroke-dasharray: 3 3; }
.sl-tick { fill: var(--text-dim); font-size: 10px; }
.sl-bar-blk { fill: #2563eb; }
.sl-bar-log { fill: #f59e0b; }
.sl-chart-empty {
  position: absolute; inset: 0 0 24px 34px; display: flex; align-items: center; justify-content: center;
  pointer-events: none;
}
.sl-chart-empty span {
  font-size: 12px; color: var(--text-dim); background: rgba(255, 255, 255, .92);
  border: 1px solid var(--border); border-radius: 99px; padding: 5px 14px;
}

.sl-dist { display: grid; gap: 11px; }
.sl-dist-meta { display: flex; justify-content: space-between; align-items: center; gap: 8px; font-size: 12.5px; margin-bottom: 4px; }
.sl-dist-name { color: var(--text); font-weight: 500; }
.sl-track { height: 7px; border-radius: 99px; background: var(--bg-soft); overflow: hidden; }
.sl-track.sm { height: 5px; flex: 1; min-width: 48px; }
.sl-track i { display: block; height: 100%; border-radius: 99px; background: #2563eb; transition: width .25s ease; }

/* ---- 排行与实时攻击流 ---- */
.sl-boards { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
.sl-rank-list { display: grid; gap: 8px; }
.sl-rank-row {
  display: flex; align-items: center; gap: 10px; padding: 7px 10px;
  border: 1px solid var(--border); border-radius: 8px; min-width: 0;
}
.sl-rank-no { font-size: 11px; font-weight: 700; color: var(--text-dim); width: 24px; flex-shrink: 0; }
.sl-rank-no.top { color: var(--red); }
.sl-rank-ip { font-size: 12.5px; white-space: nowrap; }
.sl-rank-cnt { font-size: 12px; color: var(--text); flex-shrink: 0; }
.sl-rank-acts { display: flex; gap: 8px; flex-shrink: 0; margin-left: auto; }

.sl-feed { display: grid; gap: 6px; }
.sl-feed-row {
  width: 100%; display: flex; align-items: center; gap: 8px; padding: 7px 10px;
  border: 1px solid var(--border); border-radius: 8px; background: var(--panel);
  cursor: pointer; text-align: left; color: var(--text); font: inherit; min-width: 0;
}
.sl-feed-row:hover { border-color: var(--neon); background: #f8faff; }
.sl-feed-time { font-size: 11.5px; flex-shrink: 0; }
.sl-feed-ip { font-size: 12px; flex-shrink: 0; }
.sl-feed-uri { font-size: 12px; color: var(--text-dim); flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sl-rule-chip { font-size: 11px; padding: 1px 7px; border-radius: 99px; background: var(--bg-soft); color: var(--text-dim); white-space: nowrap; flex-shrink: 0; }
.sl-empty { text-align: center; padding: 28px 12px; color: var(--text-dim); font-size: 12.5px; }
.sl-empty-lg { text-align: center; padding: 48px 20px; display: grid; justify-items: center; gap: 10px; }
.sl-empty-lg p { max-width: 520px; font-size: 13px; line-height: 1.65; margin: 0; }

/* ---- 工具栏 ---- */
.sl-toolbar { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; margin-bottom: 14px; }
.sl-toolbar-right { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.sl-search {
  padding: 6px 12px; border: 1px solid var(--control); border-radius: 7px;
  background: var(--panel); color: var(--text); font-size: 12.5px; min-width: 240px;
}

/* ---- 防护应用卡片 ---- */
.sl-app-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
.sl-app-card {
  background: var(--panel); border: 1px solid var(--border); border-radius: 12px;
  padding: 16px 18px; display: grid; gap: 12px; min-width: 0;
}
.sl-app-card.disabled { opacity: .68; }
.sl-app-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
.sl-app-title { display: flex; align-items: center; gap: 8px; min-width: 0; flex-wrap: wrap; }
.sl-app-domain { font-size: 15px; color: var(--text); word-break: break-all; }
.sl-dot { width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; }
.sl-dot.ok { background: var(--green); box-shadow: 0 0 0 3px rgba(19, 157, 109, .16); }
.sl-dot.off { background: #94a3b8; }
.sl-ev-pill { font-size: 11px; padding: 2px 8px; border-radius: 99px; background: var(--bg-soft); color: var(--text-dim); white-space: nowrap; }
.sl-ev-pill.hot { background: rgba(220, 38, 38, .1); color: var(--red); font-weight: 600; }

.sl-mode-seg { display: inline-flex; background: var(--bg-soft); border: 1px solid var(--border); border-radius: 7px; padding: 2px; gap: 2px; }
.sl-mode-seg button {
  border: 0; background: transparent; padding: 3px 10px; border-radius: 5px;
  font-size: 11.5px; color: var(--text-dim); cursor: pointer; font-weight: 500;
}
.sl-mode-seg button.on { background: var(--panel); color: var(--text); font-weight: 600; box-shadow: 0 1px 2px rgba(15, 23, 42, .08); }
.sl-mode-seg button.on.blk { color: var(--red); }
.sl-mode-seg button.on.mon { color: #b45309; }

.sl-route {
  display: grid; grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); align-items: center; gap: 10px;
  background: #f8fafd; border: 1px solid var(--border); border-radius: 8px; padding: 10px 12px;
}
.sl-ep { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.sl-ep small { font-size: 11px; color: var(--text-dim); }
.sl-ep code { font-size: 12.5px; color: var(--text); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sl-arrow { color: var(--neon); font-size: 12px; font-weight: 700; flex-shrink: 0; }

.sl-policy-tags { display: flex; gap: 6px; flex-wrap: wrap; }
.sl-ptag { font-size: 11.5px; padding: 2px 9px; border-radius: 6px; background: var(--bg-soft); color: var(--text-dim); }
.sl-ptag.block { background: rgba(220, 38, 38, .1); color: var(--red); }
.sl-ptag.monitor { background: rgba(245, 158, 11, .14); color: #b45309; }
.sl-ptag.on { background: rgba(37, 99, 235, .09); color: var(--neon); }

.sl-app-foot { display: flex; align-items: center; justify-content: space-between; gap: 8px; border-top: 1px solid var(--border); padding-top: 10px; flex-wrap: wrap; }
.sl-app-acts { display: flex; gap: 6px; flex-wrap: wrap; }

/* ---- 攻击事件筛选与表格 ---- */
.sl-filter-card { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding: 12px 14px; margin-bottom: 12px; }
.sl-inp {
  height: 34px; padding: 0 10px; border: 1px solid var(--control); border-radius: 6px;
  background: var(--panel); color: var(--text); font-size: 12.5px;
}
.sl-inp-ip { width: 150px; }
.sl-inp-rule { width: 150px; }
.sl-table-bar { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; margin: 4px 0 10px; }
.sl-table-info { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; font-size: 13px; }
.sl-pager { display: flex; align-items: center; gap: 8px; }
.sl-table-wrap { background: var(--panel); border: 1px solid var(--border); border-radius: 10px; overflow: auto; max-width: 100%; }

.tbl { width: 100%; border-collapse: collapse; font-size: 12.5px; min-width: 780px; }
.tbl th { text-align: left; padding: 9px 12px; color: var(--text-dim); font-weight: 500; background: #f8fafd; border-bottom: 1px solid var(--border); white-space: nowrap; }
.tbl td { padding: 9px 12px; border-bottom: 1px solid var(--bg-soft); vertical-align: middle; }
.tbl tr:last-child td { border-bottom: 0; }
.tbl tr.off td { opacity: .48; }
.tbl tr.pending td { background: rgba(245, 158, 11, .06); }
.sl-click-row { cursor: pointer; }
.sl-click-row:hover td { background: #f4f8ff; }
.sl-click-row.selected td { background: #eaf2ff; }
.sl-rule-cell { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.sl-rule-name { color: var(--text); font-weight: 500; }
.pat { max-width: 240px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.uri { max-width: 250px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.nowrap { white-space: nowrap; }
.empty { text-align: center; padding: 26px 12px; }

/* ---- 语义与规则引擎矩阵 ---- */
.sl-vec-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; margin-bottom: 16px; }
.sl-vec-card {
  background: var(--panel); border: 1px solid var(--border); border-radius: 12px;
  padding: 14px 16px; text-align: left; cursor: pointer; font: inherit; color: var(--text);
  display: grid; gap: 6px; transition: border-color .15s, background .15s;
}
.sl-vec-card:hover { border-color: #93b4f8; }
.sl-vec-card.on { border-color: var(--neon); background: #f4f8ff; box-shadow: 0 0 0 1px rgba(37, 99, 235, .15); }
.sl-vec-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.sl-vec-head b { font-size: 13.5px; }
.sl-vec-card p { margin: 0; line-height: 1.5; }
.sl-vec-foot { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-top: 2px; }
.sl-vec-tier { font-size: 11px; color: var(--text-dim); background: var(--bg-soft); padding: 1px 7px; border-radius: 4px; }
.sl-vec-badge { font-size: 11px; padding: 2px 8px; border-radius: 99px; font-weight: 500; white-space: nowrap; }
.sl-vec-badge.ok { background: rgba(19, 157, 109, .14); color: var(--green); }
.sl-vec-badge.warn { background: rgba(245, 158, 11, .15); color: #b45309; }
.sl-vec-badge.off, .sl-vec-badge.none { background: var(--bg-soft); color: var(--text-dim); }
.sl-target-pill { font-size: 11px; padding: 2px 7px; border-radius: 5px; background: var(--bg-soft); color: var(--text-dim); white-space: nowrap; }
.sl-status-dot { font-size: 12px; white-space: nowrap; }
.sl-status-dot.ok { color: var(--green); }
.sl-status-dot.off { color: var(--text-dim); }

/* ---- 优先级条与标签 ---- */
.sl-priority {
  display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 12.5px;
  padding: 10px 14px; border-radius: 9px; background: #f8fafd; border: 1px solid var(--border); margin-bottom: 12px;
}
.sl-priority .ok { color: var(--green); }
.sl-priority .blk { color: var(--red); }
.cat-desc {
  font-size: 12.5px; line-height: 1.7; background: var(--panel); border: 1px solid var(--border);
  border-left: 3px solid #2563eb; border-radius: 8px; padding: 10px 14px; margin-bottom: 12px; color: var(--text-dim);
}
.cat-desc code { background: var(--bg-soft); padding: 1px 6px; border-radius: 4px; color: var(--neon); font-family: 'JetBrains Mono', monospace; }
.sl-act-pill { font-size: 11px; padding: 2px 8px; border-radius: 99px; white-space: nowrap; font-weight: 500; flex-shrink: 0; }
.sl-act-pill.block, .sl-act-pill.blocked, .sl-act-pill.cc_banned { background: rgba(220, 38, 38, .12); color: var(--red); }
.sl-act-pill.log, .sl-act-pill.logged { background: rgba(245, 158, 11, .16); color: #b45309; }
.cat-tag { font-size: 10.5px; padding: 1px 7px; border-radius: 4px; white-space: nowrap; }
.cat-tag.basic { background: rgba(19, 157, 109, .14); color: var(--green); }
.cat-tag.advanced { background: rgba(83, 101, 181, .14); color: #4338ca; }
.cat-tag.ip_black { background: rgba(220, 38, 38, .13); color: var(--red); }
.cat-tag.ip_white { background: rgba(37, 99, 235, .12); color: var(--neon); }
.cat-tag.cc { background: rgba(245, 158, 11, .16); color: #b45309; }
.cat-tag.ddos { background: rgba(234, 88, 12, .14); color: #c2410c; }
.mode { padding: 2px 9px; border-radius: 99px; font-size: 11.5px; font-weight: 500; }
.mode.block { background: rgba(220, 38, 38, .12); color: var(--red); }
.mode.monitor { background: rgba(245, 158, 11, .15); color: #b45309; }
.mode.off { background: var(--bg-soft); color: var(--text-dim); }
.ai-tag { background: rgba(37, 99, 235, .12); color: var(--neon); font-size: 10px; padding: 1px 6px; border-radius: 4px; margin-left: 6px; }

/* ---- 右侧取证抽屉 ---- */
.sl-drawer-mask { position: fixed; inset: 0; background: rgba(15, 23, 42, .45); display: flex; justify-content: flex-end; z-index: 80; }
.sl-drawer {
  width: 520px; max-width: 100vw; height: 100vh; background: var(--panel);
  border-left: 1px solid var(--border); box-shadow: -12px 0 32px rgba(15, 23, 42, .14);
  display: flex; flex-direction: column;
}
.sl-drawer-head {
  padding: 16px 20px; border-bottom: 1px solid var(--border);
  display: flex; align-items: center; justify-content: space-between; gap: 10px;
}
.sl-drawer-title { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.sl-score-pill { font-size: 11.5px; padding: 2px 8px; border-radius: 6px; background: var(--bg-soft); color: var(--text); font-weight: 600; }
.sl-drawer-x { border: 0; background: transparent; font-size: 24px; line-height: 1; color: var(--text-dim); cursor: pointer; padding: 0 4px; }
.sl-drawer-x:hover { color: var(--text); }
.sl-drawer-body { flex: 1; overflow-y: auto; padding: 18px 20px; display: grid; gap: 16px; align-content: start; }
.sl-meta-card { background: #f8fafd; border: 1px solid var(--border); border-radius: 10px; padding: 14px; display: grid; gap: 12px; }
.sl-meta-route { display: grid; grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); align-items: center; gap: 10px; }
.sl-meta-val { font-size: 13.5px; font-weight: 600; margin-top: 2px; word-break: break-all; }
.sl-meta-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; border-top: 1px solid var(--border); padding-top: 10px; font-size: 12.5px; }
.sl-meta-grid small { display: block; margin-bottom: 2px; }
.sl-drawer-sec h4 { margin: 0 0 8px; font-size: 13px; font-weight: 600; color: var(--text); }
.sl-payload {
  background: #fff5f5; border: 1px solid #fecaca; color: #991b1b; border-radius: 8px;
  padding: 10px 12px; font-size: 12.5px; line-height: 1.6; word-break: break-all;
}
.sl-packet {
  margin: 0; background: #0f172a; color: #e2e8f0; border-radius: 8px; padding: 12px 14px;
  font-size: 12px; line-height: 1.65; overflow-x: auto; white-space: pre-wrap; word-break: break-all;
}
.sl-drawer-foot {
  padding: 14px 20px; border-top: 1px solid var(--border); background: #f8fafd;
  display: flex; align-items: center; justify-content: flex-end; gap: 8px; flex-wrap: wrap;
}

/* ---- 通用按钮、弹窗、数据面 ---- */
.sl-link { background: transparent; border: 0; padding: 0; color: var(--neon); cursor: pointer; font-size: 12px; font-weight: 500; }
.sl-link:hover { text-decoration: underline; }
.sl-link.danger { color: var(--red); }
.acts { white-space: nowrap; display: flex; gap: 10px; }
.sec { font-size: 14px; margin: 18px 0 10px; display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.cnt { font-weight: 400; font-size: 12px; }
.rate-inp { width: 92px; background: var(--panel); border: 1px solid var(--control); color: var(--text); border-radius: 6px; padding: 4px 8px; font-size: 12px; }
.btn { background: var(--panel); border: 1px solid var(--control); color: var(--text); padding: 6px 13px; border-radius: 7px; cursor: pointer; font-size: 12.5px; font-weight: 500; }
.btn:hover:not(:disabled) { border-color: var(--neon); color: var(--neon); }
.btn.primary { background: linear-gradient(135deg, #2563eb, #1d4ed8); border-color: #2563eb; color: #fff; }
.btn.primary:hover:not(:disabled) { color: #fff; filter: brightness(1.05); }
.btn.sm { padding: 4px 10px; font-size: 12px; }
.btn.danger-txt { color: var(--red); }
.btn.danger-solid { background: #dc2626; border-color: #dc2626; color: #fff; }
.btn:disabled { opacity: .45; cursor: not-allowed; }
.dp-steps { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; margin: 10px 0 16px; }
.dp-step { background: var(--panel); border: 1px solid var(--border); border-radius: 10px; padding: 14px; }
.dp-step b { font-size: 13px; }
.dp-step p { font-size: 12px; margin: 8px 0 10px; line-height: 1.65; }
.dp-cmd { font-size: 11px; background: #0f172a; color: #86efac; border-radius: 6px; padding: 8px 10px; line-height: 1.85; overflow-x: auto; }

.mask { position: fixed; inset: 0; background: rgba(15, 23, 42, .55); display: flex; align-items: center; justify-content: center; z-index: 90; }
.dlg { background: var(--panel); border: 1px solid var(--control); border-radius: 12px; padding: 22px; width: 490px; max-width: 94vw; max-height: 90vh; overflow: auto; }
.dlg h3 { margin: 0 0 14px; font-size: 15.5px; }
.dlg label { display: block; font-size: 12.5px; color: var(--text-dim); margin-bottom: 11px; }
.dlg input[type=text], .dlg input:not([type]), .dlg input[type=number], .dlg select {
  width: 100%; margin-top: 4px; background: var(--panel); border: 1px solid var(--control); color: var(--text);
  border-radius: 6px; padding: 7px 10px; font-size: 13px; box-sizing: border-box;
}
.dlg .chk-line { display: flex; align-items: center; gap: 7px; color: var(--text); }
.dlg .chk-line input { width: auto; margin: 0; }
.dlg .num { width: 70px; display: inline-block; margin: 0 4px; }
.dlg .row2 { display: flex; gap: 12px; align-items: center; flex-wrap: wrap; }
.dlg .row2 span { white-space: nowrap; }
.dlg .row2 input[type=checkbox] { width: auto; margin-left: 4px; }
.dlg em { font-style: normal; font-size: 11px; display: block; margin-top: 4px; }
.rate-block { border-top: 1px dashed var(--border); padding-top: 10px; margin-top: 4px; }
.dlg-act { display: flex; justify-content: flex-end; gap: 8px; margin-top: 16px; }

@media (max-width: 1180px) {
  .sl-kpis { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}
@media (max-width: 1024px) {
  .sl-charts, .sl-app-grid, .dp-steps { grid-template-columns: minmax(0, 1fr); }
  .sl-vec-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 960px) {
  .sl-boards { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 760px) {
  .sl-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
  .sl-kpi { padding: 12px; }
  .sl-kpi-val { font-size: 21px; }
  .sl-vec-grid { grid-template-columns: minmax(0, 1fr); }
  .sl-search, .sl-inp-ip, .sl-inp-rule { min-width: 0; width: 100%; }
  .sl-route { grid-template-columns: minmax(0, 1fr); gap: 6px; }
  .sl-arrow { display: none; }
  .sl-feed-row { flex-wrap: wrap; }
  .sl-feed-uri { flex-basis: 100%; }
  .sl-rank-row { flex-wrap: wrap; gap: 6px; }
  .sl-rank-acts { margin-left: 0; }
  .sl-drawer { width: 100vw; }
  .sl-meta-grid { grid-template-columns: minmax(0, 1fr); }
}
</style>
