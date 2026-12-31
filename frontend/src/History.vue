<script setup>
import {ref} from 'vue'
defineProps({host:Object,stamp:Function})
const key=ref('disk')
const percent=n=>n==null?'—':n+'%'
</script>
<template>
<p v-if="host.stale" class="bad">超过 3 分钟没有新数据，请重新采集。</p>
<p v-if="host.samples[0]?.hint" class="bad">{{host.samples[0].hint}}</p>
<div class="history" v-if="host.samples.length">
 <div class="legend"><small>最近 {{host.samples.length}} 次</small>
 <select v-model="key" :aria-label="host.name+' 趋势指标'"><option value="cpu">CPU</option><option value="mem">内存</option><option value="disk">根分区</option></select></div>
 <div class="plot" role="img" :aria-label="'从左到右为采样顺序，橙色为达阈值，灰色为采集失败。阈值 '+host.threshold+'%'">
 <i v-for="s in host.samples.slice().reverse()" :key="s.id" :title="stamp(s.ts)+' · '+percent(s.facts[key])+' · '+s.state"
 :class="{high:s.facts[key]>=(s.threshold??host.threshold),missing:s.facts[key]==null}" :style="{height:(s.facts[key]??100)+'%'}"></i>
 <div class="limit" :style="{bottom:host.threshold+'%'}"></div>
 </div>
 <details><summary>采样明细</summary>
 <div class="records"><div v-for="s in host.samples" :key="s.id">
 <b>{{s.state}}</b> · {{s.source}} · {{stamp(s.ts)}}<br>
 <small v-if="s.threshold&&s.threshold!==host.threshold">当时阈值 {{s.threshold}}% · </small>
 <small v-if="s.hint">{{s.hint}}</small>
 <small v-else>CPU {{percent(s.facts.cpu)}}　内存 {{percent(s.facts.mem)}}　磁盘 {{percent(s.facts.disk)}}</small>
 </div></div></details>
</div>
</template>
<style scoped>
.history{margin-top:14px;padding:10px 12px;background:#f5f8fd;border-radius:9px;font-size:13px}
.legend{display:flex;align-items:center;justify-content:space-between}
select{background:transparent;border:none;color:#1554ac;font:inherit}
.plot{position:relative;display:flex;gap:1px;align-items:flex-end;height:54px;margin:9px 0}
.limit{position:absolute;left:0;right:0;border-top:1px dashed #d78a52;pointer-events:none}
i{flex:1;max-width:12px;min-height:1px;border-radius:2px 2px 0 0;background:#4585e2}
.high{background:#e88339}.missing{background:repeating-linear-gradient(135deg,#d8e0eb 0 3px,transparent 3px 6px)}
.records{max-height:210px;overflow:auto}.records div{border-top:1px solid #dde7f3;padding:8px 0}
</style>
