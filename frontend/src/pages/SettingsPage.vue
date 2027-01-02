<template>
  <div class="page">
    <transition name="toast-fade">
      <div v-if="msg" :class="['msg-toast', msgOk ? 'ok' : 'err']">{{ msg }}</div>
    </transition>
    <div class="ws-head">
      <div class="ws-title">
        <h2>系统设置</h2>
        <span v-if="tabName" class="ws-pill">{{ tabName }}</span>
        <span v-if="subtitle" class="ws-sub">{{ subtitle }}</span>
      </div>
    </div>
    <div class="settings-shell">
    <nav class="tabs8" aria-label="系统设置">
      <section v-for="group in settingsGroups" :key="group.name" :aria-label="group.name">
        <h3>{{ group.name }}</h3>
        <button v-for="item in group.items" :key="item.id" :aria-pressed="panel===item.id" :class="{chosen:panel===item.id}" @click="panel=item.id">
          <UiIcon :name="settingsIcons[item.id]" :size="16"/><span>{{ item.name }}{{ item.id===0&&dirty?' · 未保存':'' }}</span>
        </button>
      </section>
    </nav>
    <div class="settings-detail">
    <DutyContacts v-if="panel===9" :demo="demo" @open="$emit('navigate','duty')"/>
    <AlertSettings v-if="panel===7"/>
    <ExpertSupport v-if="panel===8"/>
    <SelfCheckPage v-if="panel===11 && !freePackage && !demo && platformOwner() && featEnabled('selfcheck')" class="ws-embedded"/>
    <DeployPage v-if="panel===12 && !freePackage && !demo && platformOwner() && featEnabled('smart_deploy')" class="ws-embedded"/>
    <DeliveryPage v-if="panel===13 && !freePackage && !demo && platformOwner() && featEnabled('work_orders')" class="ws-embedded"/>
    <section class="models-demo card" v-if="demo&&panel===0">
      <div class="card-head">
        <b>模型与路由</b>
        <span class="tag cyan">只读样例</span>
        <button class="btn sm" @click="panel=6">查看 AI 服务</button>
      </div>
      <p class="dim small">自建实例可在此配置云端或内网模型端点、保存密钥，并分别指定规划与轻量任务路由。</p>
      <div class="ws-grid-2 demo-model-grid">
        <article class="demo-model-card">
          <span class="tag purple">规划模型</span>
          <strong>本地模型 · 推理</strong>
          <p class="dim small">用于复杂分析、任务规划、工具调用和重点故障诊断。</p>
        </article>
        <article class="demo-model-card">
          <span class="tag orange">轻量模型</span>
          <strong>自备接口 · 通用</strong>
          <p class="dim small">用于日常问答、日志摘要、告警初诊和轻量分析。</p>
        </article>
      </div>
      <p class="dim small">体验站不接受密钥，也不会调用真实模型。模型用量与账户费用请在 AI 服务中查看。</p>
    </section>
    <GatewayAccount v-if="demo&&panel===6" :config="{endpoints:[],version:'preview'}"/>
    <GatewayAccount v-else-if="!demo&&panel===6&&platformOwner()&&cfg&&!loadError" :config="cfg" @setup="startGateway" @models="panel=0"/>
    <p v-if="panel===6&&loadError" class="warn8">配置读取失败 <button @click="reloadConfig">重新加载</button></p>
    <Editions @support="panel=8" v-if="panel===5" :owner="demo?!!versionAuth.user?.demo_owner:platformOwner()" :request="communityRequest" @notice="notice" />
    <dialog ref="legal" class="license-doc"><button @click="legal?.close()">关闭</button><div>{{ policy==='terms'?terms:privacy }}</div></dialog>
    <p class="warn8" v-if="loadError&&panel===0">{{loadError}} <button @click="reloadConfig">重新加载</button></p>
    <p class="warn8" v-if="panel===2&&!ret">保留策略尚未加载成功 <button @click="loadRet">重新加载</button></p>
    <p class="warn8" v-if="!freePackage&&panel===3&&!shopReady">充值配置尚未加载成功 <button @click="loadShop">重新加载</button></p>
    <p class="warn8" v-if="panel===4&&!usage">用量统计尚未加载成功 <button @click="loadUsage()">重新加载</button></p>

    <div class="wrap">
      <!-- 模型与路由概览条 -->
      <div v-if="panel===0&&!demo&&platformOwner()&&cfg" class="ws-strip settings-strip">
        <div><span>已接入端点</span><b>{{ cfg.endpoints.length }}</b></div>
        <div :class="cfg.resolved.planner.ready ? 'green' : 'warn'"><span>规划路由</span><b>{{ cfg.resolved.planner.ready ? '已就绪' : '待完善' }}</b></div>
        <div :class="cfg.resolved.worker.ready ? 'green' : 'warn'"><span>轻量路由</span><b>{{ cfg.resolved.worker.ready ? '已就绪' : '待完善' }}</b></div>
        <div class="strip-acts">
          <button class="btn sm" @click="panel=6">AI 服务</button>
          <button class="btn sm" @click="panel=4">用量统计</button>
        </div>
      </div>

      <!-- 端点列表 -->
      <div class="card" v-if="panel===0&&cfg">
        <div class="card-head">
          <b>模型端点</b>
          <span class="dim small">可添加多个端点（云端 + 内网本地混用），规划/轻量任务可分别走不同端点</span>
          <button class="btn primary sm" @click="openEp()">＋添加端点</button>
        </div>
        <div class="ep-list">
          <div v-for="ep in cfg.endpoints" :key="ep.id" class="ep-row"
               :class="{ active: isRouted(ep.id) }">
            <div class="ep-main">
              <div class="ep-name">
                {{ ep.name || ('端点' + ep.id) }}
                <span v-if="ep.is_local" class="tag green">内网·免Key</span>
                <span v-else-if="ep.has_key" class="tag cyan">Key {{ ep.api_key_masked }}</span>
                <span v-else class="tag red">缺Key</span>
                <span v-if="cfg.routing.planner_ep === ep.id" class="tag purple">规划</span>
                <span v-if="cfg.routing.worker_ep === ep.id" class="tag orange">轻量</span>
                <span v-if="ep.key_schedule?.scheduled" class="tag purple"
                      :title="'定时切换Key，当前生效：' + (ep.key_schedule.active_label || '默认')">
                  ⏰ 定时Key · {{ ep.key_schedule.active_label || '默认' }}（北京 {{ ep.key_schedule.now_bj }}）
                </span>
              </div>
              <div class="ep-url mono dim">{{ ep.base_url }}</div>
              <div class="ep-model dim">默认模型：<span class="mono">{{ ep.model || '（未设置）' }}</span></div>
            </div>
            <div class="ep-acts">
              <button class="btn sm" @click="testEp(ep)" :disabled="busy">测试</button>
              <button class="btn sm" @click="fetchModels(ep)" :disabled="busy">拉模型</button>
              <button class="btn sm" @click="openEp(ep)">编辑</button>
              <button class="btn sm danger" @click="delEp(ep)" :disabled="busy||isRouted(ep.id)||cfg.endpoints.length<=1" :title="isRouted(ep.id)?'先调整路由再删除':''">删除</button>
            </div>
          </div>
          <div v-if="!cfg.endpoints.length" class="dim empty">
            还没有端点。点「添加端点」接入大模型——支持阿里云百炼、OpenAI、OpenRouter 等云端 API，也支持内网 Ollama / vLLM / Xinference（无需 Key，平台可全离线运行）。
          </div>
        </div>
        <div v-if="modelsOf" class="models-list dim">
          「{{ modelsOf.name }}」可用模型（{{ modelsOf.list.length }}），点击设为该端点默认模型：
          <span class="tag cyan" v-for="m in modelsOf.list" :key="m" @click="setEpModel(modelsOf, m)">{{ m }}</span>
        </div>
      </div>

      <!-- 分级路由 -->
      <div class="card" v-if="panel===0&&cfg">
        <div class="card-head"><b>分级路由</b>
          <span class="dim small">对话/规划用强模型，告警初诊/摘要用轻量模型省成本；本地部署可两档同模型</span>
        </div>
        <div v-if="dirty" class="delta8">
          <b>待保存的路由变更</b><p v-for="d in changes" :key="d">{{d}}</p>
          <button @click="rt={...cfg.routing}" :disabled="busy">撤销修改</button>
        </div>
        <div class="routing">
          <div class="rt-row">
            <span class="rt-name">规划 <em class="dim">AI 对话、命令规划、工具调用</em></span>
            <div class="rt-pick">
              <select v-model.number="rt.planner_ep" @change="onRtEpChange('planner')">
                <option v-for="ep in cfg.endpoints" :key="ep.id" :value="ep.id">{{ ep.name || ('端点' + ep.id) }}</option>
              </select>
              <input v-model="rt.planner_model" class="mono grow" list="planner-models" placeholder="模型名" />
              <datalist id="planner-models">
                <option v-for="m in modelsOf && modelsOf.id === rt.planner_ep ? modelsOf.list : []" :key="m" :value="m" />
              </datalist>
            </div>
            <div class="rt-status" :class="cfg.resolved.planner.ready ? 'ok' : 'err'">
              {{ cfg.resolved.planner.ready ? '配置完整' : '配置不完整' }}
              <span class="dim small">{{ cfg.resolved.planner.ep_name }} · {{ cfg.resolved.planner.model }}</span>
            </div>
          </div>
          <div class="rt-row">
            <span class="rt-name">轻量 <em class="dim">告警 AI 初诊、摘要等简单任务</em></span>
            <div class="rt-pick">
              <select v-model.number="rt.worker_ep" @change="onRtEpChange('worker')">
                <option v-for="ep in cfg.endpoints" :key="ep.id" :value="ep.id">{{ ep.name || ('端点' + ep.id) }}</option>
              </select>
              <input v-model="rt.worker_model" class="mono grow" list="worker-models" placeholder="模型名" />
              <datalist id="worker-models">
                <option v-for="m in modelsOf && modelsOf.id === rt.worker_ep ? modelsOf.list : []" :key="m" :value="m" />
              </datalist>
            </div>
            <div class="rt-status" :class="cfg.resolved.worker.ready ? 'ok' : 'err'">
              {{ cfg.resolved.worker.ready ? '配置完整' : '配置不完整' }}
              <span class="dim small">{{ cfg.resolved.worker.ep_name }} · {{ cfg.resolved.worker.model }}</span>
            </div>
          </div>
          <div class="grid4">
            <label>Temperature
              <input v-model.number="rt.temperature" type="number" step="0.1" min="0" max="2" />
            </label>
            <label>Max Tokens
              <input v-model.number="rt.max_tokens" type="number" step="256" min="256" />
            </label>
            <div class="actions" style="grid-column:span 2">
              <button class="btn primary" @click="saveRouting" :disabled="busy||!dirty||!!loadError">保存路由</button>
            </div>
          </div>
        </div>
      </div>

      <!-- License -->
      <div v-if="!freePackage&&panel===3&&!lic.version" class="bar9">{{ licError||'读取授权中…' }}<button @click="loadLic">刷新授权</button></div>
      <div class="card" v-if="!freePackage&&panel===3&&lic.version">
        <div class="card-head">
          <b>License 授权</b>
          <span v-if="lic.license_status === 'valid'" class="tag green">已激活 · {{ lic.edition }}</span>
          <span v-else-if="lic.license_status === 'expired'" class="tag orange">已过期</span>
          <span v-else-if="lic.license_status === 'invalid'" class="tag red">无效</span>
          <span v-else-if="lic.license_status==='machine_mismatch'" class="tag red">机器不匹配</span>
          <span v-else class="tag cyan">社区版</span>
          <div class="head-right-acts">
            <button class="btn sm" @click="loadLic" :disabled="busy">刷新授权</button>
            <button class="btn sm" @click="showPricing = true">查看详细功能对比</button>
            <button class="btn sm" @click="panel=8">咨询专业运维</button>
          </div>
        </div>
        <div class="ws-kpis lic-kpis">
          <div class="ws-kpi blue">
            <small>当前版本</small>
            <b>{{ lic.license_status === 'valid' ? lic.edition : '社区版' }}</b>
            <span class="ws-kpi-sub">{{ lic.licensee || '默认授权' }}</span>
          </div>
          <div class="ws-kpi" :class="lic.max_hosts && lic.used_hosts >= lic.max_hosts ? 'warn' : 'green'">
            <small>已纳管资产</small>
            <b>{{ lic.used_hosts }} / {{ lic.max_hosts || '∞' }}</b>
            <progress v-if="lic.max_hosts" :value="lic.used_hosts" :max="lic.max_hosts" class="lic-progress"></progress>
            <span class="ws-kpi-sub">{{ !lic.max_hosts ? '不限数量' : lic.used_hosts >= lic.max_hosts ? '已达上限' : '剩余 ' + (lic.max_hosts - lic.used_hosts) + ' 台' }}</span>
          </div>
          <div class="ws-kpi" :class="lic.expiring_days != null ? 'warn' : ''">
            <small>有效期至</small>
            <b>{{ lic.license_status === 'valid' ? (lic.expires_at || '永久') : '—' }}</b>
            <span class="ws-kpi-sub">{{ lic.expiring_days != null ? (lic.expiring_days + ' 天后到期') : '按授权条款执行' }}</span>
          </div>
          <div class="ws-kpi" :class="lic.support_expired || (lic.support_days_left != null && lic.support_days_left <= 30) ? 'warn' : ''">
            <small>维保期至</small>
            <b>{{ lic.support_until || '未指定' }}</b>
            <span class="ws-kpi-sub">{{ lic.support_expired ? '维保已到期' : lic.support_days_left != null && lic.support_days_left <= 30 ? (lic.support_days_left + ' 天后到期') : '升级与原厂支持' }}</span>
          </div>
        </div>
        <div v-if="lic.license_status === 'valid'" class="lic-info">
          <div v-if="lic.whitelabelName" class="dim">白标品牌：<b>{{ lic.whitelabelName }}</b></div>
          <div class="lic-act">
            <button class="btn sm primary" @click="toggleLic()">更换 License</button>
            <button class="btn sm danger" :disabled="busy" @click="deactivate">停用（回社区版）</button>
          </div>
        </div>
        <div v-else class="lic-info">
          <div class="dim">当前按社区版额度管理，激活前可先校验授权内容。</div>
          <div class="lic-act">
            <button class="btn sm primary" @click="toggleLic()">{{ showLic ? '收起' : '激活 License' }}</button>
          </div>
        </div>
        <div v-if="showLic" class="lic-form">
          <div class="mc-row">
            <span class="dim small">本机机器码（购买时提供给签发方绑机）：</span>
            <code class="mono mc">{{ machineCode || '—' }}</code>
            <button class="btn sm" @click="copyMc" v-if="machineCode">复制</button>
          </div>
          <textarea v-model="licText" :disabled="busy" rows="3" autocomplete="off" spellcheck="false" style="-webkit-text-security:disc" placeholder="粘贴授权串，仅用于本次校验"></textarea>
          <button class="btn sm" @click="previewLic" :disabled="busy||!licText.trim()">校验授权</button>
          <div v-if="preview" class="bar9">
            <b>{{ preview.edition }} · {{ preview.licensee }}</b>
            <span>上限 {{ preview.max_hosts || '不限' }} · 有效期 {{ preview.expires_at || '永久' }} · 维保 {{ preview.support_until || '未指定' }}</span>
            <span v-if="preview.max_hosts&&preview.used_hosts>preview.max_hosts" class="problem9">当前已纳管 {{ preview.used_hosts }} 台，超过新额度，已阻止替换</span>
            <span v-if="preview.unchanged">此授权已生效，无需重复激活</span>
          <span v-else-if="preview.version!==lic.version" class="problem9">当前授权已变化，请刷新后再校验</span>
          <span v-else-if="!preview.exceeds">签名与适用范围校验通过，当前已纳管 {{preview.used_hosts}} 台</span>
          <button class="btn primary sm" @click="activate" :disabled="busy||preview.exceeds||preview.unchanged||preview.version!==lic.version">确认激活</button>
          </div>
          <p v-if="licError" class="problem9">{{ licError }}</p>
        </div>
      </div>

      <!-- 官方 Token 充值入口（对接运营方 One API / token 商店） -->
      <div class="card" v-if="!freePackage&&panel===3&&shopReady">
        <div class="card-head">
          <b>自定义外部商店链接</b>
          <span class="dim small">配置后，所有用户在 AI 控制台看到「购买 Token」引导；购买后把 Key 填回模型端点即用</span>
          <span :class="['tag', shop.enabled ? 'green' : 'gray']">{{ shop.enabled ? '已启用' : '未启用' }}</span>
        </div>
        <div class="shop-form">
          <label class="chk"><input type="checkbox" v-model="shopForm.enabled" /> 启用充值入口</label>
          <div class="shop-grid">
            <label class="fld">商店名称 <input v-model="shopForm.shop_name" placeholder="如：CNAIbot Token 商店" /></label>
            <label class="fld">商店 URL <input v-model="shopForm.shop_url" class="mono" placeholder="https://token.cnaibot.com（用户点击跳转购买）" /></label>
            <label class="fld">引导文案 <input v-model="shopForm.help_text" placeholder="该链接仅用于另行开设的外部商店" /></label>
            <label class="fld">备注（选填，如客服微信） <input v-model="shopForm.qr_note" placeholder="客服微信：xxx" /></label>
          </div>
          <div class="lic-act">
            <button class="btn sm primary" @click="saveShop" :disabled="busy">保存</button>
            <a v-if="shop.enabled && shop.shop_url" class="btn sm" :href="shop.shop_url" target="_blank" rel="noopener noreferrer">预览商店页 ↗</a>
          </div>
        </div>
      </div>

      <!-- 待审任务出站 webhook（微信审批通道，默认关闭） -->
      <div class="card" v-if="panel===1">
        <div class="card-head">
          <b>审批通知</b>
          <span :class="['tag', whLoadState === 'ok' ? (wh.enabled ? 'green' : 'gray') : (whLoadState === 'loading' ? 'gray' : 'red')]">{{ whLoadState === 'loading' ? '加载中…' : (whLoadState === 'error' ? '未知（加载失败）' : (wh.enabled ? '已启用' : '已关闭（默认）')) }}</span>
          <button class="btn sm" :disabled="busy" @click="refreshWh">重新加载通知设置</button>
        </div>
        <p class="dim small wh-desc">变更或高危任务进入待审批队列后，将通知发送到已配置的接收地址。审批仍需登录并校验权限。</p>
        <div class="shop-form">
          <div class="shop-grid">
            <label class="fld">接收地址<input v-model="whForm.url" autocomplete="new-password" type="password" :disabled="disableWh" class="mono" :placeholder="wh.enabled?'已配置，留空保持原地址':'输入完整的 HTTP(S) 地址'" /></label>
            <label class="fld">共享密钥 <input v-model="whForm.secret" autocomplete="new-password" :disabled="disableWh" type="password" class="mono" :placeholder="wh.has_secret ? '已配置（留空=不修改）' : '与接收端约定的共享密钥'" /></label>
          </div>
          <label class="chk" v-if="wh.enabled"><input type="checkbox" v-model="disableWh"/> 关闭审批通知</label>
          <div class="wh-foot">
            <span class="dim small">配置来源：{{ wh.config_source === 'settings' ? '设置页（保存后覆盖 env）' : '环境变量' }} · 投递失败后自动重试一次</span>
            <div class="lic-act">
              <button class="btn sm primary" @click="saveWh" :disabled="busy || !whLoaded">保存</button>
              <button class="btn sm" @click="testWh" :disabled="busy || !whLoaded || !wh.enabled||disableWh||!!whForm.url||!!whForm.secret">发送测试事件</button>
            </div>
          </div>
          <div v-if="whLoadState === 'error'" class="small" style="color:#e5484d">⚠ 配置加载失败，请刷新页面后再操作（未加载成功前禁止保存，避免误关闭线上通知）</div>
        </div>
      </div>

      <!-- 数据保留策略 -->
      <template v-if="ret&&panel===2">
        <div class="ws-strip settings-strip">
          <div :class="ret.enabled ? 'green' : ''"><span>自动清理</span><b>{{ ret.enabled ? '已启用' : '已停用' }}</b></div>
          <div><span>每日执行时间</span><b class="mono">{{ String(ret.hour).padStart(2,'0') }}:{{ String(ret.minute).padStart(2,'0') }}</b></div>
          <div><span>数据类别</span><b>{{ Object.keys(ret.tables || {}).length }}</b></div>
          <div v-if="ret.enabled" :class="ret.job_scheduled ? 'green' : 'warn'"><span>调度状态</span><b>{{ ret.job_scheduled ? '已排程' : '未排程' }}</b></div>
          <div v-if="ret.last_run"><span>上次清理</span><b>{{ ret.last_run.total_deleted }}</b></div>
        </div>
        <div class="ws-toolbar">
          <label class="chk"><input type="checkbox" v-model="retForm.enabled" /> 启用自动清理</label>
          <label class="dim small ret-time">执行时间
            <input type="number" min="0" max="23" v-model.number="retForm.hour" style="width:58px" /> :
            <input type="number" min="0" max="59" v-model.number="retForm.minute" style="width:58px" />
          </label>
          <label class="chk" title="SQLite 清理后回收文件空间（VACUUM 期间锁库，建议低峰）"><input type="checkbox" v-model="retForm.vacuum_after" /> 清理后 VACUUM（仅SQLite）</label>
          <div class="ws-spacer">
            <button class="btn sm" @click="previewRet" :disabled="retBusy">预览将清理</button>
            <button class="btn sm" @click="runRet" :disabled="retBusy||!retPreview?.total_expired" title="请先预览已保存策略的清理范围">立即清理</button>
            <button class="btn sm primary" @click="saveRet" :disabled="retBusy">保存配置</button>
          </div>
        </div>
        <div class="ws-table-card">
          <table class="ret-table">
            <thead><tr><th>数据类别</th><th>当前行数</th><th style="width:150px">保留天数</th><th style="width:80px">启用</th></tr></thead>
            <tbody>
              <tr v-for="(t, k) in ret.tables" :key="k">
                <td><b>{{ t.label }}</b> <span class="dim small mono">{{ t.table }}</span></td>
                <td class="mono">{{ t.rows >= 0 ? t.rows.toLocaleString() : '-' }}</td>
                <td><input type="number" :min="t.min_days" max="3650" v-model.number="retForm.tables[k].days" style="width:88px" />
                  <span class="dim small"> ≥{{ t.min_days }}</span></td>
                <td><input type="checkbox" v-model="retForm.tables[k].enabled" /></td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-if="retBusy || retMsg" class="ret-status-line">
          <span v-if="retBusy" class="dim small">执行中…</span>
          <span v-else class="small" :style="{color: retOk ? 'var(--green)' : 'var(--red)'}">{{ retMsg }}</span>
        </div>
        <div v-if="retPreview" class="ret-preview">
          <template v-if="retPreview.items.length">
            将清理 <b>{{ retPreview.total_expired.toLocaleString() }}</b> 行：
            <span v-for="(it, i) in retPreview.items" :key="i" class="tag cyan" style="margin:2px">{{ it.label }} ×{{ it.expired.toLocaleString() }}</span>
          </template>
          <span v-else class="dim">当前没有超过保留期的数据，无需清理</span>
        </div>
      </template>

      <!-- Token 用量 -->
      <template v-if="panel===4 && usage">
        <div class="ws-toolbar">
          <div class="ws-seg" role="group" aria-label="统计周期">
            <button type="button" :class="{ on: usageDays === 7 }" :aria-pressed="usageDays === 7" @click="loadUsage(7)">近 7 天</button>
            <button type="button" :class="{ on: usageDays === 30 }" :aria-pressed="usageDays === 30" @click="loadUsage(30)">近 30 天</button>
          </div>
          <div class="ws-spacer">
            <span class="dim small">按调用场景与模型档位聚合</span>
            <button class="btn sm" @click="loadUsage()">刷新</button>
          </div>
        </div>
        <div class="ws-kpis">
          <div class="ws-kpi blue">
            <small>总消耗 Token</small>
            <b>{{ usageTotal.toLocaleString() }}</b>
          </div>
          <div class="ws-kpi">
            <small>成功调用次数</small>
            <b>{{ usageCalls.toLocaleString() }}</b>
          </div>
          <div class="ws-kpi">
            <small>输入 / 输出 Token</small>
            <b class="kpi-compact">{{ usagePrompt.toLocaleString() }} / {{ usageCompletion.toLocaleString() }}</b>
          </div>
          <div class="ws-kpi" :class="usage.failed_calls > 0 ? 'red' : 'green'">
            <small>异常失败调用</small>
            <b>{{ usage.failed_calls }}</b>
          </div>
        </div>
        <div class="ws-table-card">
          <table>
            <thead><tr><th>场景</th><th>档位</th><th>模型</th><th>调用</th><th>输入</th><th>输出</th><th>合计</th></tr></thead>
            <tbody>
              <tr v-for="(u, i) in usage.by_caller" :key="i">
                <td><b>{{ callerName(u.caller) }}</b></td>
                <td><span :class="['tag', u.tier === 'planner' ? 'purple' : 'orange']">{{ u.tier }}</span></td>
                <td class="mono small">{{ u.model }}</td>
                <td class="mono">{{ u.calls }}</td>
                <td class="mono small">{{ u.prompt_tokens.toLocaleString() }}</td>
                <td class="mono small">{{ u.completion_tokens.toLocaleString() }}</td>
                <td class="mono small"><b>{{ u.total_tokens.toLocaleString() }}</b></td>
              </tr>
              <tr v-if="!usage.by_caller.length"><td colspan="7" class="dim empty">所选周期暂无 AI 调用记录</td></tr>
              <tr v-else class="total-row">
                <td colspan="6"><b>总计</b>（失败调用 {{ usage.failed_calls }} 次）</td>
                <td class="mono"><b>{{ usageTotal.toLocaleString() }}</b></td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-if="usage.by_day?.length" class="ws-table-card">
          <div class="card-head day-head"><b>按日消耗明细</b></div>
          <table>
            <thead><tr><th>日期</th><th>调用次数</th><th>消耗 Token</th></tr></thead>
            <tbody>
              <tr v-for="d in usage.by_day" :key="d.date">
                <td class="mono small">{{ d.date }}</td>
                <td class="mono">{{ d.calls }}</td>
                <td class="mono small"><b>{{ d.total_tokens.toLocaleString() }}</b></td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>

      <div class="card tips" v-if="!demo&&panel===0">
        <b>说明</b>
        <ul>
          <li>任何 OpenAI 兼容端点均可：阿里云百炼、OpenAI、OpenRouter、Ollama、vLLM、Xinference、LM Studio…</li>
          <li><b>内网/本机端点</b>（127.0.0.1、192.168.x、10.x、172.16-31.x）免 API Key，平台可全离线部署；本地模型需支持工具调用（如 qwen3、llama3.1）才能驱动 AI 控制台</li>
          <li>API Key 保存在服务器 <code>data/llm.json</code>，界面只显示掩码；编辑时留空 = 不修改</li>
          <li>使用中的端点必须先切换路由并保存，才能删除。更换已有密钥的接入地址时请新增端点。</li>
          <li>建议流程：添加端点 → 测试连通 → 拉模型列表选默认模型 → 设置路由 → 保存</li>
        </ul>
      </div>
    </div>

    <!-- 端点编辑弹窗 -->
    <div class="ws-modal-mask" v-if="showEp" @click.self="cancelEp">
      <div class="ws-modal ep-modal" role="dialog" aria-modal="true">
        <div class="ep-modal-head">
          <h3>{{ epForm.id ? '编辑端点' : '添加模型端点' }}</h3>
          <button type="button" class="ws-drawer-x" aria-label="关闭" @click="cancelEp">×</button>
        </div>
        <div class="presets">
          <span class="dim">快速填入：</span>
          <a v-for="p in presets" :key="p.name" class="preset" @click="applyPreset(p)">{{ p.name }}</a>
        </div>
        <label>名称<input v-model="epForm.name" placeholder="如：阿里云百炼 / Ollama本地" /></label>
        <label>Base URL（OpenAI 兼容）<input v-model="epForm.base_url" class="mono" placeholder="https://.../v1 或 http://127.0.0.1:11434/v1" />
          <em v-if="formIsLocal" class="ok-hint">检测到内网/本机地址：API Key 可留空</em>
        </label>
        <label>API Key<input v-model="epForm.api_key" type="password" class="mono"
            :placeholder="epForm.id ? (epForm.has_key ? '已配置（留空=不修改）' : '内网可留空') : 'sk-…（内网本地模型可留空）'" /></label>
        <label>默认模型<input v-model="epForm.model" class="mono" placeholder="如 qwen-plus / qwen3:8b" /></label>

        <!-- 定时切换 Key（分时配额场景） -->
        <div class="ks-box">
          <div class="ks-head">
            <label class="ks-toggle"><input type="checkbox" v-model="ksEnabled" /> 定时切换 API Key
              <em class="dim">按北京时间在不同时段用不同 Key（如夜间/日间分时配额），到点自动切换无需重启</em>
            </label>
          </div>
          <div v-if="ksEnabled" class="ks-list">
            <div v-for="(w, i) in epForm.key_schedule" :key="i" class="ks-row">
              <input type="time" v-model="w.from" class="mono tm" />
              <span class="dim">→</span>
              <input type="time" v-model="w.to" class="mono tm" />
              <input v-model="w.api_key" type="password" class="mono grow"
                     :placeholder="w.api_key_masked ? ('已配置（' + w.api_key_masked + '，留空=不改）') : 'sk-…'" />
              <input v-model="w.label" placeholder="标签(选填)" class="lb" />
              <button class="btn sm danger" @click="epForm.key_schedule.splice(i, 1)">删</button>
            </div>
            <button class="btn sm" @click="addKs">＋ 添加时间窗</button>
            <div class="dim ks-hint">跨天窗口（如 22:00→08:00）自动识别；首个命中的时间窗生效，未命中任何窗口时用上方默认 Key。建议配互补窗口覆盖全天。</div>
          </div>
        </div>

        <div class="dlg-act">
          <button class="btn" @click="testForm" :disabled="busy">测试连通</button>
          <button class="btn" @click="cancelEp">取消</button>
          <button class="btn primary" @click="saveEp" :disabled="busy">保存</button>
        </div>
      </div>
    </div>
    </div></div>
    <PricingModal v-if="showPricing" @close="showPricing = false" />
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, watch, onActivated, onDeactivated } from 'vue'
import { api } from '../api'
import { brand, fetchBrand } from '../brand'
import { fetchFeatures } from '../features'
import PricingModal from '../components/PricingModal.vue'
import UiIcon from '../components/UiIcon.vue'
import DutyContacts from '../components/DutyContacts.vue'
import AlertSettings from '../components/AlertSettings.vue'
import ExpertSupport from '../components/ExpertSupport.vue'
import GatewayAccount from '../components/GatewayAccount.vue'
import Editions from '../components/Editions.vue'
import SelfCheckPage from './SelfCheckPage.vue'
import DeployPage from './DeployPage.vue'
import DeliveryPage from './DeliveryPage.vue'
import terms from '../components/terms.txt?raw'
import privacy from '../components/privacy.txt?raw'
import { featEnabled, features as versionFeatures } from '../features'
import { auth as versionAuth, isPlatformAdmin as platformOwner } from '../auth'

defineEmits(['navigate'])

const cfg = ref<any>(null)
const demo = import.meta.env.MODE === 'demo'
const freePackage = demo || import.meta.env.MODE === 'community'
const legal = ref<HTMLDialogElement>(), policy = ref('terms')
function notice(id: string) { policy.value = id; legal.value?.showModal(); if (legal.value) legal.value.scrollTop = 0 }
function communityRequest(path: string, method = 'GET', body?: any) {
  return method === 'GET' ? api.get('/api/' + path) : api.post('/api/' + path, body)
}

const settingsTabs = computed(() => {
  const list = [{ id: 7, name: '告警通知' }, { id: 9, name: '值班联系' }]
  if (!demo && !platformOwner()) return list
  list.push({ id: 0, name: '模型与路由' }, { id: 6, name: 'AI 服务' })
  if (!demo) list.push({ id: 4, name: '用量统计' }, { id: 2, name: '数据保留' })
  if (!demo && featEnabled('team_jobs')) list.push({ id: 1, name: '审批通知' })
  list.push({ id: 8, name: '专业运维' })
  if (demo || versionFeatures.edition === 'community' && !versionFeatures.unlocked_by_env) list.push({ id: 5, name: '版本与授权' })
  if (!freePackage) list.push({ id: 3, name: list.some(x => x.id === 5) ? '商业授权' : '版本与授权' })
  if (!freePackage && !demo && platformOwner()) {
    if (featEnabled('selfcheck')) list.push({ id: 11, name: '平台自检' })
    if (featEnabled('smart_deploy')) list.push({ id: 12, name: '平台灰度发布' })
    if (featEnabled('work_orders')) list.push({ id: 13, name: '交付与升级验收' })
  }
  return list
})
const settingsIcons: Record<number, string> = { 7: 'bell', 9: 'duty', 1: 'mail', 0: 'chat', 6: 'cloud', 4: 'report', 2: 'disk', 8: 'info', 5: 'key', 3: 'lock', 11: 'selfcheck', 12: 'deploy', 13: 'report' }
const settingsGroups = computed(() => [
  { name: 'AI 与模型', ids: [0, 6, 4] },
  { name: '通知与协同', ids: [7, 1, 9] },
  { name: '授权与治理', ids: [5, 3, 2, 8] },
  { name: '平台运维与交付', ids: [11, 12, 13] },
].map(group => ({ name: group.name, items: group.ids.flatMap(id => settingsTabs.value.filter(t => t.id === id)) })).filter(group => group.items.length))

const PANEL_SUBTITLES: Record<number, string> = {
  0: '管理云端与本地大模型端点、API 密钥分时调度及规划/轻量双档路由。',
  6: '查询晋元网络 AI 网关账户余额、调用账单流水与兑换码充值。',
  4: '按调用场景、模型档位与日期追踪平台 AI Token 消耗与失败调用。',
  7: '配置飞书、企微、钉钉、邮件与短信渠道，并绑定监控告警收件范围。',
  1: '配置变更与高危作业进入待审批队列时的出站 Webhook 推送通知。',
  9: '查看当日轮值人员联系方式，排班表与替班在值班排班模块维护。',
  5: '查看版本能力矩阵、领取永久免费社区版离线授权或咨询商业版本。',
  3: '管理商业版 License 激活绑定、资产额度、维保期限及外部 Token 商店入口。',
  2: '设置监控指标、日志命中与审计记录的自动保留天数及定时清理窗口。',
  8: '生成标准化运维支持咨询单并对接原厂工程师专项排障或托管服务。',
  11: '对数据库、调度器、采集链路、备份策略与模型连通性执行健康体检。',
  12: '管理生产环境双实例高可用状态、发布预检、流量灰度、蓝绿切换与平台恢复点。',
  13: '核验部署环境、复制延迟、离线工具包校验值及双机升级演练档案。',
}

const panel = ref(demo || platformOwner() ? 0 : 7)
watch(settingsTabs, list => {
  if (list.length && !list.some(x => x.id === panel.value)) panel.value = list[0].id
}, { immediate: true })

const tabName = computed(() => {
  for (const g of settingsGroups.value) {
    const f = g.items.find((i: any) => i.id === panel.value)
    if (f) return f.name
  }
  return ''
})
const subtitle = computed(() => PANEL_SUBTITLES[panel.value] || '')

function settingsLink(e: Event) {
  const key = (e as CustomEvent).detail
  const map: Record<string, number> = {
    expert: 8, duty: 9, models: 0, gateway: 6, notify: 7,
    approval: 1, webhook: 1, retention: 2, usage: 4,
    edition: settingsTabs.value.some(x => x.id === 5) ? 5 : 3,
    selfcheck: 11, deploy: 12, delivery: 13,
  }
  const target = map[key] ?? (demo || platformOwner() ? 0 : 7)
  if (settingsTabs.value.some(x => x.id === target)) panel.value = target
}
onActivated(() => window.addEventListener('aibotops-settings', settingsLink))
onDeactivated(() => window.removeEventListener('aibotops-settings', settingsLink))

const loadError = ref(''), shopReady = ref(false), disableWh = ref(false)
const fields: Record<string, string> = { planner_ep: '规划端点', planner_model: '规划模型', worker_ep: '轻量端点', worker_model: '轻量模型', temperature: '温度', max_tokens: '最大输出' }
function showValue(k: string, v: any) { return k.endsWith('_ep') ? (cfg.value.endpoints.find((x: any) => x.id === v)?.name || '#' + v) : String(v ?? '') }
const changes = computed(() => cfg.value ? Object.keys(fields).filter(k => cfg.value.routing[k] !== rt.value[k]).map(k => fields[k] + ' · ' + showValue(k, cfg.value.routing[k]) + ' → ' + showValue(k, rt.value[k])) : [])
const dirty = computed(() => changes.value.length > 0)
const suffix = () => '?expected=' + encodeURIComponent(cfg.value.version || '')
function ready() {
  if (dirty.value || loadError.value || busy.value) { say(false, '请先完成路由编辑或重新加载配置'); return false }
  return true
}
function reloadConfig() {
  if (!dirty.value || confirm('重新加载将放弃当前路由草稿，是否继续？')) load()
}

const rt = ref<any>({})
const busy = ref(false)
const msg = ref('')
const msgOk = ref(true)
const showEp = ref(false)
const modelsOf = ref<any>(null)
const emptyEp = () => ({ id: 0, name: '', base_url: '', api_key: '', model: '', has_key: false,
  key_schedule: [] as any[] })
const epForm = ref<any>(emptyEp())
const ksEnabled = ref(false)

function addKs() {
  epForm.value.key_schedule.push({ from: '22:00', to: '08:00', api_key: '', label: '', api_key_masked: '' })
}

// License
const lic = ref<any>({ license_status: 'none', edition: 'community', max_hosts: 3, licensee: '', expires_at: '', expiring_days: null, whitelabelName: '' })
const showLic = ref(false)
const licText = ref('')
const machineCode = ref('')
const showPricing = ref(false)

// Token 充值入口
const shop = ref<any>({ enabled: false })
const shopForm = ref<any>({ enabled: false, shop_name: '', shop_url: '', help_text: '', qr_note: '' })
async function loadShop() {
  try {
    shop.value = await api.get('/api/token-shop')
    shopReady.value=true
    shopForm.value = { enabled: shop.value.enabled, shop_name: shop.value.shop_name || '',
      shop_url: shop.value.shop_url || '', help_text: shop.value.help_text || '', qr_note: shop.value.qr_note || '' }
  } catch { /* */ }
}
async function saveShop() {
  if (shopForm.value.enabled && !/^https?:\/\//.test(shopForm.value.shop_url || '')) {
    return say(false, '启用充值入口需填写有效的商店 URL')
  }
  busy.value = true
  try {
    shop.value = await api.put('/api/token-shop', shopForm.value)
    say(true, '✔ Token 充值入口已保存')
  } catch (e: any) { say(false, e.message) }
  finally { busy.value = false }
}

const licError=ref(''),preview=ref<any>(null)
function clearLicense(){licText.value='';preview.value=null;showLic.value=false}
function toggleLic(){if(showLic.value)clearLicense();else showLic.value=true}
watch(licText,()=>{preview.value=null;licError.value=''})
watch(panel,()=>clearLicense())
onDeactivated(clearLicense)
async function previewLic(){
 busy.value=true;licError.value='';preview.value=null
 const raw=licText.value.trim()
 try{const data=await api.post('/api/license/preview',{license:raw});if(licText.value.trim()===raw)preview.value=data}
 catch(e:any){licError.value=e.message}
 finally{busy.value=false}
}
async function loadLic() {
    clearLicense()
    licError.value=''
  try {
    const s = await api.get('/api/license/overview')
    lic.value = s
  } catch(e:any){lic.value={};licError.value=e.message;return}
  try {
    machineCode.value = (await api.get('/api/license/machine-code')).machine_code
  } catch { /* */ }
}

async function copyMc() {
  try { await navigator.clipboard.writeText(machineCode.value); say(true, '✔ 机器码已复制') }
  catch { prompt('手动复制机器码：', machineCode.value) }
}

async function activate() {
    if(!preview.value||preview.value.exceeds||preview.value.unchanged||preview.value.version!==lic.value.version||!confirm('确认应用已校验的授权？现有授权将被替换。'))return
  busy.value = true
  try {
    const receipt=await api.post('/api/license', { license: licText.value.trim(),expected:lic.value.version })
    showLic.value = false
    licText.value = ''
    await loadLic()
    if(lic.value.version!==receipt.version||lic.value.license_status!=='valid'||lic.value.edition!==receipt.edition)throw Error('激活已提交，请刷新确认授权状态')
    say(true, '授权已写入并回读确认')
    await fetchBrand(true)
    await fetchFeatures()
    document.title = brand.name
  } catch (e: any) { say(false, '✘ ' + e.message) }
  finally { busy.value = false }
}

async function deactivate() {
  if (!confirm('停用 License 回到社区版？超出的纳管资产不会被删除，但无法新增。')) return
  try {
    busy.value=true
      await api.del('/api/license?expected='+encodeURIComponent(lic.value.version))
    say(true, '已停用，回到社区版')
    await loadLic()
    await fetchBrand(true)
    await fetchFeatures()
    document.title = brand.name
  } catch (e: any) { say(false, '✘ ' + e.message) } finally{busy.value=false}
}

// Token 用量
const usage = ref<any>(null)
const usageDays = ref(7)
const usageTotal = computed(() => (usage.value?.by_caller || []).reduce((s: number, u: any) => s + u.total_tokens, 0))
const usageCalls = computed(() => (usage.value?.by_caller || []).reduce((s: number, u: any) => s + u.calls, 0))
const usagePrompt = computed(() => (usage.value?.by_caller || []).reduce((s: number, u: any) => s + u.prompt_tokens, 0))
const usageCompletion = computed(() => (usage.value?.by_caller || []).reduce((s: number, u: any) => s + u.completion_tokens, 0))
const callerName = (c: string) => ({ chat: 'AI 对话', alert_diag: '告警初诊', vuln_report: '漏洞报告', vuln_fix: '漏洞修复脚本', vuln_fix_regen: '修复脚本重生成', inspect_report: '巡检报告', llm_test: '连通测试' }[c] || c)
async function loadUsage(days = usageDays.value) {
  usageDays.value = days
  try { usage.value = await api.get('/api/settings/llm/usage?days=' + days) } catch { usage.value = null }
}

const presets = [
  { name: '晋元网络 · CNAIbot', base_url: 'https://www.cnaibot.com/api/v1', model: '' },
  { name: '阿里云百炼', base_url: 'https://dashscope.aliyuncs.com/compatible-mode/v1', model: 'qwen-plus' },
  { name: 'Ollama 本地', base_url: 'http://127.0.0.1:11434/v1', model: 'qwen3:8b' },
  { name: 'vLLM 内网', base_url: 'http://192.168.1.100:8000/v1', model: 'Qwen2.5-7B-Instruct' },
  { name: 'Xinference', base_url: 'http://127.0.0.1:9997/v1', model: 'qwen2.5-instruct' },
  { name: 'OpenRouter', base_url: 'https://openrouter.ai/api/v1', model: '' },
]

const isLocalUrl = (u: string) => {
  const m = (u || '').match(/^https?:\/\/([^/:]+)/)
  if (!m) return false
  const h = m[1].toLowerCase()
  return ['localhost', '127.0.0.1', '0.0.0.0'].includes(h) ||
    h.startsWith('192.168.') || h.startsWith('10.') || /^172\.(1[6-9]|2\d|3[01])\./.test(h)
}
const formIsLocal = computed(() => isLocalUrl(epForm.value.base_url))
const isRouted = (id: number) => cfg.value && (cfg.value.routing.planner_ep === id || cfg.value.routing.worker_ep === id)

let _msgTimer: any = null
function say(ok: boolean, text: string) {
  msgOk.value = ok; msg.value = text
  if (_msgTimer) clearTimeout(_msgTimer)
  _msgTimer = setTimeout(() => { msg.value = '' }, 4000)
}

async function load() {
  try {
    const r = await api.get('/api/settings/llm')
    cfg.value = r; rt.value = { ...r.routing }; loadError.value = ''
  } catch (e: any) { loadError.value = e.message || '配置读取失败' }
}

function startGateway(ep?: any) {
  if (!ready()) return
  panel.value = 0
  openEp(ep)
  if (!ep) applyPreset(presets[0])
}
function openEp(ep?: any) {
  if (!ready()) return
  if (ep) {
    const sched = (ep.key_schedule?.windows || []).map((w: any, index: number) =>
      ({ original_index: index, from: w.from, to: w.to, label: w.label, api_key: '', api_key_masked: w.api_key_masked }))
    epForm.value = { ...ep, api_key: '', key_schedule: sched,
      had_schedule: !!ep.key_schedule?.scheduled }
    ksEnabled.value = !!ep.key_schedule?.scheduled
  } else {
    epForm.value = emptyEp()
    ksEnabled.value = false
  }
  showEp.value = true
}

function cancelEp() { if (!busy.value) { showEp.value = false; epForm.value = emptyEp() } }
function applyPreset(p: any) {
  if (epForm.value.base_url !== p.base_url) {
    epForm.value.api_key = ''; epForm.value.key_schedule = []; ksEnabled.value = false
    epForm.value.model = ''
  }
  if (!epForm.value.name) epForm.value.name = p.name
  epForm.value.base_url = p.base_url
  if (p.model) epForm.value.model = p.model
}

async function testForm() {
  busy.value = true
  try {
    const r = await api.post('/api/settings/llm/test', {
      base_url: epForm.value.base_url, api_key: epForm.value.api_key, model: epForm.value.model })
    say(true, `✔ 连通成功：模型 ${r.model}，消耗 ${r.usage?.total_tokens ?? '-'} tokens`)
  } catch (e: any) { say(false, '✘ 连通失败：' + e.message) }
  finally { busy.value = false }
}

async function saveEp() {
  const f = epForm.value
  if (!f.base_url) return say(false, 'Base URL 必填')
  let ks: any[] | null = null
  if (ksEnabled.value) {
    const rows = f.key_schedule || []
    if (!rows.length) return say(false, '已开启定时切换 Key，请至少添加一个时间窗')
    for (const w of rows) {
      if (!w.from || !w.to) return say(false, '时间窗的起止时间必填')
      if (!w.api_key && !w.api_key_masked) return say(false, '新增时间窗必须填 API Key')
    }
    ks = rows.map((w: any) => ({ original_index: w.original_index, from: w.from, to: w.to, api_key: w.api_key || '', label: w.label || '' }))
  } else if (f.id && f.had_schedule) {
    ks = []
  }
  busy.value = true
  try {
    const payload: any = { name: f.name, base_url: f.base_url, api_key: f.api_key, model: f.model }
    if (ks !== null) payload.key_schedule = ks
    if (f.id) await api.put(`/api/settings/llm/endpoints/${f.id}` + suffix(), payload)
    else await api.post('/api/settings/llm/endpoints' + suffix(), payload)
    showEp.value = false; epForm.value = emptyEp()
    say(true, '✔ 端点已保存')
    await load()
  } catch (e: any) { say(false, e.message) }
  finally { busy.value = false }
}

async function testEp(ep: any) {
  busy.value = true
  try {
    const r = await api.post('/api/settings/llm/test', { endpoint_id: ep.id })
    say(true, `✔ 「${ep.name}」连通成功：模型 ${r.model}`)
  } catch (e: any) { say(false, `✘ 「${ep.name}」连通失败：${e.message}`) }
  finally { busy.value = false }
}

async function fetchModels(ep: any) {
  busy.value = true
  try {
    const r = await api.get(`/api/settings/llm/endpoints/${ep.id}/models`)
    modelsOf.value = { id: ep.id, name: ep.name, list: r.models }
    say(true, `✔ 「${ep.name}」拉到 ${r.models.length} 个模型`)
  } catch (e: any) { say(false, e.message); modelsOf.value = null }
  finally { busy.value = false }
}

async function setEpModel(mo: any, model: string) {
  if (!ready() || !confirm('确认调整默认模型为 ' + model + '？')) return
  try { await api.put('/api/settings/llm/endpoints/' + mo.id + suffix(), { model }) }
  catch (e: any) { say(false, e.message); return }
  say(true, `✔ 已将「${mo.name}」默认模型设为 ${model}`)
  await load()
}

async function delEp(ep: any) {
  if (!ready() || isRouted(ep.id)) return
  if (!confirm(`删除端点「${ep.name || ep.id}」？`)) return
  try {
    await api.del(`/api/settings/llm/endpoints/${ep.id}` + suffix())
    say(true, '已删除')
    await load()
  } catch (e: any) { say(false, e.message) }
}

function onRtEpChange(tier: string) {
  const epId = rt.value[`${tier}_ep`]
  const ep = cfg.value.endpoints.find((e: any) => e.id === epId)
  if (ep) rt.value[tier + '_model'] = ep.model
}
async function saveRouting() {
  if (!dirty.value || busy.value) return
  if (!rt.value.worker_model?.trim() || !rt.value.planner_model?.trim() || !Number.isInteger(rt.value.max_tokens) || rt.value.max_tokens < 256 || typeof rt.value.temperature !== 'number' || rt.value.temperature < 0 || rt.value.temperature > 2) return say(false, '请检查模型名、温度（0 到 2）和最大输出（至少 256）')
  if (!confirm('确认立即应用这些变更？\n' + changes.value.join('\n'))) return
  busy.value = true
  try {
    const saved = await api.put('/api/settings/llm/routing' + suffix(), rt.value)
    cfg.value.routing = saved; rt.value = { ...saved }
    await load()
    if (!loadError.value) say(true, '路由已保存')
  } catch (e: any) { say(false, e.message); loadError.value = e.message || '保存失败，原草稿已保留' }
  finally { busy.value = false }
}

onMounted(() => { if(demo||!platformOwner())return; load(); if(!freePackage){loadLic(); loadShop()} loadUsage(); loadRet(); loadWh() })

// ---- 待审任务出站 webhook（微信审批通道，默认关闭） ----
const wh = ref<any>({ enabled: false, url: '', url_masked: '', has_secret: false, config_source: 'env' })
const whForm = ref<any>({ url: '', secret: '' })
const whLoadState = ref<'loading' | 'ok' | 'error'>('loading')
const whLoaded = computed(() => whLoadState.value === 'ok')
function refreshWh() {
  if ((disableWh.value || whForm.value.url || whForm.value.secret) && !confirm('放弃尚未保存的通知设置？')) return
  loadWh()
}
async function loadWh() {
  if (!featEnabled('team_jobs')) return
  whLoadState.value = 'loading'
  try {
    wh.value = await api.get('/api/settings/exec-webhook')
    disableWh.value = false; whForm.value = { url: '', secret: '' }
    whLoadState.value = 'ok'
  } catch (e: any) {
    whLoadState.value = 'error'
    say(false, '✘ 待审通知配置加载失败：' + e.message + '（请刷新后再操作，未成功加载时不能保存）')
  }
}
async function saveWh() {
  if (!whLoaded.value) return say(false, '配置尚未加载成功，请刷新页面后再保存')
  const u = (whForm.value.url || '').trim()
  if (!disableWh.value && u && !/^https?:\/\//.test(u)) return say(false, 'Webhook URL 需以 http:// 或 https:// 开头')
  busy.value = true
  try {
    if (disableWh.value && !confirm('关闭后将清除已保存的接收地址和共享密钥。确认关闭审批通知？')) return
    if (!disableWh.value && !u && !whForm.value.secret) return say(false, '请先填写要修改的内容')
    if (!u && !disableWh.value && !wh.value.enabled) return say(false, '请填写接收地址')
    await api.put('/api/settings/exec-webhook', { expected: wh.value.version, disable: disableWh.value, keep_url: !disableWh.value && !u, url: disableWh.value ? '' : u, secret: disableWh.value ? '' : whForm.value.secret || '' })
    say(true, disableWh.value ? '待审通知已关闭' : '通知设置已更新')
    await loadWh()
  } catch (e: any) { say(false, e.message) }
  finally { busy.value = false }
}
async function testWh() {
  if (!confirm('确定向已保存的接收地址发送一条真实测试事件？')) return
  busy.value = true
  try {
    const r = await api.post('/api/settings/exec-webhook/test', {})
    if (r.ok) say(true, `✔ 测试事件已送达（尝试 ${r.attempts} 次）`)
    else say(false, `✘ 测试失败：${r.error || '接收端无响应'}（尝试 ${r.attempts} 次）`)
  } catch (e: any) { say(false, '✘ 测试失败：' + e.message) }
  finally { busy.value = false }
}

// ---- 数据保留策略 ----
const ret = ref<any>(null)
const retForm = ref<any>({ enabled: true, hour: 3, minute: 30, vacuum_after: false, tables: {} })
const retBusy = ref(false)
const retMsg = ref('')
const retOk = ref(true)
const retPreview = ref<any>(null)

async function loadRet() {
  try {
    ret.value = await api.get('/api/retention')
    retForm.value = {
      enabled: ret.value.enabled, hour: ret.value.hour, minute: ret.value.minute,
      vacuum_after: ret.value.vacuum_after,
      tables: Object.fromEntries(Object.entries(ret.value.tables).map(([k, t]: [string, any]) =>
        [k, { enabled: t.enabled, days: t.days }])),
    }
  } catch { ret.value = null }
}
async function saveRet() {
  retBusy.value = true; retMsg.value = ''; retPreview.value = null
  try {
    ret.value = await api.put('/api/retention', retForm.value)
    await loadRet()
    retOk.value = true; retMsg.value = '✓ 已保存，调度已更新'
  } catch (e: any) { retOk.value = false; retMsg.value = e.message }
  finally { retBusy.value = false }
}
async function previewRet() {
  retPreview.value = null
  retBusy.value = true; retMsg.value = ''
  try { retPreview.value = await api.post('/api/retention/preview') }
  catch (e: any) { retOk.value = false; retMsg.value = e.message }
  finally { retBusy.value = false }
}
async function runRet() {
  if (!retPreview.value) return say(false, '请先预览已保存策略的清理范围')
  if (!confirm('立即按当前已保存的配置执行清理？过期数据将被删除，不可恢复')) return
  retBusy.value = true; retMsg.value = ''; retPreview.value = null
  try {
    const r = await api.post('/api/retention/run', {})
    retOk.value = true
    retMsg.value = `✓ 已清理 ${r.total_deleted.toLocaleString()} 行（${r.items.length} 张表，${r.duration_ms}ms）`
    await loadRet()
  } catch (e: any) { retOk.value = false; retMsg.value = e.message }
  finally { retBusy.value = false }
}
</script>

<style scoped>
.license-doc{white-space:pre-wrap;line-height:1.85;width:min(72ch,95vw);max-height:80vh;overflow:auto;margin:auto;padding:24px;border:0;border-radius:10px}
.license-doc::backdrop{background:#10254780}
.license-doc button{position:sticky;top:0;float:right}

.wrap { width: 100%; display: flex; flex-direction: column; gap: 14px; }
.settings-strip { margin-bottom: 0; }
.strip-acts { margin-left: auto; display: flex; align-items: center; gap: 8px; border: 0 !important; padding: 0 !important; background: transparent !important; }

.card-head { display: flex; align-items: center; gap: 10px; margin-bottom: 12px; flex-wrap: wrap; }
.card-head b { font-size: 14.5px; color: var(--text); }
.card-head .small { flex: 1; }
.card-head .btn { margin-left: auto; }
.head-right-acts { margin-left: auto; display: flex; align-items: center; flex-wrap: wrap; gap: 6px; }
.head-right-acts .btn { margin-left: 0; }
.small { font-size: 12px; }

.demo-model-grid { margin: 14px 0; }
.demo-model-card {
  border: 1px solid var(--border); background: #f8fafd;
  border-radius: 10px; padding: 15px 16px; display: flex; flex-direction: column; gap: 6px;
}
.demo-model-card strong { font-size: 16px; color: var(--text); }
.demo-model-card p { margin: 0; line-height: 1.55; }
.models-demo p { margin: 0; line-height: 1.6; }

.ep-list { display: flex; flex-direction: column; gap: 8px; }
.ep-row { display: flex; justify-content: space-between; gap: 12px; align-items: center;
  background: #f8fafd; border: 1px solid var(--border); border-radius: 10px; padding: 11px 14px; }
.ep-row.active { border-color: #a9c6f7; background: #f4f8ff; }
.ep-name { font-size: 13.5px; font-weight: 600; color: var(--text); display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.ep-url { font-size: 11.5px; margin-top: 3px; word-break: break-all; }
.ep-model { font-size: 11.5px; margin-top: 2px; }
.ep-acts { display: flex; gap: 6px; flex-shrink: 0; }

.tag { font-size: 11px; padding: 1px 8px; border-radius: 4px; font-weight: 600; }
.tag.green { background: #e6f6ef; color: #08724f; }
.tag.cyan { background: #e6efff; color: var(--neon); cursor: default; }
.tag.red { background: #fdecea; color: #b4342d; }
.tag.purple { background: #efeafe; color: #6d28d9; }
.tag.orange { background: #fff4e2; color: #9b540a; }
.tag.gray { background: #f1f5f9; color: #475569; }
.models-list { font-size: 12px; line-height: 2.2; margin-top: 12px; }
.models-list .tag { cursor: pointer; margin: 2px 4px 2px 0; font-size: 11.5px; padding: 2px 9px; }
.empty { text-align: center; padding: 22px; font-size: 12.5px; line-height: 1.8; }

.routing { display: flex; flex-direction: column; gap: 14px; }
.rt-row { display: flex; gap: 14px; align-items: center; }
.rt-name { width: 240px; flex-shrink: 0; font-size: 13px; color: var(--text); font-weight: 600; line-height: 1.4; }
.rt-name em { display: block; font-style: normal; font-size: 11px; color: var(--text-dim); font-weight: 400; }
.rt-pick { display: flex; gap: 8px; flex: 1; }
.rt-pick select { width: 200px; flex-shrink: 0; }
.rt-status { font-size: 12px; white-space: nowrap; display: flex; flex-direction: column; gap: 2px; align-items: flex-end; width: 220px; flex-shrink: 0; }
@media (max-width: 1200px) { .rt-row { flex-wrap: wrap; } .rt-name { width: auto; } .rt-status { width: auto; align-items: flex-start; } }
.rt-status.ok { color: #08724f; font-weight: 600; }
.rt-status.err { color: #b4342d; font-weight: 600; }

.grid4 { display: grid; grid-template-columns: 1fr 1fr 1fr 1fr; gap: 14px; align-items: end; }
label { display: flex; flex-direction: column; gap: 4px; font-size: 12.5px; color: var(--text-dim); }
label em { font-style: normal; font-size: 11px; }
input, select { background: var(--panel); border: 1px solid var(--control); color: var(--text); border-radius: 7px; padding: 7px 10px; font-size: 13px; }
.grow { flex: 1; }
.mono { font-family: 'JetBrains Mono', Consolas, monospace; }
.actions { display: flex; justify-content: flex-end; }
.btn { background: var(--panel); border: 1px solid var(--control); color: var(--text); padding: 6px 14px; border-radius: 7px; cursor: pointer; font-size: 13px; }
.btn.sm { padding: 4px 11px; font-size: 12px; min-height: 30px; }
.btn:disabled { opacity: 0.45; cursor: not-allowed; }
.btn.primary { background: var(--neon); border-color: var(--neon); color: #fff; }
.btn.danger { background: #fff5f5; border-color: #f3c4c0; color: #b4342d; }

.msg-toast { position: fixed; top: 18px; left: 50%; transform: translateX(-50%); z-index: 9999;
  max-width: 76vw; font-size: 13.5px; padding: 11px 22px; border-radius: 10px; line-height: 1.5;
  box-shadow: 0 6px 24px rgba(0,0,0,.35); backdrop-filter: blur(6px); word-break: break-all; }
.msg-toast.ok { background: #115740; color: #fff; border: 1px solid rgba(19,157,109,.5); }
.msg-toast.err { background: #7f1d1d; color: #fff; border: 1px solid rgba(248,113,113,.5); }
.toast-fade-enter-active, .toast-fade-leave-active { transition: opacity .25s, transform .25s; }
.toast-fade-enter-from, .toast-fade-leave-to { opacity: 0; transform: translateX(-50%) translateY(-10px); }

.tips { font-size: 12.5px; color: var(--text-dim); }
.tips b { color: var(--text); }
.tips ul { margin: 8px 0 0 18px; line-height: 1.9; }
.tips code { background: #f1f5f9; padding: 1px 6px; border-radius: 4px; color: #355070; }

.ep-modal { width: min(560px, 100%); }
.ep-modal-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 10px; }
.ep-modal-head h3 { margin: 0; font-size: 16px; font-weight: 650; color: var(--text); }
.ep-modal label { margin-bottom: 10px; }
.presets { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; font-size: 12px; margin-bottom: 12px; }
.preset { padding: 3px 10px; border-radius: 6px; border: 1px solid #c9d7ee; background: #f5f9ff; color: var(--neon); cursor: pointer; font-size: 12px; }
.preset:hover { border-color: var(--neon); background: #eaf2ff; }
.ok-hint { color: #08724f; font-size: 11px; font-style: normal; }
.ks-box { margin: 10px 0 4px; border: 1px solid var(--border); border-radius: 10px; padding: 11px 12px; background: #f8fafd; }
.ks-toggle { display: flex; flex-direction: row; align-items: center; flex-wrap: wrap; gap: 7px; font-size: 13px; color: var(--text); cursor: pointer; margin: 0; }
.ks-toggle em { font-style: normal; font-size: 11px; margin-left: 2px; }
.ks-list { margin-top: 10px; display: flex; flex-direction: column; gap: 7px; }
.ks-row { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.ks-row .tm { width: 92px; padding: 5px 7px; font-size: 12px; }
.ks-row .grow { flex: 1; min-width: 140px; }
.ks-row .lb { width: 108px; padding: 5px 8px; font-size: 12px; }
.ks-hint { font-size: 11px; line-height: 1.6; margin-top: 2px; }
.dlg-act { display: flex; justify-content: flex-end; gap: 8px; margin-top: 14px; padding-top: 12px; border-top: 1px solid var(--line); }

.lic-kpis { margin-bottom: 12px; }
.lic-progress { width: 100%; height: 6px; margin-top: 2px; }
.lic-info { font-size: 13px; line-height: 1.8; display: flex; flex-direction: column; gap: 6px; }
.lic-act { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 4px; }
.lic-form { display: flex; gap: 8px; margin-top: 12px; align-items: flex-start; flex-wrap: wrap; padding-top: 12px; border-top: 1px solid var(--line); }
.lic-form .mc-row { width: 100%; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.lic-form .mc { background: #f1f5f9; border: 1px solid var(--border); border-radius: 6px; padding: 3px 10px; color: #08724f; font-size: 12.5px; letter-spacing: .5px; }
.lic-form textarea { flex: 1; min-width: 220px; background: var(--panel); border: 1px solid var(--control); color: var(--text); border-radius: 7px; padding: 8px 10px; font-size: 12px; resize: vertical; word-break: break-all; }

.shop-form { display: flex; flex-direction: column; gap: 12px; margin-top: 4px; }
.shop-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px 14px; }
.shop-form .fld { font-size: 12.5px; color: var(--text-dim); }
.shop-form .fld input { display: block; width: 100%; box-sizing: border-box; margin-top: 2px; }
.shop-form .chk { flex-direction: row; align-items: center; gap: 6px; font-size: 13px; color: var(--text); cursor: pointer; }
.wh-desc { margin: -4px 0 12px; line-height: 1.55; }
.wh-foot { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 10px; padding-top: 8px; border-top: 1px solid var(--line); }

.kpi-compact { font-size: 17px !important; }
.day-head { padding: 12px 14px 8px; margin-bottom: 0; border-bottom: 1px solid var(--line); }
.total-row td { border-top: 1px solid var(--control); background: #f8fafd; }
.chk { display: inline-flex; flex-direction: row; align-items: center; gap: 6px; font-size: 13px; color: var(--text); }
.ret-time { display: inline-flex; flex-direction: row; align-items: center; gap: 6px; }
.ret-table input[type="number"] { padding: 4px 8px; }
.ret-status-line { padding: 2px 2px 0; }
.ret-preview { padding: 10px 14px; background: #f4f8ff; border: 1px solid #d5e4fc; border-radius: 9px; font-size: 12.5px; line-height: 1.8; }

.warn8,.delta8{margin:0 0 12px;padding:11px 14px;border-left:3px solid var(--neon);background:var(--neon-dim);border-radius:0 8px 8px 0;font-size:13px;line-height:1.7;overflow-wrap:anywhere}
.warn8{border-color:#d9382e;background:#fff4f3}
.delta8 button{margin-top:6px}
.bar9{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:10px 0;font-size:13px}
.problem9{color:#b4342d}

.settings-shell{display:grid;grid-template-columns:216px minmax(0,1fr);align-items:start;gap:20px}
.settings-detail{min-width:0}
.settings-shell .tabs8{
  position:sticky;top:0;margin:0;display:grid;gap:12px;
  padding:14px 10px;background:var(--panel);border:1px solid var(--border);
  border-radius:11px;box-shadow:var(--shadow);max-height:calc(100dvh - 150px);overflow:auto;
}
.tabs8 section+section{border-top:1px solid var(--line);padding-top:11px}
.tabs8 section h3{color:var(--text-dim);font-size:11.5px;margin:0 10px 6px;font-weight:600;letter-spacing:.3px}
.tabs8 section button{
  width:100%;display:flex;align-items:center;gap:9px;border:0;
  padding:8px 10px;border-radius:7px;text-align:left;font-size:13px;
  background:transparent;color:var(--text);cursor:pointer;line-height:1.35;
}
.tabs8 section button:not(.chosen):hover{background:#f3f7fc}
.tabs8 section button.chosen{
  color:var(--neon);background:#eaf2ff;font-weight:600;
  box-shadow:inset 3px 0 0 var(--neon);
}

@media(max-width:1099px){
  .settings-shell{grid-template-columns:minmax(0,1fr);gap:12px}
  .settings-shell .tabs8{
    position:static;display:flex;flex-direction:row;flex-wrap:nowrap;
    align-items:center;gap:6px;padding:8px 10px;overflow-x:auto;
    max-height:none;scrollbar-width:none;
  }
  .settings-shell .tabs8::-webkit-scrollbar{display:none}
  .tabs8 section{display:contents}
  .tabs8 section h3{display:none}
  .tabs8 section button{
    flex:none;width:auto;white-space:nowrap;padding:7px 12px;
    border-radius:999px;font-size:12.5px;min-height:34px;
    box-shadow:none;background:#f4f7fb;
  }
  .tabs8 section button.chosen{
    background:var(--neon);color:#fff;box-shadow:none;
  }
}
@media(max-width:950px){
  .ep-row,.ep-acts,.rt-pick,.lic-act,.ks-row,.dlg-act{flex-wrap:wrap}
  .ep-acts,.rt-pick,.rt-name,.rt-status,.rt-pick select,.rt-pick input,.grid4 input{min-width:0;max-width:100%;width:100%;white-space:normal}
  .grid4,.shop-grid{grid-template-columns:minmax(0,1fr)}
  .card-head .small{flex:0 0 100%;order:3;line-height:1.6}
  .rt-pick{flex:1 1 100%}
  .strip-acts{margin-left:0}
  .msg-toast{min-width:0;max-width:94vw;white-space:normal}
}
@media(max-width:600px){
  .tabs8 section button svg{display:none}
  .tabs8 section button{padding:6px 11px;min-height:32px;font-size:12.5px}
}
</style>
