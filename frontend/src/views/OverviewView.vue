<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { api, type Overview } from '../api'
import HeatMap from '../components/HeatMap.vue'
import StackedBars, { type Bar } from '../components/StackedBars.vue'
import { DAYS_PLURAL, MONTHS, MONTHS_LONG, chainName, kr, num, pct } from '../format'
import { state } from '../state'

const data = ref<Overview | null>(null)
const error = ref('')

async function load() {
  if (state.year === undefined) return
  error.value = ''
  try {
    data.value = await api.get<Overview>('/api/stats/overview', { year: state.year ?? undefined })
  } catch (e) {
    error.value = (e as Error).message
  }
}
watch(() => state.year, load, { immediate: true })

const COLORS = { coop: 'var(--coop)', ica: 'var(--ica)', other: 'var(--other)' }
const usedChains = computed(() => {
  const s = data.value?.series ?? []
  return (['coop', 'ica', 'other'] as const).filter((c) => s.some((p) => p[c] > 0))
})
const bars = computed<Bar[]>(() =>
  (data.value?.series ?? []).map((p) => ({
    label: data.value?.period === 'month' ? MONTHS[p.period - 1] : String(p.period),
    title: data.value?.period === 'month' ? `${MONTHS_LONG[p.period - 1]} ${data.value.year}` : String(p.period),
    extra: `${p.visits} besök`,
    segments: usedChains.value.map((c) => ({ key: c, label: chainName(c), color: COLORS[c], value: p[c] })),
  })),
)
const change = computed(() => {
  const d = data.value
  if (!d || !d.year || !d.previous_spent) return null
  return ((d.totals.spent - d.previous_spent) / d.previous_spent) * 100
})
const maxStore = computed(() => Math.max(1, ...(data.value?.stores ?? []).map((s) => s.spent)))
const cats = computed(() => (data.value?.categories ?? []).filter((c) => c.spent > 0))
const maxCat = computed(() => Math.max(1, ...cats.value.map((c) => c.spent)))
const busiest = computed(() => {
  const rows = data.value?.heatmap.rows ?? []
  let best = { d: 0, b: 0, v: 0 }
  rows.forEach((row, d) => row.forEach((v, b) => { if (v > best.v) best = { d, b, v } }))
  return best.v ? { day: DAYS_PLURAL[best.d], time: data.value!.heatmap.buckets[best.b], visits: best.v } : null
})
const title = computed(() => (state.year === null ? 'Alla år' : `Översikt ${state.year}`))
</script>

<template>
  <main class="page">
    <div v-if="error" class="error-box">{{ error }}</div>
    <div v-if="state.years.length === 0" class="card empty">
      <h1>Inga kvitton än</h1>
      <p>Ladda upp PDF-kvitton från Coop-appen eller ICA via Kivra för att se din statistik.</p>
      <RouterLink to="/importera" class="btn primary">Importera kvitton</RouterLink>
    </div>
    <template v-else-if="data">
      <div class="page-head">
        <div>
          <h1>{{ title }}</h1>
          <p>{{ data.totals.visits }} kvitton från {{ data.stores.length }} {{ data.stores.length === 1 ? 'butik' : 'butiker' }}</p>
        </div>
        <RouterLink v-if="data.year" :to="`/sammanfattning/${data.year}`" class="btn primary">Se ditt år {{ data.year }} →</RouterLink>
      </div>

      <RouterLink v-if="data.review_count" to="/kvitton?status=review" class="card warn review-link">
        <strong>{{ data.review_count }} {{ data.review_count === 1 ? 'kvitto behöver' : 'kvitton behöver' }} granskas</strong>
        <span class="muted">Raderna stämmer inte med totalen. Granska →</span>
      </RouterLink>

      <RouterLink v-if="data.uncategorized.n" to="/produkter/granska" class="card review-link">
        <strong>{{ data.uncategorized.n }} {{ data.uncategorized.n === 1 ? 'produkt saknar' : 'produkter saknar' }} kategori</strong>
        <span class="muted">Gå igenom dem en i taget →</span>
      </RouterLink>

      <section aria-label="Nyckeltal" class="kpis">
        <div class="kpi">
          <span class="label">Handlat för</span>
          <span class="value">{{ kr(data.totals.spent) }}</span>
          <span v-if="change !== null" class="sub" :class="change > 0 ? 'up' : 'down'">{{ change > 0 ? '▲' : '▼' }} {{ pct(Math.abs(change)) }} mot {{ data.previous_is_ytd ? 'samma period ' : '' }}{{ data.year! - 1 }}</span>
          <span v-else class="sub">{{ kr(data.totals.per_day) }} per dag</span>
        </div>
        <div class="kpi">
          <span class="label">Butiksbesök</span>
          <span class="value">{{ data.totals.visits }}</span>
          <span class="sub">{{ num(data.totals.per_week) }} per vecka</span>
        </div>
        <div class="kpi">
          <span class="label">Snittkorg</span>
          <span class="value">{{ kr(data.totals.avg_basket) }}</span>
          <span class="sub">median {{ kr(data.totals.median_basket) }}</span>
        </div>
        <div class="kpi">
          <span class="label">Sparat på erbjudanden &amp; bonus</span>
          <span class="value">{{ kr(data.totals.saved) }}</span>
          <span class="sub down" v-if="data.totals.spent">{{ pct((data.totals.saved / (data.totals.spent + data.totals.saved)) * 100) }} av ordinarie pris</span>
        </div>
      </section>

      <section class="row">
        <div class="card grow">
          <div class="card-head">
            <h2>Utgifter per {{ data.period === 'month' ? 'månad' : 'år' }}</h2>
            <div v-if="usedChains.length > 1" class="legend">
              <span v-for="c in usedChains" :key="c"><span class="swatch" :style="{ background: COLORS[c] }" />{{ chainName(c) }}</span>
            </div>
          </div>
          <StackedBars :bars="bars" />
        </div>
        <div class="card side">
          <h2>Favoritbutiker</h2>
          <div class="stores">
            <div v-for="s in data.stores.slice(0, 6)" :key="s.id" class="store">
              <div class="store-row"><span class="name">{{ s.name }}</span><span class="num">{{ kr(s.spent) }}</span></div>
              <div class="track"><div :style="{ width: `${(s.spent / maxStore) * 100}%`, background: COLORS[s.chain as 'coop'] ?? COLORS.other }" /></div>
              <div class="muted small">{{ s.visits }} besök · snitt {{ kr(s.avg_basket) }}</div>
            </div>
          </div>
          <RouterLink to="/kvitton" class="small">Alla kvitton →</RouterLink>
        </div>
      </section>

      <section class="row">
        <div class="card half">
          <div>
            <h2>När du handlar</h2>
            <p class="muted small">Besök per veckodag och tid. Mörkare = fler besök.</p>
          </div>
          <HeatMap :buckets="data.heatmap.buckets" :rows="data.heatmap.rows" />
          <p v-if="busiest">Oftast: <strong>{{ busiest.day }} {{ busiest.time }}</strong>, {{ busiest.visits }} besök.</p>
        </div>
        <div class="card half">
          <h2>Vart pengarna tar vägen</h2>
          <div class="cats">
            <RouterLink
              v-for="c in cats.slice(0, 9)"
              :key="c.slug ?? 'none'"
              :to="{ path: '/produkter', query: { category: c.slug ?? 'none' } }"
              class="cat"
            >
              <span>{{ c.name }}</span>
              <span class="track"><span :style="{ width: `${(c.spent / maxCat) * 100}%` }" :class="{ none: !c.slug }" /></span>
              <span class="num r">{{ kr(c.spent) }}</span>
            </RouterLink>
          </div>
          <p v-if="data.uncategorized.n" class="muted small">
            {{ data.uncategorized.n }} av {{ data.uncategorized.total }} produkter saknar kategori.
            <RouterLink :to="{ path: '/produkter', query: { category: 'none' } }">Sortera dem →</RouterLink>
          </p>
        </div>
      </section>

      <section class="card">
        <div class="card-head">
          <h2>Mest köpta</h2>
          <RouterLink to="/produkter" class="small">Alla produkter →</RouterLink>
        </div>
        <div class="table-wrap">
          <table class="t">
            <thead>
              <tr>
                <th scope="col" style="width: 36%">Produkt</th>
                <th scope="col" style="width: 18%">Kategori</th>
                <th scope="col" class="r" style="width: 14%">Köpt</th>
                <th scope="col" class="r" style="width: 16%">Summa</th>
                <th scope="col" class="r" style="width: 16%">Prisändring</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="p in data.top_products" :key="p.id">
                <th scope="row"><RouterLink :to="`/produkter/${p.id}`">{{ p.name }}</RouterLink></th>
                <td class="muted">{{ p.category ?? '—' }}</td>
                <td class="num r">{{ p.times }}×</td>
                <td class="num r">{{ kr(p.spent) }}</td>
                <td class="num r" :class="p.price_change && p.price_change > 0 ? 'up' : p.price_change && p.price_change < 0 ? 'down' : 'muted'">
                  <template v-if="p.price_change === null || p.price_change === 0">±0 %</template>
                  <template v-else>{{ p.price_change > 0 ? '▲' : '▼' }} {{ pct(Math.abs(p.price_change)) }}</template>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </template>
    <p v-else class="loading">Laddar…</p>
  </main>
</template>

<style scoped>
.review-link { flex-direction: row; flex-wrap: wrap; justify-content: space-between; align-items: center; color: var(--ink); padding: 16px 20px; }
.review-link:hover { text-decoration: none; color: var(--ink); filter: brightness(0.98); }
.stores { display: flex; flex-direction: column; gap: 14px; }
.store { display: flex; flex-direction: column; gap: 6px; }
.store-row { display: flex; justify-content: space-between; gap: 8px; font-size: 14px; }
.store-row .name { font-weight: 500; }
.track { height: 8px; background: var(--track); border-radius: 4px; display: block; }
.track > * { height: 100%; border-radius: 4px; display: block; }
.cats { display: flex; flex-direction: column; gap: 4px; }
.cat { display: grid; grid-template-columns: 140px minmax(0, 1fr) 90px; align-items: center; gap: 10px; font-size: 14px; color: var(--ink); padding: 4px 6px; margin: 0 -6px; border-radius: 6px; }
.cat:hover { background: var(--surface-2); text-decoration: none; color: var(--ink); }
.cat .track { height: 14px; }
.cat .track span { background: var(--coop); border-radius: 0 4px 4px 0; }
.cat .track span.none { background: var(--other); }
.r { text-align: right; }
</style>
