<template>
  <div class="page" ref="monitorPage">
    <div class="ws-head">
      <div class="ws-title">
        <h2>监控中心</h2>
        <span class="ws-pill" v-if="overview.length">{{ overview.length + ' 台主机' }}</span>
      </div>
      <div class="ws-acts">
        <button v-if="canManage && tab === 'hosts'" @click="collectNow" :disabled="busy">立即采集</button>
      </div>
    </div>

    <div class="ws-tabs" role="tablist" aria-label="监控中心模块">
      <button type="button" role="tab" :class="{ on: tab === 'hosts' }" :aria-selected="tab === 'hosts'" @click="tab = 'hosts'">主机监控</button>
      <button type="button" role="tab" :class="{ on: tab === 'alerts' }" :aria-selected="tab === 'alerts'" @click="openAlerts">
        告警与根因<span v-if="firingCount" class="ws-cnt alert">{{ firingCount }}</span>
      </button>
      <button type="button" role="tab" :class="{ on: tab === 'rules' }" :aria-selected="tab === 'rules'" @click="tab = 'rules'">规则与静默</button>
      <button type="button" role="tab" :class="{ on: tab === 'delivery' }" :aria-selected="tab === 'delivery'" @click="tab = 'delivery'; notifyTab = 'log'">通知与诊断</button>
      <button type="button" role="tab" :class="{ on: tab === 'stats' }" :aria-selected="tab === 'stats'" @click="openStats">告警趋势</button>
    </div>

    <div v-if="failedSection && (tab==='hosts' || tab==='rules')" class="card" role="alert">
      {{ failedSection }}加载失败，页面数据可能未更新。
      <button class="mini" :disabled="loading" @click="load">重试</button>
    </div>

    <!-- 告警分析视图 -->
    <div v-if="tab==='stats' && statsError" class="card" role="alert">
      告警分析加载失败，不能判断所选时段内的告警数量。
      <button @click="loadStats">重试</button>
    </div>
    <div v-else-if="tab==='stats' && statsLoading" class="card dim" role="status">正在读取告警分析…</div>
    <template v-else-if="tab === 'stats'">
      <div class="card">
        <div class="rule-top">
          <h3>告警趋势（近{{ statsDays }}天，北京时间）
            <span class="days-pick">
              <a v-for="d in [7, 14, 30, 90]" :key="d" :class="{ on: statsDays === d }" @click="setStatsDays(d)">{{ d }}天</a>
            </span>
          </h3>
        </div>
        <div class="stat-kpis">
          <div class="sk"><b>{{ stats.total }}</b><span class="dim">总告警</span></div>
          <div class="sk"><b class="red">{{ stats.status.firing }}</b><span class="dim">未处理</span></div>
          <div class="sk"><b class="yellow">{{ stats.status.ack }}</b><span class="dim">已确认</span></div>
          <div class="sk"><b class="green">{{ stats.status.resolved }}</b><span class="dim">已恢复</span></div>
          <div class="sk"><b class="purple">{{ stats.suppressed }}</b><span class="dim">维护静默</span></div>
          <div class="sk"><b class="orange">{{ stats.escalated }}</b><span class="dim">已升级</span></div>
          <div class="sk" v-if="stats.mttr.avg_minutes != null"><b>{{ fmtMttr(stats.mttr.avg_minutes) }}</b><span class="dim">平均恢复(MTTR)</span></div>
          <div class="sk" v-if="stats.mttr.resolve_rate != null"><b>{{ stats.mttr.resolve_rate }}%</b><span class="dim">自动恢复率</span></div>
        </div>
        <LineChart v-if="stats.trend.length" :series="trendSeries" :labels="trendLabels"
          unit="条" :auto-max="true" />
      </div>

      <div class="stat-cols">
        <div class="card">
          <div class="rule-top"><h3>告警次数最多的主机</h3></div>
          <div v-for="(t, i) in stats.top_hosts" :key="t.name" class="bar-row">
            <span class="bar-rank">{{ i + 1 }}</span>
            <span class="bar-name">{{ t.name }}</span>
            <div class="bar-track"><div class="bar-fill" :style="{ width: barPct(t.count, stats.top_hosts) }"></div></div>
            <b class="bar-num">{{ t.count }}</b>
          </div>
          <div v-if="!stats.top_hosts.length" class="dim empty">该时段无告警</div>
          <p class="dim small stat-tip" v-if="stats.top_hosts.length">同一主机反复告警时，先核对阈值，再排查持续异常。</p>
        </div>
        <div class="card">
          <div class="rule-top"><h3>高频规则与指标</h3></div>
          <div v-for="(t, i) in stats.top_rules" :key="t.name" class="bar-row">
            <span class="bar-rank">{{ i + 1 }}</span>
            <span class="bar-name">{{ t.name }}</span>
            <div class="bar-track"><div class="bar-fill purple" :style="{ width: barPct(t.count, stats.top_rules) }"></div></div>
            <b class="bar-num">{{ t.count }}</b>
          </div>
          <div v-if="!stats.top_rules.length" class="dim empty">该时段无告警</div>
        </div>
      </div>
    </template>

    <!-- 主机健康视图 -->
    <template v-if="tab === 'hosts'">
      <div class="grid">
        <div v-for="h in overview" :key="h.host_id" class="card host-card"
             :class="{ firing: h.firing_alerts > 0 }" @click="selectHost(h.host_id)">
          <div class="hc-head">
            <b>{{ h.name }}</b>
            <span :class="['tag', h.status === 'online' ? 'green' : 'red']">{{ h.status === 'online' ? '在线' : '离线' }}</span>
            <span v-if="h.firing_alerts" class="tag red blink">⚠ {{ h.firing_alerts }} 告警</span>
            <span class="bl-switch" :class="{ on: blState[h.host_id]?.enabled }"
                  :title="blState[h.host_id]?.enabled ? '智能基线已开启：指标显著偏离自身习惯时告警' : '开启智能基线：学习主机指标习惯，抓固定阈值抓不住的异常'"
                  @click.stop="toggleBaseline(h)">{{ blState[h.host_id]?.enabled ? '基线开' : '基线' }}</span>
          </div>
          <div class="hc-ip dim mono">{{ h.ip }}</div>
          <div class="gauges">
            <Gauge label="CPU" :value="h.cpu" />
            <Gauge label="内存" :value="h.mem" />
            <Gauge label="磁盘" :value="h.disk" />
            <div class="gauge-num">
              <div class="gn-label dim">负载</div>
              <div class="gn-val">{{ h.load1 ?? '-' }}</div>
            </div>
            <div class="gauge-num net-num">
              <div class="gn-label dim">流量 ↓/↑</div>
              <div class="gn-val net-val">{{ fmtNet(h.net_rx_kb) }} / {{ fmtNet(h.net_tx_kb) }}</div>
            </div>
          </div>
          <div v-if="h.gpu_count" class="gauges gpu-row">
            <Gauge label="GPU" :value="h.gpu_percent" />
            <Gauge label="显存" :value="h.gpu_mem_percent" />
            <div class="gauge-num">
              <div class="gn-label dim">GPU温度</div>
              <div class="gn-val" :class="{ 'temp-hot': h.gpu_temp >= 80 }">{{ h.gpu_temp != null ? h.gpu_temp + '°C' : '-' }}</div>
            </div>
            <div class="gauge-num">
              <div class="gn-label dim">显存</div>
              <div class="gn-val gpu-mem-val">{{ h.gpu_mem_used_mb != null ? (h.gpu_mem_used_mb / 1024).toFixed(1) + '/' + (h.gpu_mem_total_mb / 1024).toFixed(1) + 'G' : '-' }}</div>
            </div>
          </div>
        </div>
        <div v-if="!overview.length && !failedSection" class="card empty-card dim">
          {{ loading ? '正在加载主机列表…' : '暂无监控数据（采集器每 60 秒一轮）' }}
        </div>
      </div>

      <!-- 选中主机的指标曲线 -->
      <div v-if="selectedHost" class="card chart-card">
        <h3>{{ selectedHost.name }} · 最近 {{ minutes }} 分钟
          <select v-model.number="minutes" @change="loadMetrics(true)" class="mini-sel">
            <option :value="60">1小时</option><option :value="360">6小时</option><option :value="1440">24小时</option>
          </select>
          <span class="view-sw">
            <a :class="{ on: chartView === 'pct' }" @click="chartView = 'pct'">资源%</a>
            <a :class="{ on: chartView === 'net' }" @click="chartView = 'net'">流量</a>
            <a v-if="hasGpu" :class="{ on: chartView === 'gpu' }" @click="chartView = 'gpu'">GPU</a>
          </span>
        </h3>
        <div v-if="metricsFailed" role="alert">
          指标曲线加载失败。{{ metrics.length ? '当前显示上次加载的数据。' : '' }}
          <button class="mini" :disabled="metricsLoading" @click="loadMetrics()">重试</button>
        </div>
        <div v-if="latestSample" class="dim small">最新采样 {{ latestSample }}</div>
        <LineChart v-if="metrics.length" :series="chartSeries" :unit="chartUnit" :auto-max="chartView === 'net'" :labels="chartLabels" />
        <div v-else-if="!metricsFailed" class="dim empty" role="status">
          {{ metricsLoading ? '正在加载曲线…' : '该时段暂无采样数据' }}
        </div>
      </div>

    </template>

    <template v-if="tab === 'alerts'">
      <div class="ws-toolbar">
        <div class="ws-seg" role="group" aria-label="告警与根因视图">
          <button type="button" :aria-pressed="alertSub === 'queue'" :class="{ on: alertSub === 'queue' }" @click="alertSub = 'queue'">告警事件队列</button>
          <button type="button" :aria-pressed="alertSub === 'incidents'" :class="{ on: alertSub === 'incidents' }" @click="alertSub = 'incidents'; loadIncidents()">
            AI 风暴聚合根因<span v-if="incidents.length" class="ws-cnt">{{ incidents.length }}</span>
          </button>
        </div>
        <div v-if="sectionEnabled('incident_ops')" class="ws-spacer">
          <button type="button" class="mini" @click="goIncidentOps">事件闭环与交接 ↗</button>
        </div>
      </div>

      <AlertQueue v-show="alertSub === 'queue'" ref="queue" :compact="false" @open="openAlerts" />

      <!-- AI 事件分析（告警风暴聚合根因） -->
      <div v-show="alertSub === 'incidents'">
        <div class="ws-toolbar">
          <span class="dim small">10 分钟内 ≥3 条新告警自动聚合根因分析（30 分钟冷却）</span>
          <div class="ws-spacer">
            <button class="mini" @click="loadIncidents">刷新</button>
            <button class="mini primary" v-if="canManage" :disabled="incBusy" @click="analyzeNow">
              {{ incBusy ? '分析中…' : '立即分析' }}
            </button>
          </div>
        </div>
        <div class="card" v-if="incidents.length">
          <div v-for="inc in incidents" :key="inc.id" class="inc-item" @click="openIncident(inc)">
            <div class="inc-head">
              <span :class="['tag', inc.status === 'done' ? 'green' : inc.status === 'failed' ? 'red' : 'blue']">
                {{ ({ analyzing: '分析中', done: '已分析', failed: '失败' } as Record<string, string>)[inc.status] || inc.status }}</span>
              <b>#{{ inc.id }}</b>
              <span class="tag orange">{{ inc.alert_count + ' 条告警' }}</span>
              <span class="dim small">{{ inc.host_names || '-' }}</span>
              <span class="dim small" style="margin-left:auto">{{ ({ auto: '自动', manual: '手动', ai: 'AI' } as Record<string, string>)[inc.trigger] || inc.trigger }} · {{ fmt(inc.started_at) }}</span>
            </div>
            <div class="inc-summary" v-if="inc.summary">{{ inc.summary }}</div>
          </div>
        </div>
        <div class="card dim empty" v-else>暂无聚合事件。发生告警风暴时自动分析，也可点「立即分析」手动触发</div>
      </div>
    </template>

    <template v-if="tab === 'delivery'">
      <div class="ws-seg" role="group" aria-label="通知与诊断视图">
        <button type="button" :aria-pressed="notifyTab === 'log'" :class="{ on: notifyTab === 'log' }" @click="notifyTab = 'log'">通知投递记录</button>
        <button type="button" :aria-pressed="notifyTab === 'diag'" :class="{ on: notifyTab === 'diag' }" @click="notifyTab = 'diag'">渠道健康诊断</button>
      </div>
      <DeliveryLog v-if="notifyTab === 'log'" :initial-channel="deliveryChannel"/>
      <NotifyDiagnostics v-else v-model:hours="diagnosticHours"
        :can-configure="canConfigure" @details="openDelivery" />
    </template>
    <!-- 告警规则视图 -->
    <template v-if="tab === 'rules'">
      <div class="ws-seg" role="group" aria-label="规则与静默分类">
        <button type="button" :aria-pressed="ruleTab === 'rules'" :class="{ on: ruleTab === 'rules' }" @click="ruleTab = 'rules'">告警规则<span class="ws-cnt">{{ rules.length }}</span></button>
        <button type="button" :aria-pressed="ruleTab === 'maint'" :class="{ on: ruleTab === 'maint' }" @click="ruleTab = 'maint'">维护窗口<span class="ws-cnt">{{ maints.length }}</span></button>
        <button type="button" :aria-pressed="ruleTab === 'mutes'" :class="{ on: ruleTab === 'mutes' }" @click="ruleTab = 'mutes'">临时静默<span class="ws-cnt">{{ mutes.length }}</span></button>
        <button type="button" :aria-pressed="ruleTab === 'templates'" :class="{ on: ruleTab === 'templates' }" @click="ruleTab = 'templates'">通知模板</button>
      </div>
      <div class="card" v-if="ruleTab === 'maint'">
        <div class="rule-top">
          <h3>维护窗口 <span class="dim small">计划内维护期间告警照常记录但静默不通知，避免告警风暴</span></h3>
          <button class="primary mini" @click="openMaint" v-if="canManage">＋ 新窗口</button>
        </div>
        <table v-if="maints.length">
          <thead><tr><th>名称</th><th>范围</th><th>开始（北京时间）</th><th>结束</th><th>状态</th><th>原因</th><th></th></tr></thead>
          <tbody>
            <tr v-for="w in maints" :key="w.id" :class="{ 'maint-active': w.state === 'active' }">
              <td><b>{{ w.name }}</b></td>
              <td class="small">{{ w.host_ids ? maintHostNames(w.host_ids) : '全部主机' }}</td>
              <td class="mono small">{{ w.start_at.replace('T', ' ') }}</td>
              <td class="mono small">{{ w.end_at.replace('T', ' ') }}</td>
              <td><span :class="['tag', w.state === 'active' ? 'purple' : w.state === 'upcoming' ? 'blue' : 'gray']">
                {{ ({ active: '维护中', upcoming: '待开始', ended: '已结束' } as Record<string, string>)[w.state] }}</span>
                <span v-if="!w.enabled" class="tag gray">停用</span></td>
              <td class="small dim">{{ w.reason || '-' }}</td>
              <td>
                <button class="mini" @click="editMaint(w)" v-if="canManage">编辑</button>
                <button class="mini danger" @click="delMaint(w)" v-if="canManage">删除</button>
              </td>
            </tr>
          </tbody>
        </table>
        <div v-else class="dim empty">暂无维护窗口。计划升级/重启/割接前建一个，期间告警静默</div>
      </div>

      <div class="card" v-if="ruleTab === 'mutes'">
        <div class="rule-top">
          <h3>临时静默 <span class="dim small">按规则/主机/指标压制已知噪音（如常年92%的老磁盘），命中仍记录但不通知</span></h3>
          <button class="primary mini" @click="openMute" v-if="canManage">＋ 新静默</button>
        </div>
        <table v-if="mutes.length">
          <thead><tr><th>名称</th><th>范围</th><th>开始（北京时间）</th><th>结束</th><th>状态</th><th>原因</th><th></th></tr></thead>
          <tbody>
            <tr v-for="m in mutes" :key="m.id" :class="{ 'maint-active': m.state === 'active' }">
              <td><b>{{ m.name }}</b></td>
              <td class="small">{{ muteScope(m) }}</td>
              <td class="mono small">{{ m.start_at.replace('T', ' ') }}</td>
              <td class="mono small">{{ m.end_at.replace('T', ' ') }}</td>
              <td><span :class="['tag', m.state === 'active' ? 'purple' : m.state === 'upcoming' ? 'blue' : 'gray']">
                {{ ({ active: '生效中', upcoming: '待生效', ended: '已结束' } as Record<string, string>)[m.state] }}</span></td>
              <td class="small dim">{{ m.reason || '-' }}</td>
              <td>
                <button class="mini" @click="editMute(m)" v-if="canManage">编辑</button>
                <button class="mini danger" @click="delMute(m)" v-if="canManage">删除</button>
              </td>
            </tr>
          </tbody>
        </table>
        <div v-else class="dim empty">暂无静默规则。已知噪音告警可临时压制，最长30天，禁止全维度为空的"全局静默"</div>
      </div>

      <div class="card" v-if="ruleTab === 'rules'">
        <div class="rule-top">
          <h3>告警规则</h3>
          <div class="ws-acts">
            <button v-if="canConfigure || isSample" class="mini" @click="$emit('settings','notify')">通知人与渠道设置</button>
            <button class="primary mini" @click="showRuleForm = !showRuleForm">＋ 新规则</button>
          </div>
        </div>
        <div v-if="showRuleForm" class="rule-form">
          <input v-model="ruleForm.name" placeholder="规则名称，如：CPU过高" />
          <select v-model="ruleForm.metric">
            <option value="cpu_percent">CPU %</option><option value="mem_percent">内存 %</option>
            <option value="disk_percent">磁盘 %</option><option value="load1">负载</option>
            <option value="net_rx_kb">流入流量 KB/s</option><option value="net_tx_kb">流出流量 KB/s</option>
            <option value="gpu_percent">GPU利用率 %</option><option value="gpu_mem_percent">显存使用率 %</option>
            <option value="gpu_temp">GPU温度 °C</option>
          </select>
          <select v-model="ruleForm.op" style="width:60px"><option value=">">&gt;</option><option value="<">&lt;</option></select>
          <input v-model.number="ruleForm.threshold" type="number" placeholder="阈值" style="width:90px" />
          <label class="chk">连续 <input v-model.number="ruleForm.duration" type="number" min="1" style="width:50px" /> 轮</label>
          <label class="chk">静默 <input v-model.number="ruleForm.silence_minutes" type="number" style="width:60px" /> 分</label>
          <label class="chk"><input type="checkbox" v-model="ruleForm.ai_diagnose" /> AI初诊</label>
        </div>
        <div v-if="showRuleForm" class="rule-form">
          <span class="dim small">通知渠道：</span>
          <label v-for="c in channels.filter((x:any)=>x.enabled!==false)" :key="c.id" class="chk">
            <input type="checkbox" :value="String(c.id)" v-model="ruleForm.channelList" /> {{ c.name }}
          </label>
          <span v-if="!channels.length" class="dim small">（请先在系统设置添加通知渠道）</span>
        </div>
        <div v-if="showRuleForm" class="rule-form">
          <span class="dim small">升级策略：</span>
          <label class="chk">未确认 <input v-model.number="ruleForm.escalate_minutes" type="number" min="0" style="width:60px" /> 分钟后升级提醒（0=不升级）</label>
          <label class="chk">最多 <input v-model.number="ruleForm.escalate_max" type="number" min="1" max="10" style="width:50px" /> 次</label>
          <label class="chk">升级到：
            <select v-model="ruleForm.escalate_channels" style="width:130px">
              <option value="">同主渠道</option>
              <option v-for="c in channels.filter((x:any)=>x.enabled!==false)" :key="c.id" :value="String(c.id)">{{ c.name }}</option>
            </select>
          </label>
          <button class="primary mini" @click="saveRule">保存规则</button>
        </div>
        <table>
          <thead><tr><th>规则</th><th>条件</th><th>持续</th><th>静默</th><th>通知渠道</th><th>升级</th><th>AI初诊</th><th>启用</th><th></th></tr></thead>
          <tbody>
            <tr v-for="r in rules" :key="r.id">
              <td><b>{{ r.name }}</b></td>
              <td class="mono">{{ metricName(r.metric) }} {{ r.op }} {{ r.threshold }}</td>
              <td>{{ r.duration }} 轮</td>
              <td>{{ r.silence_minutes }} 分</td>
              <td class="small">{{ chanNames(r.channels) || '-' }}</td>
              <td class="small">{{ r.escalate_minutes > 0 ? `${r.escalate_minutes}分×${r.escalate_max}次` : '-' }}</td>
              <td><span :class="['tag', r.ai_diagnose ? 'purple' : 'gray']">{{ r.ai_diagnose ? '开' : '关' }}</span></td>
              <td><span :class="['tag', r.enabled ? 'green' : 'gray']">{{ r.enabled ? '启用' : '停用' }}</span></td>
              <td><button class="mini danger" @click="delRule(r.id)">删除</button></td>
            </tr>
            <tr v-if="!rules.length && !failedSection"><td colspan="9" class="dim empty">{{ loading ? '正在加载规则…' : '暂无规则，点上方"＋ 新规则"创建' }}</td></tr>
          </tbody>
        </table>
      </div>
      <div class="card" v-if="ruleTab === 'templates'">
        <div class="rule-top">
          <h3>通知模板 <span class="dim small">自定义各类通知的标题/正文，{变量} 自动填充，示例数据实时预览</span></h3>
        </div>
        <div class="tpl-grid">
          <div v-for="(t, k) in templates" :key="k" class="tpl-item" :class="{ custom: t.customized }">
            <div class="tpl-head">
              <b>{{ t.label }}</b>
              <span v-if="t.customized" class="tag purple">已自定义</span>
              <span class="right">
                <button class="mini" @click="editTpl(String(k))">编辑</button>
                <button v-if="t.customized" class="mini danger" @click="resetTpl(String(k))">恢复默认</button>
              </span>
            </div>
            <div class="dim small tpl-title">{{ t.title }}</div>
          </div>
        </div>
      </div>
    </template>

    <!-- 三级右侧宽抽屉：AI 聚合事件根因分析 -->
    <WsDrawer
      :open="!!incDetail"
      wide
      :title="incDetail ? '聚合事件 #' + incDetail.id + ' · ' + incDetail.alert_count + ' 条告警' : ''"
      :subtitle="incDetail ? '涉及主机：' + (incDetail.host_names || '-') + ' · ' + fmt(incDetail.started_at) : ''"
      @close="incDetail = null"
    >
      <template #badge v-if="incDetail">
        <span :class="['tag', incDetail.status === 'done' ? 'green' : incDetail.status === 'failed' ? 'red' : 'blue']">
          {{ ({ analyzing: '分析中', done: '已分析', failed: '失败' } as Record<string, string>)[incDetail.status] || incDetail.status }}
        </span>
      </template>
      <template v-if="incDetail">
        <template v-if="incDetail.status === 'done'">
          <div class="ws-drawer-sec"><h4>事件概要</h4><p class="inc-p">{{ incDetail.summary }}</p></div>
          <div class="ws-drawer-sec"><h4>根因分析</h4><pre class="ws-code-box light wrap">{{ incDetail.root_cause }}</pre></div>
          <div class="ws-drawer-sec"><h4>处置建议</h4><pre class="ws-code-box light wrap">{{ incDetail.suggestion }}</pre></div>
        </template>
        <div v-else-if="incDetail.status === 'failed'" class="err">{{ incDetail.summary || '分析失败' }}</div>
        <div v-else class="dim">AI 正在分析…请稍后刷新查看</div>
      </template>
      <template #footer v-if="incDetail">
        <button class="danger" v-if="canManage" @click="delIncident(incDetail)">删除事件</button>
        <button @click="incDetail = null">关闭</button>
      </template>
    </WsDrawer>

    <!-- 临时静默编辑弹窗 -->
    <div v-if="muteEdit" class="mask" @click.self="muteEdit = null">
      <div class="card modal">
        <h3>{{ muteEdit.id ? '编辑' : '新' }}静默规则</h3>
        <label class="fld">名称 <input v-model="muteEdit.name" placeholder="如：老NAS磁盘噪音压制" /></label>
        <div class="grid2">
          <label class="fld">告警规则（可选）
            <select v-model="muteEdit.rule_id">
              <option :value="null">任意规则</option>
              <option v-for="r in rules" :key="r.id" :value="r.id">{{ r.name }}</option>
            </select>
          </label>
          <label class="fld">主机（可选）
            <select v-model="muteEdit.host_id">
              <option :value="null">任意主机</option>
              <option v-for="h in allHosts" :key="h.id" :value="h.id">{{ h.name }} ({{ h.ip }})</option>
            </select>
          </label>
        </div>
        <label class="fld">指标（可选）
          <select v-model="muteEdit.metric">
            <option value="">任意指标</option>
            <option value="cpu_percent">CPU</option><option value="mem_percent">内存</option>
            <option value="disk_percent">磁盘</option><option value="load1">负载</option>
            <option value="gpu_percent">GPU利用率</option><option value="gpu_temp">GPU温度</option>
          </select>
        </label>
        <p class="dim small" style="margin:-4px 0 10px">至少选一个维度，防止误建"全局静默"把所有告警都吞掉</p>
        <div class="maint-time">
          <label class="fld">开始（北京时间） <input v-model="muteEdit.start_at" type="datetime-local" /></label>
          <label class="fld">结束（北京时间） <input v-model="muteEdit.end_at" type="datetime-local" /></label>
        </div>
        <label class="fld">原因/备注 <input v-model="muteEdit.reason" placeholder="可选，如：已下采购单换盘" /></label>
        <div v-if="muteErr" class="err">{{ muteErr }}</div>
        <div class="modal-actions">
          <button @click="muteEdit = null">取消</button>
          <button class="primary" @click="saveMute">保存</button>
        </div>
      </div>
    </div>

    <!-- 维护窗口编辑弹窗 -->
    <div v-if="maintEdit" class="mask" @click.self="maintEdit = null">
      <div class="card modal">
        <h3>{{ maintEdit.id ? '编辑' : '新' }}维护窗口</h3>
        <label class="fld">名称 <input v-model="maintEdit.name" placeholder="如：生产Web集群内核升级" /></label>
        <label class="fld">范围
          <select v-model="maintEdit.hostList" multiple size="4">
            <option value="">全部主机</option>
            <option v-for="h in allHosts" :key="h.id" :value="String(h.id)">{{ h.name }} ({{ h.ip }})</option>
          </select>
          <span class="dim small">不选=全部主机；Ctrl 多选</span>
        </label>
        <div class="maint-time">
          <label class="fld">开始（北京时间） <input v-model="maintEdit.start_at" type="datetime-local" /></label>
          <label class="fld">结束（北京时间） <input v-model="maintEdit.end_at" type="datetime-local" /></label>
        </div>
        <label class="fld">原因/备注 <input v-model="maintEdit.reason" placeholder="可选，如：变更单号 CHG-2026-001" /></label>
        <div v-if="maintErr" class="err">{{ maintErr }}</div>
        <div class="modal-actions">
          <button @click="maintEdit = null">取消</button>
          <button class="primary" @click="saveMaint">保存</button>
        </div>
      </div>
    </div>

    <!-- 通知模板编辑弹窗 -->
    <div v-if="tplEdit" class="mask" @click.self="tplEdit = null">
      <div class="card modal">
        <h3>编辑通知模板：{{ tplEdit.label }}</h3>
        <p class="dim small">可用变量（点击插入到光标处）：
          <a v-for="v in tplEdit.variables" :key="v" class="var-chip mono" @click="insertVar(v)">{{ '{' + v + '}' }}</a>
        </p>
        <label class="fld">标题 <input v-model="tplEditTitle" @input="previewTpl" /></label>
        <label class="fld">正文 <textarea v-model="tplEditBody" rows="6" @input="previewTpl" class="mono"></textarea></label>
        <div v-if="tplPreview" class="tpl-preview">
          <b class="small dim">预览效果（示例数据）：</b>
          <div class="pv-title">{{ tplPreview.title }}</div>
          <pre class="pv-body">{{ tplPreview.body }}</pre>
        </div>
        <div v-if="tplErr" class="err">{{ tplErr }}</div>
        <div class="modal-actions">
          <button @click="tplEdit = null">取消</button>
          <button class="primary" @click="saveTpl">保存模板</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { featEnabled } from '../features' 
import { ref, computed, onActivated, onDeactivated, onBeforeUnmount, watch, nextTick } from 'vue'
import DeliveryLog from '../components/DeliveryLog.vue'
import NotifyDiagnostics from '../components/NotifyDiagnostics.vue'
import { channelType as chanTypeName, notificationText } from '../notificationText'
import AlertQueue from '../components/AlertQueue.vue'
import { api } from '../api'
import { auth, can } from '../auth'
import Gauge from '../components/Gauge.vue'
import LineChart from '../components/LineChart.vue'
import WsDrawer from '../components/WsDrawer.vue'
import { sectionEnabled } from '../commercial'

function goIncidentOps() {
  window.dispatchEvent(new CustomEvent('aibotops-nav', { detail: 'incident_ops' }))
}

const alertSub = ref<'queue' | 'incidents'>('queue')

const isSample = import.meta.env.MODE==='demo'
const canManage = computed(() => can('monitor_manage'))
const canConfigure = computed(() => auth.user?.org_id === 1 && canManage.value)

// ---- 维护窗口 ----
const maints = ref<any[]>([])
const allHosts = ref<any[]>([])
const maintEdit = ref<any>(null)
const maintErr = ref('')

async function loadMaints() {
  try { maints.value = await api.get('/api/monitor/maintenance') } catch { /* */ }
}
function maintHostNames(ids: string): string {
  const set = new Set(ids.split(',').filter(x => x))
  const names = allHosts.value.filter(h => set.has(String(h.id))).map(h => h.name)
  return names.length ? (names.length <= 2 ? names.join('、') : `${names[0]} 等${names.length}台`) : `${set.size}台(已删?)`
}
function pad(n: number) { return String(n).padStart(2, '0') }
function localDt(d: Date) {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}
function openMaint() {
  maintErr.value = ''
  const s = new Date(); s.setMinutes(0, 0, 0)
  const e = new Date(s.getTime() + 2 * 3600 * 1000)
  maintEdit.value = { id: null, name: '', hostList: [] as string[], start_at: localDt(s), end_at: localDt(e), reason: '' }
}
function editMaint(w: any) {
  maintErr.value = ''
  maintEdit.value = { id: w.id, name: w.name, hostList: w.host_ids ? w.host_ids.split(',') : [],
                      start_at: w.start_at, end_at: w.end_at, reason: w.reason || '' }
}
async function saveMaint() {
  const m = maintEdit.value
  if (!m.name?.trim()) { maintErr.value = '名称必填'; return }
  if (m.end_at <= m.start_at) { maintErr.value = '结束时间必须晚于开始时间'; return }
  const body = { name: m.name, host_ids: m.hostList.filter((x: string) => x).join(','),
                 start_at: m.start_at, end_at: m.end_at, reason: m.reason, enabled: true }
  try {
    if (m.id) await api.put(`/api/monitor/maintenance/${m.id}`, body)
    else await api.post('/api/monitor/maintenance', body)
    maintEdit.value = null
    await loadMaints()
  } catch (e: any) { maintErr.value = e.message }
}
async function delMaint(w: any) {
  if (!confirm(`删除维护窗口「${w.name}」？`)) return
  await api.del(`/api/monitor/maintenance/${w.id}`)
  await loadMaints()
}

// ---- 临时静默 ----
const mutes = ref<any[]>([])
const muteEdit = ref<any>(null)
const muteErr = ref('')

async function loadMutes() {
  try { mutes.value = await api.get('/api/monitor/mutes') } catch { /* */ }
}
function muteScope(m: any): string {
  const parts: string[] = []
  if (m.rule_id) {
    const r = rules.value.find((x: any) => x.id === m.rule_id)
    parts.push('规则:' + (r ? r.name : '#' + m.rule_id))
  }
  if (m.host_id) {
    const h = allHosts.value.find((x: any) => x.id === m.host_id)
    parts.push('主机:' + (h ? h.name : '#' + m.host_id))
  }
  if (m.metric) parts.push('指标:' + (metricName(m.metric) || m.metric))
  return parts.join(' · ') || '（异常：无维度）'
}
function openMute() {
  muteErr.value = ''
  const s = new Date(); s.setMinutes(0, 0, 0)
  const e = new Date(s.getTime() + 4 * 3600 * 1000)
  muteEdit.value = { id: null, name: '', rule_id: null, host_id: null, metric: '',
                     start_at: localDt(s), end_at: localDt(e), reason: '' }
}
function editMute(m: any) {
  muteErr.value = ''
  muteEdit.value = { id: m.id, name: m.name, rule_id: m.rule_id, host_id: m.host_id,
                     metric: m.metric || '', start_at: m.start_at, end_at: m.end_at, reason: m.reason || '' }
}
async function saveMute() {
  const m = muteEdit.value
  if (!m.name?.trim()) { muteErr.value = '名称必填'; return }
  if (m.end_at <= m.start_at) { muteErr.value = '结束时间必须晚于开始时间'; return }
  if (!m.rule_id && !m.host_id && !m.metric) { muteErr.value = '至少选择一个维度（规则/主机/指标）'; return }
  const body = { name: m.name, rule_id: m.rule_id || null, host_id: m.host_id || null,
                 metric: m.metric || '', start_at: m.start_at, end_at: m.end_at,
                 reason: m.reason, enabled: true }
  try {
    if (m.id) await api.put(`/api/monitor/mutes/${m.id}`, body)
    else await api.post('/api/monitor/mutes', body)
    muteEdit.value = null
    await loadMutes()
  } catch (e: any) { muteErr.value = e.message }
}
async function delMute(m: any) {
  await api.del(`/api/monitor/mutes/${m.id}`)
  await loadMutes()
}

// ---- AI 事件分析（告警风暴聚合根因） ----
const incidents = ref<any[]>([])
const incDetail = ref<any>(null)
const incBusy = ref(false)

async function loadIncidents() {
  try { incidents.value = await api.get('/api/incidents?limit=20') } catch { incidents.value = [] }
}
async function analyzeNow() {
  incBusy.value = true
  try {
    const r = await api.post('/api/incidents/analyze?minutes=60', {})
    await loadIncidents()
    incDetail.value = await api.get(`/api/incidents/${r.id}`)
  } catch (e: any) { alert('分析失败：' + (e.message || e)) }
  finally { incBusy.value = false }
}
async function openIncident(inc: any) {
  try { incDetail.value = await api.get(`/api/incidents/${inc.id}`) }
  catch (e: any) { alert('加载失败：' + (e.message || e)) }
}
async function delIncident(inc: any) {
  if (!confirm(`删除事件 #${inc.id}？`)) return
  await api.del(`/api/incidents/${inc.id}`)
  incDetail.value = null
  await loadIncidents()
}

const tab = ref<'hosts' | 'rules' | 'stats' | 'alerts' | 'delivery'>('hosts')
const ruleTab = ref<'rules' | 'maint' | 'mutes' | 'templates'>('rules')
const notifyTab = ref<'log' | 'diag'>('log')
const firingCount = computed(() => overview.value.reduce((s, h) => s + (Number(h.firing_alerts) || 0), 0))
const diagnosticHours = ref(24)
const deliveryChannel = ref<{id:number, name:string, hours:number}>()
function openDelivery(id:number, name:string) {
  deliveryChannel.value = {id, name, hours:diagnosticHours.value}
  tab.value = 'delivery'
  notifyTab.value = 'log'
  nextTick(() => monitorPage.value?.scrollTo({top:0}))
}
const queue = ref<InstanceType<typeof AlertQueue>>()
const monitorPage = ref<HTMLElement>()
function openAlerts() {
  if (tab.value === 'alerts') queue.value?.focusQueue()
  tab.value = 'alerts'
  nextTick(() => monitorPage.value?.scrollTo({ top: 0 }))
}
defineExpose({ focusQueue: openAlerts })

// ---- 告警分析 ----
const statsDays = ref(14)
const stats = ref<any>({ total: 0, status: { firing: 0, ack: 0, resolved: 0 },
  suppressed: 0, escalated: 0, trend: [], top_hosts: [], top_rules: [], top_metrics: [],
  mttr: { avg_minutes: null, max_minutes: null, resolved_count: 0, resolve_rate: null } })

const statsLoading = ref(false)
const statsError = ref(false)
let statsSeq = 0
async function loadStats() {
  const seq = ++statsSeq
  statsLoading.value = true
  statsError.value = false
  try {
    const data = await api.get(`/api/monitor/alert-stats?days=${statsDays.value}`)
    if (!data?.status || !data.mttr || !Array.isArray(data.trend) || !Array.isArray(data.top_hosts) || !Array.isArray(data.top_rules)) throw Error('invalid stats')
    if (seq === statsSeq) stats.value = data
  } catch {
    if (seq === statsSeq) statsError.value = true
  } finally {
    if (seq === statsSeq) statsLoading.value = false
  }
}
function openStats() { tab.value = 'stats'; loadStats() }
function setStatsDays(d: number) { statsDays.value = d; loadStats() }
const trendLabels = computed(() => stats.value.trend.map((t: any) => t.date.slice(5)))
const trendSeries = computed(() => [
  { name: '告警数', color: '#f87171', points: stats.value.trend.map((t: any) => t.total) },
  { name: '已恢复', color: '#09876b', points: stats.value.trend.map((t: any) => t.resolved) },
])
function barPct(count: number, arr: any[]): string {
  const max = Math.max(...arr.map((x: any) => x.count), 1)
  return Math.round(count / max * 100) + '%'
}
function fmtMttr(m: number): string {
  if (m < 1) return Math.round(m * 60) + '秒'
  if (m < 60) return Math.round(m) + '分'
  if (m < 1440) return (m / 60).toFixed(1) + '小时'
  return (m / 1440).toFixed(1) + '天'
}
const overview = ref<any[]>([])
const loading = ref(true)
const failedSection = ref('')
const rules = ref<any[]>([])
const selectedHost = ref<any>(null)
const metrics = ref<any[]>([])
const metricsLoading = ref(false)
const metricsFailed = ref(false)
const minutes = ref(60)
const chartView = ref<'pct' | 'net' | 'gpu'>('pct')
const busy = ref(false)
const showRuleForm = ref(false)
const channels = ref<any[]>([])
// ---- 通知模板 ----
const templates = ref<Record<string, any>>({})
const tplEdit = ref<any>(null)
const tplEditKind = ref('')
const tplEditTitle = ref('')
const tplEditBody = ref('')
const tplPreview = ref<any>(null)
const tplErr = ref('')
let previewTimer: any = null

async function loadTemplates() {
  try { templates.value = await api.get('/api/monitor/notify-templates') } catch { /* */ }
}
function editTpl(kind: string) {
  const t = templates.value[kind]
  if (!t) return
  tplEditKind.value = kind
  tplEdit.value = t
  tplEditTitle.value = t.title
  tplEditBody.value = t.body
  tplPreview.value = null; tplErr.value = ''
  previewTpl()
}
function insertVar(v: string) {
  tplEditBody.value += '{' + v + '}'
  previewTpl()
}
function previewTpl() {
  clearTimeout(previewTimer)
  previewTimer = setTimeout(async () => {
    tplErr.value = ''
    try {
      tplPreview.value = await api.post(`/api/monitor/notify-templates/${tplEditKind.value}/preview`,
        { title: tplEditTitle.value, body: tplEditBody.value })
    } catch (e: any) { tplErr.value = e.message }
  }, 300)
}
async function saveTpl() {
  try {
    await api.put(`/api/monitor/notify-templates/${tplEditKind.value}`,
      { title: tplEditTitle.value, body: tplEditBody.value })
    tplEdit.value = null
    await loadTemplates()
  } catch (e: any) { alert('保存失败：' + e.message) }
}
async function resetTpl(kind: string) {
  if (!confirm('恢复该模板为内置默认？')) return
  await api.put(`/api/monitor/notify-templates/${kind}`, { title: '', body: '' })
  await loadTemplates()
}
const ruleForm = ref<any>({ name: '', metric: 'cpu_percent', op: '>', threshold: 85, duration: 2, silence_minutes: 30, ai_diagnose: true, channelList: [] as string[], escalate_minutes: 0, escalate_max: 2, escalate_channels: '' })

function chanNames(idsStr: string): string {
  if (!idsStr) return ''
  return idsStr.split(',').map(id => channels.value.find(c => String(c.id) === id.trim())?.name || `#${id.trim()}`).join('、')
}

// ---- 智能基线 ----
const blState = ref<Record<number, any>>({})
async function loadBaselineStates() {
  if(!featEnabled('baseline'))return
  const states: Record<number, any> = {}
  await Promise.all(overview.value.map(async (h: any) => {
    try { states[h.host_id] = await api.get(`/api/baseline/${h.host_id}`) } catch { /* */ }
  }))
  blState.value = states
}
async function toggleBaseline(h: any) {
  const cur = blState.value[h.host_id] || {}
  const turningOn = !cur.enabled
  if (turningOn && !confirm(`开启「${h.name}」的智能基线？\n\n将学习近14天指标的分时习惯（每6小时自动重训），当 CPU/内存/负载/流量显著偏离自身习惯时告警——能抓到固定阈值抓不住的异常（如 CPU 平时5%突然40%）。\n\n数据不足时显示"学习中"，不会误报。`)) return
  try {
    await api.put(`/api/baseline/${h.host_id}`, {
      enabled: turningOn, sensitivity: cur.sensitivity || 4.0, channels: cur.channels || '',
    })
    if (turningOn) {
      // 立即触发一次学习（后台），提示用户
      api.post(`/api/baseline/${h.host_id}/train`, {}).catch(() => {})
    }
    blState.value[h.host_id] = { ...(blState.value[h.host_id] || {}), enabled: turningOn }
  } catch (e: any) { alert(e.message) }
}

const hasGpu = computed(() => metrics.value.some(m => m.gpu_percent != null && m.gpu_percent !== undefined))

const chartUnit = computed(() => chartView.value === 'net' ? 'KB/s' : '%')

// 横轴和最新采样共用时间戳，未标时区的采样按 UTC 解析。
const sampleTimes = computed(() => metrics.value.map(({ ts }) =>
  ts ? Date.parse(/(Z|[+-]\d{2}:?\d{2})$/i.test(ts) ? ts : ts + 'Z') : NaN
))
const latestSample = computed(() => {
  const latest = sampleTimes.value.reduce((max, t) => t > max ? t : max, 0)
  return latest ? new Date(latest).toLocaleString('zh-CN', { hour12: false }) : ''
})
const chartLabels = computed(() => sampleTimes.value.map(t =>
  Number.isFinite(t) ? new Date(t).toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', hour12: false }) : ''
))

const chartSeries = computed(() => {
  if (chartView.value === 'net') {
    return [
      { name: '流入 KB/s', color: '#09876b', points: metrics.value.map(m => m.net_rx_kb) },
      { name: '流出 KB/s', color: '#f472b6', points: metrics.value.map(m => m.net_tx_kb) },
    ]
  }
  if (chartView.value === 'gpu') {
    return [
      { name: 'GPU利用率%', color: '#4ade80', points: metrics.value.map(m => m.gpu_percent) },
      { name: '显存%', color: '#facc15', points: metrics.value.map(m => m.gpu_mem_percent) },
      { name: '温度°C', color: '#f87171', points: metrics.value.map(m => m.gpu_temp) },
    ]
  }
  return [
    { name: 'CPU%', color: '#2662cf', points: metrics.value.map(m => m.cpu) },
    { name: '内存%', color: '#7650be', points: metrics.value.map(m => m.mem) },
    { name: '磁盘%', color: '#c27717', points: metrics.value.map(m => m.disk) },
  ]
})

function fmtNet(kb: number | null | undefined): string {
  if (kb == null) return '-'
  if (kb >= 1048576) return (kb / 1048576).toFixed(1) + ' GB/s'
  if (kb >= 1024) return (kb / 1024).toFixed(1) + ' MB/s'
  return Math.round(kb) + ' KB/s'
}

let loadSeq = 0
async function load() {
  const seq = ++loadSeq
  loading.value = true
  let section = '主机列表'
  try {
    const hosts = await api.get('/api/monitor/overview')
    if (seq !== loadSeq) return
    overview.value = hosts
    if (selectedHost.value) void selectHost(selectedHost.value.host_id)
    section = '告警规则'
    const nextRules = await api.get('/api/monitor/rules')
    if (seq !== loadSeq) return
    rules.value = nextRules
    failedSection.value = ''
  } catch {
    if (seq === loadSeq) failedSection.value = section
    return
  } finally {
    if (seq === loadSeq) loading.value = false
  }
  try {
    const rows = canManage.value ? await api.get('/api/monitor/channels') : []
    if (seq === loadSeq) channels.value = rows.map((c:any) => ({
      id:c.id, name:notificationText(c.name), kind:c.kind, msg_type:c.msg_type, enabled:c.enabled,
      has_secret:c.has_secret, extra:{has_sk:c.extra?.has_sk}
    }))
  } catch { if (seq === loadSeq) channels.value = [] }
  if (seq !== loadSeq) return
  loadTemplates()
  loadMaints()
  loadMutes()
  loadIncidents()
  try { allHosts.value = await api.get('/api/hosts') } catch { /* */ }
  if (seq === loadSeq) loadBaselineStates()
}

function selectHost(id: number) {
  const host = overview.value.find(h => h.host_id === id)
  const changed = selectedHost.value?.host_id !== host?.host_id
  selectedHost.value = host || null
  return loadMetrics(changed)
}

let metricsSeq = 0
async function loadMetrics(reset = false) {
  // 切换主机或时段立即清空旧图，同一范围后台刷新时则保留上次成功的曲线。
  const seq = ++metricsSeq
  if (reset) {
    metrics.value = []
    metricsFailed.value = false
  }
  metricsLoading.value = !!selectedHost.value
  if (!selectedHost.value) return
  try {
    const rows = await api.get(`/api/monitor/metrics/${selectedHost.value.host_id}?minutes=${minutes.value}`)
    if (seq !== metricsSeq) return
    metrics.value = rows
    metricsFailed.value = false
    if (chartView.value === 'gpu' && !hasGpu.value) chartView.value = 'pct'
  } catch {
    if (seq === metricsSeq) metricsFailed.value = true
  } finally {
    if (seq === metricsSeq) metricsLoading.value = false
  }
}

async function collectNow() {
  busy.value = true
  try { await api.post('/api/monitor/collect-now'); void queue.value?.reload(); await load() } catch (e: any) { alert(e.message) }
  finally { busy.value = false }
}

async function saveRule() {
  const { channelList, ...rest } = ruleForm.value
  await api.post('/api/monitor/rules', {
    ...rest, host_ids: '', channels: channelList.join(','), enabled: true,
  })
  showRuleForm.value = false
  ruleForm.value = { name: '', metric: 'cpu_percent', op: '>', threshold: 85, duration: 2, silence_minutes: 30, ai_diagnose: true, channelList: [], escalate_minutes: 0, escalate_max: 2, escalate_channels: '' }
  await load()
}

async function delRule(id: number) {
  if (!confirm('删除该告警规则？')) return
  await api.del(`/api/monitor/rules/${id}`)
  await load()
}

const metricName = (m: string) => {
  if (m.startsWith('baseline_')) return '基线 · ' + ({ cpu_percent: 'CPU%', mem_percent: '内存%', load1: '负载', net_rx_kb: '流入KB/s', net_tx_kb: '流出KB/s' }[m.slice(9)] || m.slice(9))
  return ({ cpu_percent: 'CPU%', mem_percent: '内存%', disk_percent: '磁盘%', load1: '负载', net_rx_kb: '流入KB/s', net_tx_kb: '流出KB/s', gpu_percent: 'GPU%', gpu_mem_percent: '显存%', gpu_temp: 'GPU温度°C' }[m] || m)
}
const fmt = (t: string) => t ? new Date(t + 'Z').toLocaleString('zh-CN', { hour12: false }) : '-'

let timer: number | undefined
let active = false
function refreshTab() {
  if (!active) return
  if (tab.value === 'hosts' || tab.value === 'rules') void load()
  else if (tab.value === 'stats') void loadStats()
}
watch(tab, (current, prev) => {
  if (prev === 'delivery') deliveryChannel.value = undefined
  if ((current === 'hosts' || current === 'rules') && (prev === 'alerts' || prev === 'stats' || prev === 'delivery' || prev === 'diagnostics')) refreshTab()
})
onActivated(() => {
  active = true
  nextTick(refreshTab)
  timer = window.setInterval(() => {
    if (active && !document.hidden && !loading.value && (tab.value === 'hosts' || tab.value === 'rules')) void load()
  }, 30000)
})
function pause() {
  active = false
  window.clearInterval(timer)
  loadSeq++; statsSeq++; metricsSeq++
  loading.value = false
  metricsLoading.value = false
}
onDeactivated(pause)
onBeforeUnmount(pause)
</script>

<style scoped>
.top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px; }
.top div { display: flex; flex-wrap: wrap; gap: 8px; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 14px; margin-bottom: 18px; }
.host-card { cursor: pointer; transition: all .15s; }
.host-card:hover { border-color: var(--neon); }
.host-card.firing { border-color: rgba(248,113,113,.5); box-shadow:none; }
.hc-head { display: flex; align-items: center; gap: 8px; margin-bottom: 4px; }
.hc-ip { font-size: 11.5px; margin-bottom: 12px; }
.blink { animation: blink 1.6s infinite; }
@keyframes blink { 50% { opacity: .5; } }
.gauges { display: flex; gap: 12px; align-items: center; }
.gauge-num { text-align: center; }
.gn-label { font-size: 11px; }
.gn-val { font-size: 17px; font-weight: 600; color: var(--text); }
.net-num .net-val { font-size: 11.5px; font-weight: 500; color: var(--green); font-family: Consolas, monospace; }
.gpu-row { margin-top: 10px; padding-top: 10px; border-top: 1px dashed var(--border); }
.gpu-mem-val { font-size: 13px; color: var(--green); }
.temp-hot { color: var(--red, var(--red)); }
.view-sw { margin-left: auto; display: flex; gap: 4px; }
.view-sw a { padding: 3px 12px; border-radius: 6px; cursor: pointer; font-size: 12px; color: var(--text-dim); border: 1px solid var(--border); }
.view-sw a.on { color: var(--neon); border-color: rgba(36,91,205,.4); background: var(--neon-dim); }
.chart-card { margin-bottom: 18px; }
.chart-card h3 { font-size: 14px; margin-bottom: 10px; display: flex; align-items: center; gap: 10px; }
.mini-sel { padding: 3px 8px; font-size: 12px; }
.sec { font-size: 15px; margin: 18px 0 10px; color: var(--text); }
.small { font-size: 11.5px; }
.diag { max-width: 300px; }
.diag-text { font-size: 11.5px; color: var(--purple); }
.mini { padding: 3px 10px; font-size: 12px; }
.empty { text-align: center; padding: 26px !important; }
.empty-card { padding: 40px; text-align: center; }
.rule-top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
.rule-top h3 { font-size: 15px; }
/* ---- 通知模板 ---- */
.tpl-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 8px; }
.tpl-item { border: 1px solid var(--border); border-radius: 9px; padding: 8px 12px; }
.tpl-item.custom { border-color: rgba(83,101,181,.45); background: rgba(83,101,181,.05); }
.tpl-head { display: flex; align-items: center; gap: 7px; font-size: 13px; flex-wrap: wrap; }
.tpl-head .right { margin-left: auto; display: flex; gap: 5px; }
.tpl-title { margin-top: 5px; word-break: break-all; line-height: 1.5; }
.var-chip { display: inline-block; padding: 1px 8px; margin: 2px 3px; border: 1px solid var(--border);
  border-radius: 10px; cursor: pointer; font-size: 11px; color: var(--text-dim); }
.var-chip:hover { border-color: var(--neon); color: var(--neon); background: var(--neon-dim); }
.mask { position: fixed; inset: 0; background: rgba(5,8,15,.75); display: flex;
  align-items: center; justify-content: center; z-index: 50; }
.mask .modal { width: 620px; max-width: 94vw; max-height: 90vh; overflow-y: auto; padding: 22px; }
.mask .modal h3 { margin-bottom: 10px; font-size: 15px; }
.fld { display: flex; flex-direction: column; gap: 5px; font-size: 12.5px; color: var(--text-dim); margin-bottom: 11px; }
.fld input, .fld textarea { background: var(--panel); border: 1px solid var(--control); color: var(--text);
  border-radius: 6px; padding: 7px 10px; font-size: 13px; }
.tpl-preview { border: 1px solid var(--border); border-radius: 9px; padding: 10px 12px; background: var(--bg-soft); }
.pv-title { font-size: 13.5px; font-weight: 600; margin: 6px 0; }
.pv-body { font-size: 12px; color: var(--text-dim); white-space: pre-wrap; word-break: break-all; margin: 0; line-height: 1.7; }
.modal-actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 14px; }
.mini.danger { color: var(--red); }
.tag.purple { background: rgba(83,101,181,.15); color: var(--purple); }
/* ---- 告警分析 ---- */
.tab-on { border-color: var(--neon) !important; color: var(--neon) !important; background: var(--neon-dim) !important; }
.days-pick { margin-left: 10px; font-size: 11px; font-weight: 400; }
.days-pick a { margin-left: 6px; padding: 1px 8px; border: 1px solid var(--border); border-radius: 10px;
  cursor: pointer; color: var(--text-dim); }
.days-pick a.on { border-color: var(--neon); color: var(--neon); background: var(--neon-dim); }
.stat-kpis { display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 14px; }
.sk { border: 1px solid var(--border); border-radius: 9px; padding: 8px 16px; text-align: center;
  display: flex; flex-direction: column; gap: 2px; min-width: 88px; }
.sk b { font-size: 19px; }
.sk span { font-size: 10.5px; }
.sk .red { color: var(--red); } .sk .yellow { color: var(--yellow); }
.sk .green { color: var(--green); } .sk .purple { color: var(--purple); } .sk .orange { color: var(--yellow); }
.stat-cols { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-top: 12px; align-items: start; }
.bar-row { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; font-size: 12.5px; }
.bar-rank { width: 18px; text-align: center; color: var(--text-dim); font-size: 11px; }
.bar-name { width: 130px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.bar-track { flex: 1; height: 10px; background: var(--border); border-radius: 5px; overflow: hidden; }
.bar-fill { height: 100%; background: linear-gradient(90deg, var(--red), #ef4444); border-radius: 5px; transition: width .5s; }
.bar-fill.purple { background: linear-gradient(90deg, var(--purple), #7c3aed); }
.bar-num { width: 34px; text-align: right; }
.stat-tip { margin-top: 10px; line-height: 1.6; }
.tag.blue { background: rgba(96,165,250,.15); color: var(--neon); }
.maint-active td { background: rgba(83,101,181,.06); }
.maint-time { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.fld select[multiple] { background: var(--panel); border: 1px solid var(--control); color: var(--text); border-radius: 6px; padding: 6px; }
.err { color: var(--red); font-size: 12.5px; margin-top: 8px; }
.rule-form { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; padding: 12px; background: var(--bg-soft); border-radius: 10px; margin-bottom: 12px; }
.rule-form input, .rule-form select { padding: 6px 10px; }
.chk { display: flex; align-items: center; gap: 5px; font-size: 12.5px; color: var(--text-dim); }
.tag.orange { background: rgba(251,146,60,.15); color: var(--yellow); }
.bl-switch { margin-left: auto; font-size: 10.5px; padding: 2px 8px; border-radius: 10px; cursor: pointer;
  border: 1px solid var(--border); color: var(--text-dim); user-select: none; }
.bl-switch:hover { border-color: rgba(83,101,181,.5); color: var(--purple); }
.bl-switch.on { background: rgba(83,101,181,.15); border-color: rgba(83,101,181,.5); color: var(--purple); }
.chan-form input[type=password] { font-family: Consolas, monospace; }.sel-sm { background: var(--bg-soft); border: 1px solid var(--border); color: var(--text); border-radius: 6px; padding: 3px 8px; font-size: 12px; }
.sms-extra { margin-top: -6px; border-left: 3px solid #2563eb; padding-left: 10px; }
.inc-item { padding: 9px 12px; margin-bottom: 8px; background: var(--bg-soft);
  border-radius: 8px; border-left: 3px solid var(--neon); cursor: pointer; }
.inc-item:hover { border-left-color: var(--yellow); }
.inc-head { display: flex; align-items: center; gap: 8px; font-size: 12.5px; flex-wrap: wrap; }
.inc-summary { font-size: 12px; margin-top: 5px; color: var(--text-dim); }
.inc-modal { max-width: 680px; width: 92vw; max-height: 84vh; overflow-y: auto; }
.inc-sec { margin-bottom: 12px; }
.inc-sec b { font-size: 13px; display: block; margin-bottom: 4px; color: var(--neon); }
.inc-sec p { font-size: 12.5px; margin: 0; line-height: 1.7; }
.inc-pre { font-size: 12px; line-height: 1.7; white-space: pre-wrap; word-break: break-word;
  background: var(--bg-soft); padding: 10px 12px; border-radius: 8px; margin: 0;
  font-family: inherit; }
@media(max-width:840px){.top{flex-wrap:wrap;gap:10px}.top div{gap:6px}.top button{font-size:12px;padding:7px 9px}}
</style>
