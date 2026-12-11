<script setup lang="ts">
import { computed, reactive } from 'vue'
import { kr } from '../format'
import ToolTip from './ToolTip.vue'

export interface BarSegment {
  key: string
  label: string
  color: string
  value: number // öre
}
export interface Bar {
  label: string
  title: string
  segments: BarSegment[]
  extra?: string
}

const props = withDefaults(defineProps<{ bars: Bar[]; height?: number; highlight?: number | null; dark?: boolean }>(), {
  height: 240,
  highlight: null,
  dark: false,
})

const max = computed(() => Math.max(1, ...props.bars.map((b) => b.segments.reduce((s, x) => s + x.value, 0))))
const nice = computed(() => {
  const raw = max.value / 100
  const mag = 10 ** Math.floor(Math.log10(raw))
  const steps = [1, 2, 2.5, 5, 10].map((s) => s * mag)
  const step = steps.find((s) => raw / s <= 4) ?? 10 * mag
  return Math.ceil(raw / step) * step * 100
})
const gridLines = computed(() => [0.5, 1].map((f) => ({ f, value: nice.value * f })))

const tip = reactive({ visible: false, x: 0, y: 0, bar: null as Bar | null })
function show(e: MouseEvent | FocusEvent, bar: Bar) {
  const r = (e.currentTarget as HTMLElement).getBoundingClientRect()
  tip.x = r.left + r.width / 2
  tip.y = r.top + r.height - barHeight(bar)
  tip.bar = bar
  tip.visible = true
}
const total = (b: Bar) => b.segments.reduce((s, x) => s + x.value, 0)
const barHeight = (b: Bar) => (total(b) / nice.value) * props.height
</script>

<template>
  <div class="chart" :class="{ dark }">
    <div class="plot" :style="{ height: `${height}px` }">
      <div v-for="g in gridLines" :key="g.f" class="grid" :style="{ bottom: `${g.f * height}px` }" aria-hidden="true">
        <span>{{ kr(g.value) }}</span>
      </div>
      <div class="bars">
        <button
          v-for="(b, i) in bars"
          :key="b.label + i"
          type="button"
          class="bar"
          :class="{ dim: highlight !== null && highlight !== i }"
          :aria-label="`${b.title}: ${kr(total(b))}`"
          @mouseenter="show($event, b)"
          @mouseleave="tip.visible = false"
          @focus="show($event, b)"
          @blur="tip.visible = false"
        >
          <span class="stack">
            <template v-for="s in [...b.segments].reverse()" :key="s.key">
              <span
                v-if="s.value > 0"
                class="seg"
                :style="{ height: `${(s.value / nice) * height}px`, background: s.color }"
              />
            </template>
          </span>
        </button>
      </div>
    </div>
    <div class="labels" aria-hidden="true">
      <span v-for="(b, i) in bars" :key="b.label + i">{{ b.label }}</span>
    </div>
    <ToolTip :visible="tip.visible" :x="tip.x" :y="tip.y">
      <template v-if="tip.bar">
        <strong>{{ tip.bar.title }}: {{ kr(total(tip.bar)) }}</strong>
        <template v-if="tip.bar.segments.filter((s) => s.value > 0).length > 1">
          <div v-for="s in tip.bar.segments.filter((x) => x.value > 0)" :key="s.key" class="tt-row">
            <span class="swatch" :style="{ background: s.color }" />{{ s.label }} {{ kr(s.value) }}
          </div>
        </template>
        <div v-if="tip.bar.extra">{{ tip.bar.extra }}</div>
      </template>
    </ToolTip>
  </div>
</template>

<style scoped>
.chart { display: flex; flex-direction: column; gap: 6px; }
.plot { position: relative; border-bottom: 1px solid var(--axis); margin-top: 16px; }
.grid { position: absolute; left: 0; right: 0; border-top: 1px dashed var(--line); }
.grid span { position: absolute; left: 0; bottom: 2px; font-size: 11px; color: var(--muted); background: var(--surface); padding-right: 4px; }
.bars { position: absolute; inset: 0; display: flex; align-items: flex-end; gap: 8px; padding-left: 64px; }
.bar { flex: 1 1 0; height: 100%; display: flex; align-items: flex-end; border: none; background: none; padding: 0; cursor: default; min-width: 0; }
.bar:hover .stack, .bar:focus-visible .stack { filter: brightness(0.92); }
.bar.dim .stack { opacity: 0.45; }
.stack { width: 100%; display: flex; flex-direction: column; gap: 2px; }
.stack .seg:first-child { border-radius: 4px 4px 0 0; }
.labels { display: flex; gap: 8px; padding-left: 64px; font-size: 12px; color: var(--muted); }
.labels span { flex: 1 1 0; text-align: center; min-width: 0; overflow: hidden; text-overflow: clip; }
.dark .plot { border-bottom-color: #3a4458; }
.dark .grid { border-top-color: #2b3446; }
.dark .grid span { background: #1b2232; color: #b9c1d0; }
.dark .labels { color: #b9c1d0; }
</style>
