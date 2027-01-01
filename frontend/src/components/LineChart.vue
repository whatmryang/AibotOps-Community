<template>
  <div class="chart" ref="wrap">
    <div class="legend">
      <span v-for="s in series" :key="s.name" class="lg">
        <i :style="{ background: s.color }"></i>{{ s.name }}
      </span>
      <span v-if="unit" class="lg unit dim">Y轴: {{ unit }}{{ autoMax ? `（峰值 ${fmtVal(yMax)}）` : '' }}</span>
    </div>
    <div class="body">
      <!-- Y轴刻度 -->
      <div class="yaxis">
        <span v-for="(t, i) in yTicks" :key="i" :style="{ top: (100 - t.pct) + '%' }">{{ fmtVal(t.val) }}</span>
      </div>
      <div class="plot" @mousemove="onMove" @mouseleave="hoverIdx = -1">
        <svg :viewBox="`0 0 ${W} ${H}`" class="svg" preserveAspectRatio="none">
          <line v-for="g in [0.25, 0.5, 0.75]" :key="g"
            :x1="0" :x2="W" :y1="H * g" :y2="H * g" stroke="var(--border)" stroke-width="1" stroke-dasharray="3,4" />
          <path v-for="(s, i) in series" :key="i" :d="path(s.points)" fill="none"
            :stroke="s.color" stroke-width="2" stroke-linejoin="round" vector-effect="non-scaling-stroke" />
          <line v-if="hoverIdx >= 0" :x1="xOf(hoverIdx)" :x2="xOf(hoverIdx)" y1="0" :y2="H"
            stroke="#8aa3c8" stroke-width="1" stroke-dasharray="2,3" vector-effect="non-scaling-stroke" />
        </svg>
        <!-- 悬停 tooltip：时间 + 各系列数值 -->
        <div v-if="hoverIdx >= 0 && hasData" class="tip" :style="tipStyle">
          <div class="tip-t">{{ labelAt(hoverIdx) }}</div>
          <div v-for="(s, i) in series" :key="i" class="tip-r">
            <i :style="{ background: s.color }"></i>{{ s.name }}: <b>{{ fmtVal(s.points[hoverIdx] ?? 0) }}</b> {{ unit }}
          </div>
        </div>
        <div v-if="!hasData" class="nodata dim">暂无数据</div>
      </div>
    </div>
    <!-- X轴时间刻度 -->
    <div class="xaxis" v-if="labels.length">
      <span v-for="(t, i) in xTicks" :key="i" :class="t.cls" :style="{ left: t.pct + '%' }">{{ t.text }}</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
const props = withDefaults(defineProps<{
  series: { name: string; color: string; points: (number | null)[] }[]
  unit?: string
  autoMax?: boolean   // true=Y轴按数据峰值缩放（流量），false=固定0-100（百分比）
  labels?: string[]   // X轴标签（如时间 HH:MM），与 points 等长
}>(), { unit: '%', autoMax: false, labels: () => [] })
const W = 800, H = 180

const hasData = computed(() => props.series.some(s => s.points.some(p => p != null)))

// 圆整到好看的刻度上限（1/2/2.5/5 × 10^n）
function niceMax(v: number): number {
  if (v <= 0) return 1
  const exp = Math.floor(Math.log10(v))
  const base = Math.pow(10, exp)
  const f = v / base
  const nf = f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10
  return nf * base
}
const yMax = computed(() => {
  if (!props.autoMax) return 100
  const all = props.series.flatMap(s => s.points.map(p => p ?? 0))
  return niceMax(Math.max(...all, 1) * 1.05)
})
const yTicks = computed(() => [1, 0.75, 0.5, 0.25, 0].map(f => ({ pct: f * 100, val: yMax.value * f })))

function fmtVal(v: number): string {
  const u = (props.unit || '').toLowerCase()
  if (u.includes('kb')) {
    if (v >= 1048576) return (v / 1048576).toFixed(1) + 'G'
    if (v >= 1024) return (v / 1024).toFixed(1) + 'M'
  }
  if (v >= 100) return Math.round(v).toLocaleString()
  if (v >= 10) return v.toFixed(0)
  return v.toFixed(v % 1 ? 1 : 0)
}

const hoverIdx = ref(-1)
const wrap = ref<HTMLElement | null>(null)
const tipStyle = ref<Record<string, string>>({})

function xOf(i: number): number {
  const n = props.series[0]?.points.length || 1
  return n > 1 ? (i / (n - 1)) * W : W / 2
}
function labelAt(i: number): string {
  return props.labels[i] || `#${i + 1}`
}
const xTicks = computed(() => {
  const n = props.labels.length
  if (!n) return []
  const picks = Math.min(4, n - 1) || 0
  const out: { pct: number; text: string; cls: string }[] = []
  for (let k = 0; k <= picks; k++) {
    const i = Math.round((k / (picks || 1)) * (n - 1))
    out.push({
      pct: n > 1 ? (i / (n - 1)) * 100 : 50,
      text: props.labels[i],
      cls: k === 0 ? 'l' : k === picks ? 'r' : '',
    })
  }
  return out
})

function onMove(e: MouseEvent) {
  const el = wrap.value?.querySelector('.plot') as HTMLElement
  if (!el) return
  const rect = el.getBoundingClientRect()
  const ratio = Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width))
  const n = props.series[0]?.points.length || 0
  if (!n) return
  hoverIdx.value = Math.round(ratio * (n - 1))
  const px = ratio * rect.width
  // 靠右时 tooltip 翻到左侧，避免溢出
  tipStyle.value = px > rect.width * 0.6
    ? { right: (rect.width - px + 14) + 'px', top: '8px' }
    : { left: (px + 14) + 'px', top: '8px' }
}

function path(points: (number | null)[]): string {
  if (!points.length) return ''
  const max = yMax.value
  const step = points.length > 1 ? W / (points.length - 1) : W
  let d = ''
  points.forEach((p, i) => {
    const x = i * step
    const y = H - (Math.min(max, Math.max(0, p ?? 0)) / max) * H
    d += (i === 0 ? 'M' : 'L') + x.toFixed(1) + ',' + y.toFixed(1)
  })
  return d
}
</script>

<style scoped>
.chart { position: relative; }
.legend { display: flex; gap: 16px; margin-bottom: 6px; font-size: 12px; color: var(--text-dim); }
.lg i { display: inline-block; width: 10px; height: 3px; border-radius: 2px; margin-right: 5px; vertical-align: middle; }
.body { display: flex; gap: 6px; }
.yaxis { position: relative; width: 46px; flex-shrink: 0; }
.yaxis span { position: absolute; right: 2px; transform: translateY(-50%); font-size: 10px; color: var(--text-dim); white-space: nowrap; font-family: Consolas, monospace; }
.plot { position: relative; flex: 1; min-width: 0; }
.svg { width: 100%; height: 180px; background: var(--bg); border-radius: 8px; border: 1px solid var(--border); display: block; }
.tip { position: absolute; z-index: 5; background: #fffffff5; border: 1px solid var(--control); border-radius: 8px;
  padding: 7px 10px; font-size: 11.5px; pointer-events: none; min-width: 130px; box-shadow: 0 4px 14px rgba(0,0,0,.5); }
.tip-t { color: var(--text-dim); font-size: 10.5px; margin-bottom: 4px; font-family: Consolas, monospace; }
.tip-r { display: flex; align-items: center; gap: 5px; line-height: 1.8; white-space: nowrap; }
.tip-r i { display: inline-block; width: 8px; height: 8px; border-radius: 2px; flex-shrink: 0; }
.tip-r b { color: var(--neon); font-family: Consolas, monospace; }
.xaxis { position: relative; height: 18px; margin-left: 52px; margin-top: 4px; }
.xaxis span { position: absolute; transform: translateX(-50%); font-size: 10px; color: var(--text-dim); white-space: nowrap; font-family: Consolas, monospace; }
.xaxis span.l { transform: translateX(0); }
.xaxis span.r { transform: translateX(-100%); }
.nodata { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; }
</style>
