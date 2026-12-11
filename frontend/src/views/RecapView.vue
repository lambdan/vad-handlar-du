<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api, type Recap } from '../api'
import StackedBars, { type Bar } from '../components/StackedBars.vue'
import { DAYS_PLURAL, MONTHS, MONTHS_LONG, date, kr, kr2, num, pct } from '../format'
import { state } from '../state'

const route = useRoute()
const year = computed(() => Number(route.params.year) || state.years[0])
const data = ref<Recap | null>(null)
const error = ref('')

watch(year, async (y) => {
  if (!y) return
  data.value = null
  try {
    data.value = await api.get<Recap>(`/api/stats/recap/${y}`)
  } catch (e) {
    error.value = (e as Error).message
  }
}, { immediate: true })

const busiestIdx = computed(() => {
  const m = data.value?.months ?? []
  let best = 0
  m.forEach((x, i) => { if (x.spent > m[best].spent) best = i })
  return best
})
const bars = computed<Bar[]>(() =>
  (data.value?.months ?? []).map((m, i) => ({
    label: MONTHS[i],
    title: MONTHS_LONG[i],
    extra: `${m.visits} besök`,
    segments: [{ key: 's', label: 'Utgifter', color: i === busiestIdx.value ? '#338ced' : '#4a5f86', value: m.spent }],
  })),
)
const visitsDelta = computed(() => {
  const d = data.value
  if (!d || !d.previous.visits) return null
  return d.totals.visits - d.previous.visits
})
const most = computed(() => data.value?.most_bought[0])
const climber = computed(() => data.value?.price_climbers.find((c) => c.change > 0))
</script>

<template>
  <div class="recap">
    <main class="page">
      <div class="head">
        <p class="kicker">Ditt matår</p>
        <nav aria-label="År" class="years">
          <RouterLink v-for="y in [...state.years].reverse()" :key="y" :to="`/sammanfattning/${y}`" :class="{ active: y === year }">{{ y }}</RouterLink>
        </nav>
      </div>
      <div v-if="error" class="error-box">{{ error }}</div>
      <p v-if="!state.years.length" class="lead">Inga kvitton än. <RouterLink to="/importera">Importera</RouterLink> några först.</p>
      <template v-else-if="data && !data.empty">
        <section class="hero">
          <h1 class="num">{{ kr(data.totals.spent) }}</h1>
          <p class="lead">
            På {{ data.totals.visits }} butiksbesök under {{ data.year }}. Det är {{ kr(data.totals.per_day) }} om dagen<template v-if="visitsDelta !== null">,
              och {{ Math.abs(visitsDelta) }} {{ visitsDelta >= 0 ? 'fler' : 'färre' }} besök än året innan</template>.
          </p>
        </section>

        <section class="cards">
          <article class="tile">
            <span class="label">Din butik</span>
            <strong class="big">{{ data.favorite_store.name }}</strong>
            <p>{{ data.favorite_store.visits }} besök och {{ data.favorite_store.share }} % av allt du handlat för. Oftast på {{ DAYS_PLURAL[data.favorite_store.usual_dow - 1] }} ({{ data.favorite_store.usual_dow_visits }} gånger).</p>
          </article>
          <article v-if="most" class="tile blue">
            <span class="label">Mest köpt</span>
            <strong class="big"><RouterLink :to="`/produkter/${most.id}`">{{ most.name }}</RouterLink>, {{ most.times }} gånger</strong>
            <p v-if="data.most_bought[1]">Tvåa: {{ data.most_bought[1].name }} ({{ data.most_bought[1].times }} gånger)<template v-if="data.most_bought[2]">, trea: {{ data.most_bought[2].name }} ({{ data.most_bought[2].times }})</template>.</p>
          </article>
          <article class="tile">
            <span class="label">Största handlingen</span>
            <strong class="big num">{{ kr(data.biggest_trip.total_ore) }}</strong>
            <p>{{ data.biggest_trip.store }}, {{ date(data.biggest_trip.at) }}. {{ data.biggest_trip.items }} rader. <RouterLink :to="`/kvitton/${data.biggest_trip.id}`">Visa kvitto</RouterLink></p>
          </article>
          <article v-if="climber" class="tile">
            <span class="label">Störst prisökning</span>
            <strong class="big"><RouterLink :to="`/produkter/${climber.id}`">{{ climber.name }}</RouterLink> +{{ pct(climber.change) }}</strong>
            <p>Från {{ kr2(climber.first_price) }} till {{ kr2(climber.last_price) }} kr. Du köpte den {{ climber.times }} gånger ändå.</p>
          </article>
          <article class="tile orange">
            <span class="label">Sparat på erbjudanden</span>
            <strong class="big num">{{ kr(data.totals.saved) }}</strong>
            <p v-if="data.best_deal">Bästa dealen: ”{{ data.best_deal.label }}”, {{ data.best_deal.times }} gånger, {{ kr(data.best_deal.saved) }} totalt.</p>
          </article>
          <article v-if="data.deposit.paid || data.deposit.returned" class="tile">
            <span class="label">Pant</span>
            <strong class="big num">{{ kr(data.deposit.returned) }} tillbaka</strong>
            <p>Du betalade {{ kr(data.deposit.paid) }} i pant och pantade {{ data.deposit.return_trips }} gånger.</p>
          </article>
        </section>

        <section class="panel">
          <div class="panel-head">
            <h2>Året månad för månad</h2>
            <span class="muted-d">Dyrast: <strong>{{ MONTHS_LONG[busiestIdx] }}, {{ kr(data.months[busiestIdx].spent) }}</strong></span>
          </div>
          <StackedBars :bars="bars" :height="180" dark />
        </section>

        <section class="cards two">
          <article class="tile">
            <h2>Nytt i år</h2>
            <p>Du köpte {{ data.new_products.count }} produkter du aldrig köpt förut<template v-if="data.new_products.stuck.length">. De som blev kvar:
              <template v-for="(n, i) in data.new_products.stuck" :key="n.id"><RouterLink :to="`/produkter/${n.id}`"><strong>{{ n.name }}</strong></RouterLink>{{ i < data.new_products.stuck.length - 1 ? ', ' : '' }}</template></template>.
            </p>
          </article>
          <article class="tile">
            <h2>Snacksindex</h2>
            <p v-if="data.snacks.spent">{{ kr(data.snacks.spent) }} på snacks &amp; godis, {{ num(data.snacks.share) }} % av totalen. {{ data.snacks.friday_share }} % av det köptes på en fredag.</p>
            <p v-else>Inga snacks eller godis i år. Imponerande.</p>
          </article>
        </section>
      </template>
      <p v-else-if="data?.empty" class="lead">Inga kvitton från {{ year }}.</p>
      <p v-else class="lead">Laddar…</p>
    </main>
  </div>
</template>

<style scoped>
.recap { background: #0f1420; color: #f2f4f8; min-height: calc(100vh - 65px); }
.recap :deep(a) { color: #9cc3f5; }
.recap :deep(a:hover) { color: #c6dcf9; }
.head { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px; }
.kicker { font-size: 15px; color: #b9c1d0; letter-spacing: 0.08em; text-transform: uppercase; }
.years { display: flex; gap: 6px; flex-wrap: wrap; }
.years a { padding: 10px 14px; border-radius: 999px; border: 1px solid #2b3446; color: #b9c1d0; font-size: 14px; }
.years a:hover { text-decoration: none; border-color: #4a5f86; }
.years a.active { background: #f2f4f8; color: #0f1420; font-weight: 600; border-color: #f2f4f8; }
.hero { padding: 32px 0 8px; display: flex; flex-direction: column; gap: 12px; }
.hero h1 { font-size: clamp(56px, 10vw, 96px); line-height: 1; letter-spacing: -0.04em; }
.lead { font-size: 21px; color: #d5dae3; max-width: 760px; line-height: 1.45; }
.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 20px; }
.tile { background: #1b2232; border-radius: 20px; padding: 28px; display: flex; flex-direction: column; gap: 10px; }
.tile .label { font-size: 14px; color: #b9c1d0; }
.tile .big { font-family: var(--display); font-size: 32px; font-weight: 600; line-height: 1.15; }
.tile p { font-size: 16px; color: #d5dae3; line-height: 1.55; }
.tile h2 { font-family: var(--display); font-size: 22px; }
.tile.blue { background: #338ced; color: #0b1220; }
.tile.blue .label, .tile.blue p { color: #0b1220; }
.tile.blue :deep(a) { color: #0b1220; text-decoration: underline; }
.tile.orange { background: #e76624; color: #160a03; }
.tile.orange .label, .tile.orange p { color: #160a03; }
.panel { background: #1b2232; border-radius: 20px; padding: 28px; display: flex; flex-direction: column; gap: 18px; }
.panel-head { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 8px; align-items: baseline; }
.panel-head h2 { font-family: var(--display); font-size: 24px; }
.muted-d { font-size: 14px; color: #b9c1d0; }
.muted-d strong { color: #f2f4f8; }
</style>
