<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import type { Purchase } from '../api'
import { chainName, date, kr2, unitLabel } from '../format'
import ToolTip from './ToolTip.vue'

const props = defineProps<{ purchases: Purchase[] }>()
const W = 1000
const H = 260
const PAD = { l: 56, r: 16, t: 16, b: 30 }
const COLORS: Record<string, string> = { coop: 'var(--coop)', ica: 'var(--ica)', other: 'var(--other)' }

const points = computed(() =>
  props.purchases
    .filter((p) => p.amount_ore > 0)
    .map((p) => ({ ...p, t: new Date(p.purchased_at).getTime(), chainKey: ['coop', 'ica'].includes(p.chain) ? p.chain : 'other' })),
)
const unit = computed(() => unitLabel(points.value[points.value.length - 1]?.unit))
const domain = computed(() => {
  const ts = points.value.map((p) => p.t)
  const ps = points.value.map((p) => p.unit_price_ore)
  let t0 = Math.min(...ts)
  let t1 = Math.max(...ts)
  if (t0 === t1) { t0 -= 86400000 * 15; t1 += 86400000 * 15 }
  let p0 = Math.min(...ps)
  let p1 = Math.max(...ps)
  const span = Math.max(p1 - p0, p1 * 0.1, 100)
  // Round the axis to whole kronor (steps of 2 kr when the range is wide).
  const step = span > 2000 ? 200 : 100
  p0 = Math.max(0, Math.floor((p0 - span * 0.1) / step) * step)
  p1 = Math.ceil((p1 + span * 0.1) / step) * step
  if ((p1 - p0) % (2 * step)) p1 += step
  return { t0, t1, p0, p1 }
})
const x = (t: number) => PAD.l + ((t - domain.value.t0) / (domain.value.t1 - domain.value.t0)) * (W - PAD.l - PAD.r)
const y = (p: number) => PAD.t + (1 - (p - domain.value.p0) / (domain.value.p1 - domain.value.p0)) * (H - PAD.t - PAD.b)

const series = computed(() => {
  const by: Record<string, typeof points.value> = {}
  for (const p of points.value) (by[p.chainKey] ??= []).push(p)
  return Object.entries(by).map(([chain, pts]) => ({
    chain,
    color: COLORS[chain],
    path: pts.map((p) => `${x(p.t).toFixed(1)},${y(p.unit_price_ore).toFixed(1)}`).join(' '),
    pts,
  }))
})
const yTicks = computed(() => {
  const { p0, p1 } = domain.value
  return [0, 0.5, 1].map((f) => p0 + (p1 - p0) * f)
})
const xTicks = computed(() => {
  const { t0, t1 } = domain.value
  const y0 = new Date(t0).getFullYear()
  const y1 = new Date(t1).getFullYear()
  const out: { t: number; label: string }[] = []
  if (y1 > y0) {
    for (let yy = y0 + 1; yy <= y1; yy++) out.push({ t: new Date(yy, 0, 1).getTime(), label: String(yy) })
  } else {
    const d0 = new Date(t0)
    for (let m = d0.getMonth() + 1; m <= new Date(t1).getMonth(); m += 2) {
      const t = new Date(y0, m, 1).getTime()
      out.push({ t, label: new Date(t).toLocaleDateString('sv-SE', { month: 'short' }) })
    }
  }
  return out
})

const svg = ref<SVGSVGElement>()
const tip = reactive({ visible: false, x: 0, y: 0, p: null as (typeof points.value)[number] | null })
function move(e: MouseEvent) {
  if (!svg.value || !points.value.length) return
  const r = svg.value.getBoundingClientRect()
  const sx = ((e.clientX - r.left) / r.width) * W
  let best = points.value[0]
  for (const p of points.value) if (Math.abs(x(p.t) - sx) < Math.abs(x(best.t) - sx)) best = p
  tip.p = best
  tip.x = r.left + (x(best.t) / W) * r.width
  tip.y = r.top + (y(best.unit_price_ore) / H) * r.height
  tip.visible = true
}
const latest = computed(() => points.value[points.value.length - 1])
const label = computed(() => {
  const ps = points.value
  if (!ps.length) return ''
  const first = ps[0]
  return `Pris per ${unit.value} från ${kr2(first.unit_price_ore)} kr (${date(first.purchased_at)}) till ${kr2(latest.value.unit_price_ore)} kr (${date(latest.value.purchased_at)})`
})
</script>

<template>
  <div v-if="points.length" class="wrap">
    <svg ref="svg" :viewBox="`0 0 ${W} ${H}`" role="img" :aria-label="label" @mousemove="move" @mouseleave="tip.visible = false">
      <g v-for="t in yTicks" :key="t">
        <line :x1="PAD.l" :x2="W - PAD.r" :y1="y(t)" :y2="y(t)" stroke="#eef0f3" />
        <text :x="PAD.l - 8" :y="y(t) + 4" text-anchor="end" font-size="12" fill="#5b6170">{{ kr2(t) }}</text>
      </g>
      <line :x1="PAD.l" :x2="W - PAD.r" :y1="H - PAD.b" :y2="H - PAD.b" stroke="#c9cdd4" />
      <text v-for="t in xTicks" :key="t.t" :x="x(t.t)" :y="H - 10" font-size="12" fill="#5b6170" text-anchor="middle">{{ t.label }}</text>
      <g v-for="s in series" :key="s.chain">
        <polyline v-if="s.pts.length > 1" :points="s.path" fill="none" :stroke="s.color" stroke-width="2" stroke-linejoin="round" />
        <circle v-for="p in s.pts" :key="p.line_id" :cx="x(p.t)" :cy="y(p.unit_price_ore)" r="3.5" :fill="s.color" stroke="#fff" stroke-width="1.5" />
      </g>
      <g v-if="tip.visible && tip.p">
        <line :x1="x(tip.p.t)" :x2="x(tip.p.t)" :y1="PAD.t" :y2="H - PAD.b" stroke="#16181d" stroke-dasharray="3 3" stroke-width="1" />
        <circle :cx="x(tip.p.t)" :cy="y(tip.p.unit_price_ore)" r="6" :fill="COLORS[tip.p.chainKey]" stroke="#fff" stroke-width="2" />
      </g>
    </svg>
    <ToolTip :visible="tip.visible" :x="tip.x" :y="tip.y">
      <template v-if="tip.p">
        <strong>{{ kr2(tip.p.unit_price_ore) }} kr/{{ unitLabel(tip.p.unit) }}</strong>
        <div>{{ date(tip.p.purchased_at) }} · {{ tip.p.store }}</div>
        <div class="tt-row"><span class="swatch" :style="{ background: COLORS[tip.p.chainKey] }" />{{ chainName(tip.p.chain) }}</div>
      </template>
    </ToolTip>
  </div>
</template>

<style scoped>
svg { width: 100%; height: auto; display: block; }
</style>
