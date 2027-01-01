<template>
  <div class="gauge">
    <svg width="52" height="52" viewBox="0 0 52 52">
      <circle cx="26" cy="26" r="21" fill="none" stroke="var(--border)" stroke-width="5" />
      <circle cx="26" cy="26" r="21" fill="none" :stroke="color" stroke-width="5"
        stroke-linecap="round" :stroke-dasharray="circ" :stroke-dashoffset="offset"
        transform="rotate(-90 26 26)" style="transition: stroke-dashoffset .5s" />
      <text x="26" y="30" text-anchor="middle" :fill="color" font-size="12" font-weight="600">
        {{ value == null ? '-' : Math.round(value) }}
      </text>
    </svg>
    <div class="g-label dim">{{ label }}</div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
const props = defineProps<{ label: string; value: number | null }>()
const circ = 2 * Math.PI * 21
const offset = computed(() => {
  const v = props.value == null ? 0 : Math.min(100, Math.max(0, props.value))
  return circ * (1 - v / 100)
})
const color = computed(() => {
  const v = props.value ?? 0
  return v >= 90 ? 'var(--red)' : v >= 70 ? 'var(--yellow)' : 'var(--neon)'
})
</script>

<style scoped>
.gauge { text-align: center; }
.g-label { font-size: 11px; margin-top: -2px; }
</style>
