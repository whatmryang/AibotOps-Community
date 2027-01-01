import {parse} from 'vue/compiler-sfc'
import MagicString from 'magic-string'

// Wrap only copy that belongs to the UI. Keep event handlers, models, data,
// command output, log lines, router keys and API payloads untouched.
export function localize(){
  return {
    name:'localize-ops-ui',
    enforce:'pre' as const,
    transform(source:string,id:string) {
      if(!id.endsWith('.vue') || !id.includes('/src/') || id.includes('LanguageToggle.vue')) return
      const {descriptor}=parse(source,{filename:id})
      if(!descriptor.template?.ast) return
      const s=new MagicString(source)
      const zh=/[\u3400-\u9fff]/
      const attrs=new Set(['placeholder','title','aria-label','alt','aria-description','label','aria-valuetext'])
      const quote=(value:string)=>JSON.stringify(value).replace(/</g,'\\u003c').replace(/>/g,'\\u003e').replace(/&/g,'\\u0026')
      const wrap=(x:any)=>{
        const e=x.loc.source.trim()
        if (!e || e.includes('$ui('))return
        s.overwrite(x.loc.start.offset,x.loc.end.offset,'$ui(('+x.loc.source+'))')
      }
      function visit(node:any, parent?:any) {
        if(node.type===1){
          if(['pre','code','kbd','textarea','script','style'].includes(node.tag) || node.props.some((p:any)=>p.name==='v-pre'||p.name==='data-verbatim'))return
          for(const p of node.props){
            if(p.type===6 && attrs.has(p.name) && p.value && zh.test(p.value.content)){
              s.overwrite(p.loc.start.offset,p.loc.end.offset,':'+p.name+'="$ui('+quote(p.value.content).replace(/"/g,'&quot;')+')"')
            }
            if(p.type===7 && p.name==='bind' && attrs.has(p.arg?.content) && p.exp &&
               (zh.test(p.exp.content)||/\.(label|hint|help|tip)$/.test(p.exp.content)||p.exp.content==='group.name'))wrap(p.exp)
          }
        }
        if(node.type===2 && zh.test(node.content)){
          const raw=node.loc.source, v=node.content.trim()
          const start=node.loc.start.offset+raw.length-raw.trimStart().length
          const end=node.loc.end.offset-(raw.length-raw.trimEnd().length)
          if(start<end)s.overwrite(start,end,'{{ $ui('+quote(v)+') }}')
        }
        if(node.type===5){
          const exp=node.content.content.trim()
          // Dynamic UI enumerations only. Unknown text is always returned verbatim.
          if((id.endsWith('/PricingModal.vue') && /^(?:e[.](?:price_note|target|price|name)|v|h|g[.]title|r\[0\]|data[.](?:network|terms))$/.test(exp))
            || (id.endsWith('/LogWatchPage.vue') && exp==='p.name')
            || exp.startsWith('brand.tagline.split(') || (zh.test(exp) && !/(?:\b(?:message|s\.title|user\.username|file\.name|host\.name|cmd|input|output|comment|detail\.title|ep\.name)\b)/.test(exp)) ||
            /^(?:meta[.](?:title|brief|help)|entry\[0\]|scope|scopeLabel|m\.note|servicePolicy|current\?\.name|topics\[choice\]\[2\]|copied|node\.(?:status|title)|pair\[[01]\]|s\.alarm\.message|states\[.+\]|priorities\[.+\]|i\.label|phase\(.+\))$/.test(exp)
            || (id.endsWith('/ChatPage.vue') && exp==='q')
            || (id.endsWith('/RecoveryOps.vue') && /^(?:name|help|s[.]providers.*|fmt\(.*\))$/.test(exp))
            || (id.endsWith('/SelfCheckPage.vue') && exp==='it.name')
            || (id.endsWith('/DeployPage.vue') && exp.startsWith('date('))
            || (id.endsWith('/DeliveryPage.vue') && exp==='r.detail')
            || (id.endsWith('/ScriptsPage.vue') && exp==='c.n')
            || (id.endsWith('/Editions.vue') && /^(?:f|price|limit)$/.test(exp))
            || (id.endsWith('/GatewayAccount.vue') && /^(?:label\[r\.kind\]|r\.name)$/.test(exp))
            || (id.endsWith('/CustomerOps.vue') && /^(?:editions\[.+\]|limit\(.+\)|expiration\(.+\)|c\.name)$/.test(exp))
            || (id.endsWith('/OrgsPage.vue') && /^(?:o\.max_hosts\s*\|\|\s*'不限'|o\.name|o\.remark)$/.test(exp))
            || /(?:^|\.)(?:label|heading|hint|caption|help|tip|description|sub|subtitle|tipText|desc|unit|emptyText|statusText|titleText|actionLabel|roleLabel|pageTitle|statusLabel|titleLabel|featureName|tabName|tierName|editionName|modeName|planName|levelName|planTitle|err|error|msg|errorMsg|successMsg|notice|toast|warning|loadingText|messageText)$/.test(exp)
            || /(?:Label|Text|Hint|Title|LabelMap|Status|Name|Levels|Labels|States|Explain|Summary|Caption|Word|titleOf|labelOf|fmtState|fmtStatus|stateOf|fmtRole|roleText|editionLabel)\s*[\[(]/.test(exp)
            || /^(?:label|title|hint|tab|caption|stateText|labelFor|groupName|actionText|roleName|nameOf|platformName|severity|level|badge|describe)(?:\(|$)/.test(exp)
            || (id.endsWith('/App.vue') && exp==='g.title')
            || (/(?:SettingsPage|DashboardPage|ExpertSupport|Editions|LoginPage|PricingModal)\.vue$/.test(id) && /^(?:[a-zA-Z]+[.]?(?:title|text|name|summary|price|detail|note|copy|intro|tag|unit|action|body|tagline|value|reason)|[a-zA-Z]\[\d\]|t|b|h|k|n|opt|item|tag|line|x)$/.test(exp))
            || (['button','th','legend','option','small','h1','h2','h3','h4'].includes(parent?.tag) && /^[a-zA-Z]{1,4}(\.\w+|\[\d+\])?$/.test(exp))) wrap(node.content)
        }
        for(const x of node.children||[])visit(x,node)
      }
      visit(descriptor.template.ast)
      return {code:s.toString(),map:s.generateMap({source:id,includeContent:true,hires:true})}
    }
  }
}
