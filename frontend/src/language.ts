import {ref,watch} from 'vue'
import type {App} from 'vue'
import {auth} from './auth'
import english from './locales/en.json'

export type Language='zh-CN'|'en'
const dict: Record<string,string>=english
const guest='aibotops.locale.v1'
function key(){return auth.user ? guest+'.'+auth.user.org_id+'.'+auth.user.id : guest}
function read(k:string){
  try{const v=localStorage.getItem(k);if(v==='en'||v==='zh-CN')return v}catch{}
}
export const locale=ref<Language>(read(guest)||'zh-CN')
watch(()=>auth.user?.id,()=>{locale.value=read(key())||read(guest)||'zh-CN'},{flush:'sync'})
const links=Array.from(document.querySelectorAll<HTMLAnchorElement>('.site-links a')).map(el=>({el,original:el.textContent||''}))
const linksEn:Record<string,string>={'晋元网络':'Jinyuan Network','cnaibot API网关':'CNAIbot API Gateway','AibotDRM视频加密':'AibotDRM','艾问学堂':'Aiwen Academy'}
watch(locale,l=>{
  for(const {el,original} of links)el.textContent=l==='en'?linksEn[original]||original:original

  document.documentElement.lang=l
  document.title=l==='en'?'AibotOps · AI Operations':'AibotOps · AI 运维平台'
},{immediate:true})
export function chooseLanguage(l:Language){
  locale.value=l
  try{localStorage.setItem(key(),l)}catch{}
}
export function englishText(value:string){
  if(!value || !/[\u3400-\u9fff]/.test(value))return value
  const k=value.trim()
  const res=Object.prototype.hasOwnProperty.call(dict,k)?dict[k]:null
  if(res!=null)return value.replace(k,()=>res)
  if(/^关闭[^ ]{2,12}$/.test(k)&&dict[k.slice(2)])return 'Close '+dict[k.slice(2)]
  if(/^近 \d+ (天|小时)$/.test(k))return 'Last '+k.split(' ')[1]+(k.endsWith('天')?' days':' hours')
  const notes:[RegExp,string][]=[
    [/^近 24 小时 ([\d,.]+) 条$/,'$1 in the last 24 hours'],
    [/^未修复 (\d+) 个$/,'$1 open'],
    [/^(\d+) 项执行中$/,'$1 running'],
    [/^剩余 (\d+) 台$/,'$1 remaining'],
    [/^(\d+) 台主机$/,'$1 hosts'],
    [/^(\d+) 台$/,'$1 assets'],
    [/^自动封禁就绪 (\d+) \/ (\d+) 台$/,'Auto-ban ready $1 / $2'],
    [/^防护应用 (\d+) \/ (\d+) 在线$/,'Protected apps $1 / $2 online'],
    [/^网关节点 (\d+) \/ (\d+) 在线$/,'Gateway nodes $1 / $2 online'],
    [/^观察记录 (\d+) 次$/,'$1 logged (monitor)'],
    [/^拦截模式 (\d+) · 观察模式 (\d+)$/,'$1 blocking · $2 monitoring'],
    [/^检测规则 (\d+) · 黑白名单 (\d+)$/,'$1 detection · $2 IP lists'],
    [/^24h 攻击 (\d+)$/,'24h attacks: $1'],
    [/^CC 限流：(\d+) 次\/分$/,'CC limit: $1 req/min'],
    [/^DDoS 防护：(\d+) 次\/秒$/,'DDoS limit: $1 req/s'],
    [/^启用 (\d+) \/ (\d+)$/,'$1 / $2 enabled'],
    [/^共 (\d+) 条攻击记录$/,'$1 attack events'],
    [/^共 (\d+) 次命中$/,'$1 hits'],
    [/^危险分 (\d+)$/,'Score $1'],
    [/^第 (\d+) 页$/,'Page $1'],
    [/^全部 (\d+)$/,'All $1'],
    [/^拦截模式 (\d+)$/,'Blocking $1'],
    [/^观察模式 (\d+)$/,'Monitoring $1'],
    [/^已关闭 (\d+)$/,'Off $1'],
    [/^IP 黑名单 (\d+)$/,'IP Blocklist $1'],
    [/^IP 白名单 (\d+)$/,'IP Allowlist $1'],
    [/^下发规则 (.+) · 站点 (.+)$/,'Rules: $1 · Apps: $2'],
    [/^站点 #(\d+)$/,'App #$1'],
    [/^共 (\d+) 人$/,'$1 users'],
    [/^共 (\d+) 条 · 第 (\d+) 页$/,'$1 total · Page $2'],
    [/^版本基线：(.+)$/,'Version baseline: $1'],
    [/^(\d+) \/ (\d+) 已基线$/,'$1 / $2 baselined'],
    [/^每 (\d+) 小时$/,'Every $1h'],
    [/^全部检查项 \((\d+)\)$/,'All checks ($1)'],
    [/^仅看异常项 \((\d+)\)$/,'Issues only ($1)'],
    [/^(\d+) 项隔离验证通过$/,'$1 isolated checks passed'],
    [/^(\d+) 项通过$/,'$1 passed'],
    [/^检查于 (.+) · V(\S+)$/,'Checked $1 · V$2'],
    [/^最久未响应 (.+) s$/,'Oldest response $1 s'],
    [/^(\d+) \/ (\d+) 健康$/,'$1 / $2 healthy'],
    [/^共 (\d+) 条$/,'$1 records'],
    [/^(\d+) 类角色 · (\d+) 项权限$/,'$1 roles · $2 permissions'],
    [/^(\d+) 项权限$/,'$1 permissions'],
    [/^(\d+) \/ (\d+) 项已授权$/,'$1 / $2 granted'],
    [/^组织 #(\d+)$/,'Org #$1'],
    [/^编辑租户 #(\d+)$/,'Edit tenant #$1'],
    [/^新用户将加入当前组织 #(\d+)$/,'New user will join Org #$1'],
    [/^(.+) · (变更角色|重置密码|删除|变更状态)已完成$/, '$1 · action completed'],
    [/^请求总量 (.+)$/,'$1 requests'],
    [/^(\d+) 台离线$/,'$1 offline'],
    [/^(\d+) 个不可用$/,'$1 unavailable'],
    [/^发布平台登记 (\d+) 个恢复点$/,'$1 registered restore points'],
    [/^使用 S3 驱动，provider 选择 ([A-Za-z0-9_-]+)。指定存储桶.*$/,'Use the S3 driver with provider $1. Set the bucket, region and HTTPS endpoint.'],
    [/^待审核 · (\d+)$/,'Pending review · $1'],
    [/^更新于 (.+)$/,'Updated $1'],
    [/^已过期 (\d+) 天$/,'Expired $1d ago'],
    [/^(\d+) 天后到期$/,'Expires in $1d'],
    [/^今天到期$/,'Expires today'],
    [/^共 (\d+) 台$/,'$1 assets'],
    [/^共 (\d+) 个脚本$/,'$1 scripts'],
    [/^共 (\d+) 张经验卡$/,'$1 articles'],
    [/^共 (\d+) 个租户$/,'$1 tenants'],
    [/^共 (\d+) 个客户$/,'$1 customers'],
    [/^近 15 分钟采样 (\d+)$/,'15m samples: $1'],
    [/^共 (\d+) 条记录$/,'$1 records'],
    [/^启用 (\d+) 条策略$/,'$1 active policies'],
    [/^启用 (\d+) 条规则$/,'$1 active rules'],
    [/^启用 (\d+) \/ (\d+)$/,'$1 / $2 enabled'],
    [/^正常 (\d+) \/ (\d+)$/,'$1 / $2 up'],
    [/^(\d+) 项异常$/,'$1 down'],
    [/^(\d+) 项待审批$/,'$1 pending approval'],
    [/^(\d+) 项处理中$/,'$1 active'],
    [/^(\d+) 项待关注$/,'$1 need attention'],
    [/^(\d+) 个冻结生效中$/,'$1 freeze active'],
    [/^(\d+) 项需规划$/,'$1 need planning'],
    [/^(\d+) 个任务待审$/,'$1 jobs pending'],
    [/^(\d+) 个纳管站点$/,'$1 managed sites'],
    [/^批量收编 \((\d+)\)$/,'Batch onboard ($1)'],
    [/^已收编 (\d+)$/,'Onboarded $1'],
    [/^查看审批任务 #(\d+)$/,'View approval job #$1'],
    [/^已同步 (\d+) \/ (\d+)$/,'Synced $1 / $2'],
    [/^(\d+) 项指标$/,'$1 metrics'],
    [/^(\d+) 个活跃会话$/,'$1 active sessions'],
    [/^(\d+) 个批次$/,'$1 scans'],
    [/^在线率 (\d+)%$/,'Online $1%'],
    [/^健康分 (\d+)$/,'Health $1'],
    [/^健康分 (\d+) · (.+)$/,'Health $1 · $2'],
    [/^批次 #(\d+)$/,'Batch #$1'],
    [/^今日：(.+)$/,'On duty: $1'],
    [/^SFTP · (.+)$/,'SFTP · $1'],
    [/^匹配 (\d+) 个$/,'$1 matched'],
    [/^(\d+) 行$/,'$1 lines'],
    [/^(\d+) 行命中$/,'$1 lines matched'],
    [/^证书剩 (\d+) 天$/,'SSL $1d left'],
    [/^依赖关系管理（(\d+)）$/,'Dependencies ($1)'],
    [/^社区版体验 R(\d+)$/,'Community demo R$1'],
    [/^社区版体验 R(\d+) · 只读样例$/,'Community demo R$1 · Read-only'],
    [/^社区版体验 R(\d+) · 样例数据只读$/,'Community demo R$1 · Read-only samples'],
    [/^JyRelay 心跳、指标采集与网页 SSH 分别判定。更新于 (.+)$/,'Heartbeat, metrics collection, and web SSH are tracked separately. Updated $1'],
    [/^生产环境 · (.+) · 北京时间$/,'Production · $1 · Beijing time'],
    [/^(.+) · 按自然时间计算首响与解决时限，时间为北京时间。$/,'$1 · First-response and resolution SLAs use calendar time (Beijing time).'],
    [/^(\d+) 条策略$/,'$1 policies'],
    [/^(\d+) 项 RPO 超期$/,'$1 RPO overdue'],
    [/^(\d+) 个工作负载$/,'$1 workloads'],
    [/^(\d+) 个异常实例$/,'$1 abnormal workloads'],
    [/^(?:共|Total) (\d+) 个实例$/,'$1 workloads total'],
    [/^(?:共|Total) (\d+) 项控制基线$/,'$1 baseline controls'],
    [/^等保 2\.0 三级 · 合规分 (\d+)%$/,'MLPS 2.0 L3 · Score $1%'],
    [/^CIS 基础加固 L1 · 合规分 (\d+)%$/,'CIS L1 · Score $1%'],
    [/^密评与传输密码专项 · 合规分 (\d+)%$/,'Crypto/TLS · Score $1%'],
    [/^(\d+) 份 SOP 剧本$/,'$1 SOP runbooks'],
    [/^(\d+) 步$/,'$1 steps'],
    [/^(\d+) 个阻塞源$/,'$1 blockers'],
    [/^(\d+) 个实例$/,'$1 instances'],
    [/^(\d+) 个实例被封锁$/,'$1 blocked'],
    [/^(\d+) 个中间件实例$/,'$1 middleware'],
    [/^(\d+) 分$/,'$1 pts'],
    [/^当前存在生效中的封网冻结窗口（(.+)）：.*$/,'Active freeze window ($1): standard changes blocked; read-only prechecks or emergency ticket allowed.'],
    [/^(\d+) 把高危密钥$/,'$1 risky keys'],
    [/^(\d+) 把 SSH 公钥$/,'$1 SSH keys'],
    [/^(\d+) 条敏感泄露$/,'$1 PII leaks'],
    [/^(\d+) 个异常簇$/,'$1 error clusters'],
    [/^达成率 ([\d.]+)%$/,'Attainment $1%'],
    [/^(\d+) 份 SLA 契约$/,'$1 SLA contracts'],
    [/^(\d+) 个批处理心跳$/,'$1 batch monitors'],
    [/^(\d+) 个集群$/,'$1 clusters'],
    [/^(\d+) 份 COE 复盘$/,'$1 COE reports'],
    [/^当前存在生效中的封网冻结窗口（(.+)）：已拦截常规扩缩与重启变更，仅允许只读诊断。$/,'Active freeze window ($1): standard scale/restart actions blocked; read-only diagnostics allowed.'],
    [/^(\d+) 项公网真暴露$/,'$1 active exposed'],
    [/^(\d+) 条预警规则$/,'$1 advisories'],
    [/^预算消耗 ([\d.]+)%$/,'Budget burn $1%'],
    [/^阈值 ([\d.]+)%$/,'Threshold $1%'],
    [/^待优化 (\d+) 台$/,'$1 optimizable'],
    [/^(\d+) 份容灾预案$/,'$1 DR plans'],
    [/^当前存在生效中的封网冻结窗口（(.+)）：已拦截实切容灾演练，仅允许桌面推演或只读预检。$/,'Active freeze window ($1): controlled switch blocked; tabletop or read-only probes allowed.'],
    [/^(\d+) 条未处理告警$/,'$1 open alerts'],
    [/^(\d+) 条防篡改策略$/,'$1 FIM policies'],
    [/^(\d+) 条启用策略$/,'$1 enabled policies'],
    [/^(\d+) 条待审提权$/,'$1 pending JIT'],
    [/^(\d+) 个生效中令牌$/,'$1 active tokens'],
    [/^策略 #(\d+) 暗链取证通报答复$/,'Policy #$1 Hijack Triage Reply'],
    [/^#JIT-(\d+) 审计留痕凭证$/,'#JIT-$1 Audit Voucher'],
    [/^更新哈希基线 · (.+)$/,'Update Hash Baseline · $1'],
    [/^完整性比对与暗链扫描 · (.+)$/,'Integrity & Hijack Scan · $1'],
    [/^事后合规复核 · #JIT-(\d+)$/,'Post-use Review · #JIT-$1'],
    [/^(\d+) 项参数漂移$/,'$1 config drifts'],
    [/^(\d+) 套黄金模板$/,'$1 golden templates'],
    [/^(\d+) 个存证块完整$/,'$1 sealed blocks verified'],
    [/^(\d+) 项高危待轮换$/,'$1 critical to rotate'],
    [/^(\d+) 项纳管凭据$/,'$1 managed credentials'],
    [/^(.+) 修复预览$/,'$1 Remediation Preview'],
    [/^执行配置漂移比对 · (.+)$/,'Evaluate Config Drift · $1'],
    [/^创建轮换计划 · (.+)$/,'Create Rotation Plan · $1'],
    [/^推进轮换 · (.+) → (.+)$/,'Advance Rotation · $1 → $2'],
    [/^当前存在生效中的封网冻结窗口（(.+)）：推进轮换双活切换或验收须填写应急工单号。$/,'Active freeze window ($1): an emergency ticket is required to advance rotation or verify cutover.'],
  ]
  for(const [pattern,replace] of notes)if(pattern.test(k))return k.replace(pattern,replace)
  return value
}
export function ui<T>(value:T):T|string {
  return locale.value==='en' && typeof value==='string' ? englishText(value) : value
}
export function languagePlugin(app:App){
  app.config.globalProperties.$ui=ui
}
declare module 'vue' {
  interface ComponentCustomProperties {$ui:typeof ui}
}
