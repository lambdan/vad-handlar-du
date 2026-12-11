<script setup lang="ts">
import { computed, reactive } from 'vue'
import { DAYS } from '../format'
import ToolTip from './ToolTip.vue'

const props = defineProps<{ buckets: string[]; rows: number[][] }>()
const RAMP = ['#f4f7fb', '#dce9f9', '#b7d2f3', '#8db7ec', '#5e98e4', '#3b80de', '#2a6fcb', '#1f5fae', '#16467f']
const max = computed(() => Math.max(1, ...props.rows.flat()))
const color = (v: number) => (v === 0 ? RAMP[0] : RAMP[Math.max(1, Math.round((v / max.value) * (RAMP.length - 1)))])

const tip = reactive({ visible: false, x: 0, y: 0, text: '' })
function show(e: Event, d: number, b: number, v: number) {
  const r = (e.currentTarget as HTMLElement).getBoundingClientRect()
  Object.assign(tip, { visible: true, x: r.left + r.width / 2, y: r.top, text: `${DAYS[d]} ${props.buckets[b]}: ${v} besök` })
}
const busiest = computed(() => {
  let best = { d: 0, b: 0, v: -1 }
  props.rows.forEach((row, d) => row.forEach((v, b) => { if (v > best.v) best = { d, b, v } }))
  return best
})
defineExpose({ busiest })
</script>

<template>
  <div class="heat" :style="{ gridTemplateColumns: `44px repeat(${buckets.length}, minmax(0, 1fr))` }">
    <span />
    <span v-for="b in buckets" :key="b" class="head">{{ b }}</span>
    <template v-for="(row, d) in rows" :key="d">
      <span class="day">{{ DAYS[d] }}</span>
      <span
        v-for="(v, b) in row"
        :key="b"
        class="cell"
        tabindex="0"
        :aria-label="`${DAYS[d]} ${buckets[b]}: ${v} besök`"
        :style="{ background: color(v) }"
        @mouseenter="show($event, d, b, v)"
        @mouseleave="tip.visible = false"
        @focus="show($event, d, b, v)"
        @blur="tip.visible = false"
      />
    </template>
    <ToolTip :visible="tip.visible" :x="tip.x" :y="tip.y">{{ tip.text }}</ToolTip>
  </div>
</template>

<style scoped>
.heat { display: grid; gap: 4px; font-size: 12px; color: var(--muted); }
.head { text-align: center; white-space: nowrap; }
.day { display: flex; align-items: center; }
.cell { height: 28px; border-radius: 4px; }
.cell:hover, .cell:focus-visible { outline: 2px solid var(--ink); outline-offset: 1px; }
</style>
