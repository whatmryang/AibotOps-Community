<template>
  <div class="pm-mask" @click.self="$emit('close')">
    <div class="pm-dlg">
      <div class="pm-head">
        <h3>版本对比</h3>
        <button class="pm-x" @click="$emit('close')">✕</button>
      </div>
      <div v-if="loading" class="dim pm-load">加载中…</div>
      <div v-else class="pm-body">
        <!-- 版本与年费 -->
        <div class="ed-row">
          <div v-for="e in data.editions" :key="e.key" class="ed-card" :class="e.key">
            <div class="ed-name">{{ e.name }}</div>
            <div class="ed-price">{{ e.price }}</div>
            <div class="ed-note dim">{{ e.price_note }}</div>
            <div class="ed-target">{{ e.target }}</div>
            <ul class="ed-hl">
              <li v-for="(h, i) in e.highlights" :key="i">{{ h }}</li>
            </ul>
          </div>
        </div>

        <div class="network-note"><b>跨网络运维</b><p>{{ data.network }}</p><a :href="data.repo" target="_blank" rel="noopener">在 GitHub 查看社区版源码 ↗</a></div>
        <details v-for="(g,index) in data.groups" :key="g.title" :open="index<2">
          <summary>{{ g.title }} · {{ g.rows.length }} 项</summary>
          <table class="pm-tbl">
            <thead><tr><th>功能</th><th v-for="e in data.editions.slice(0,3)" :key="e.key">{{e.name}}</th></tr></thead>
            <tbody><tr v-for="r in g.rows" :key="r[0]"><th scope="row">{{r[0]}}</th><td v-for="(v,i) in r.slice(1)" :key="i">{{v}}</td></tr></tbody>
          </table>
        </details>
        <div class="pm-foot dim">{{ data.terms }}</div>

      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
defineEmits(['close'])
const loading = false
import data from '../../../backend/app/enterprise/license/plans.json'
</script>

<style scoped>
.pm-mask { position: fixed; inset: 0; background: rgba(4,8,16,.7); z-index: 600;
  display: flex; align-items: center; justify-content: center; padding: 20px; }
.pm-dlg { width: 860px; max-width: 96vw; max-height: 90vh; overflow-y: auto;
  background: var(--panel); border: 1px solid var(--control); border-radius: 14px; padding: 20px 22px;
  box-shadow: 0 20px 60px rgba(0,0,0,.6); }
.pm-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; }
.pm-head h3 { margin: 0; font-size: 17px; color: var(--text); }
.pm-x { background: none; border: none; color: var(--text-dim); font-size: 18px; cursor: pointer; }
.pm-x:hover { color: #fff; }
.pm-load { text-align: center; padding: 40px; }
.ed-row { display: grid; grid-template-columns: repeat(4, minmax(0,1fr)); gap: 12px; margin-bottom: 18px; }
.ed-card { border: 1px solid var(--control); border-radius: 12px; padding: 14px; background: var(--panel); }
.ed-card.pro { border-color: #2563eb; box-shadow:none; }
.ed-card.enterprise { border-color: #a855f7; }
.ed-name { font-size: 15px; font-weight: 700; color: var(--text); }
.ed-card.pro .ed-name { color: var(--neon); }
.ed-card.enterprise .ed-name { color: var(--purple); }
.ed-price { font-size: 20px; font-weight: 800; margin: 6px 0 2px; color: var(--text); }
.ed-note { font-size: 11px; line-height: 1.5; margin-bottom: 8px; }
.ed-target { font-size: 12px; color: var(--green); margin-bottom: 8px; padding-bottom: 8px; border-bottom: 1px dashed var(--control); }
.ed-hl { margin: 0; padding-left: 16px; font-size: 12px; line-height: 1.9; color: var(--text-dim); }
.sec-t { font-size: 13px; font-weight: 600; color: var(--text); margin: 16px 0 8px; }
.inc-grid { display: flex; flex-wrap: wrap; gap: 6px 14px; font-size: 12px; color: var(--green); }
.inc-item { white-space: nowrap; }
.pm-tbl { width: 100%; border-collapse: collapse; font-size: 12.5px; }
.pm-tbl th, .pm-tbl td { padding: 7px 8px; border-bottom: 1px solid var(--bg-soft); text-align: center; }
.pm-tbl th { color: var(--text-dim); font-weight: 500; font-size: 11.5px; }
.pm-tbl td.fl { text-align: left; color: var(--text); }
.pm-tbl .yes { color: var(--green); font-weight: 700; }
.pm-tbl .no { color: #4a5568; }
.pm-tbl .lim { color: var(--yellow); font-size: 11px; }
.pm-foot { font-size: 11.5px; line-height: 1.8; margin-top: 14px; padding-top: 12px; border-top: 1px solid var(--border); }
.pm-tbl{table-layout:fixed}.pm-tbl th:first-child{width:31%;text-align:left}
@media(max-width:1000px){.ed-row{grid-template-columns:1fr 1fr}}@media(max-width:700px){.ed-row{grid-template-columns:1fr}.pm-mask{padding:6px}.pm-dlg{padding:12px}.pm-tbl th,.pm-tbl td{padding:6px 2px;overflow-wrap:anywhere}}
.network-note{font-size:13px;padding:14px 16px;line-height:1.75;border-left:3px solid #2865dc;background:var(--bg-soft);color:var(--text);margin-bottom:12px}
.network-note a{color:var(--neon)}.network-note p{margin:4px 0}
summary{padding:12px 8px;font-size:14px;color:var(--text);cursor:pointer;font-weight:600;border-bottom:1px solid var(--border)}
.pm-tbl th:first-child{width:26%}.pm-tbl td{overflow-wrap:anywhere}
</style>
