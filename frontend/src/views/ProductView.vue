<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, type Category, type ProductDetail } from '../api'
import PriceChart from '../components/PriceChart.vue'
import { chainName, date, googleUrl, dateLong, kr, kr2, pct, qty, unitLabel } from '../format'

const route = useRoute()
const router = useRouter()
const p = ref<ProductDetail | null>(null)
const categories = ref<Category[]>([])
const error = ref('')
const renaming = ref(false)
const newName = ref('')

async function load() {
  try {
    p.value = await api.get<ProductDetail>(`/api/products/${route.params.id}`)
  } catch (e) {
    error.value = (e as Error).message
  }
}
load()
api.get<Category[]>('/api/categories').then((c) => (categories.value = c))

const priced = computed(() => (p.value?.purchases ?? []).filter((x) => x.amount_ore > 0))
const first = computed(() => priced.value[0])
const last = computed(() => priced.value[priced.value.length - 1])
const change = computed(() =>
  first.value && last.value && first.value.unit_price_ore
    ? ((last.value.unit_price_ore - first.value.unit_price_ore) / first.value.unit_price_ore) * 100
    : null,
)
const cheapest = computed(() => {
  const cp = p.value?.chain_prices ?? []
  if (cp.length < 2) return null
  return { chain: cp[0].chain, diff: cp[cp.length - 1].avg_price - cp[0].avg_price }
})
const usedChains = computed(() => [...new Set(priced.value.map((x) => (['coop', 'ica'].includes(x.chain) ? x.chain : 'other')))])
const recent = computed(() => [...(p.value?.purchases ?? [])].reverse().slice(0, 25))

async function setCategory(e: Event) {
  if (!p.value) return
  await api.patch(`/api/products/${p.value.id}`, { category: (e.target as HTMLSelectElement).value })
  load()
}
async function rename() {
  if (!p.value || !newName.value.trim()) return
  await api.patch(`/api/products/${p.value.id}`, { name: newName.value })
  renaming.value = false
  load()
}
async function merge(otherId: number) {
  if (!p.value) return
  await api.post(`/api/products/${p.value.id}/merge`, { source_ids: [otherId] })
  load()
}
async function notSame(otherId: number) {
  if (!p.value) return
  await api.post(`/api/products/${p.value.id}/not-same`, { other_id: otherId })
  load()
}
async function split(aliasId: number) {
  const res = await api.post<{ id: number }>(`/api/products/aliases/${aliasId}/split`)
  router.push(`/produkter/${res.id}`)
}
const COLORS: Record<string, string> = { coop: 'var(--coop)', ica: 'var(--ica)', other: 'var(--other)' }
</script>

<template>
  <main class="page">
    <RouterLink to="/produkter" class="small">← Produkter</RouterLink>
    <div v-if="error" class="error-box">{{ error }}</div>
    <template v-if="p">
      <div class="page-head">
        <div class="title">
          <h1 v-if="!renaming">{{ p.name }}</h1>
          <form v-else class="rename" @submit.prevent="rename">
            <input v-model="newName" class="input" aria-label="Nytt namn" />
            <button class="btn primary" type="submit">Spara</button>
            <button class="btn" type="button" @click="renaming = false">Avbryt</button>
          </form>
          <div class="meta">
            <label class="cat">
              <span class="muted">Kategori</span>
              <select class="input" :value="p.category ?? ''" @change="setCategory">
                <option value="">Ingen</option>
                <option v-for="c in categories" :key="c.slug" :value="c.slug">{{ c.name }}</option>
              </select>
            </label>
            <span v-if="p.category_source === 'rule'" class="chip neutral">Automatisk</span>
          </div>
        </div>
        <div v-if="!renaming" class="head-actions">
          <a class="btn" :href="googleUrl(p)" target="_blank" rel="noopener noreferrer">Googla</a>
          <button class="btn" type="button" @click="(newName = p.name), (renaming = true)">Byt namn</button>
        </div>
      </div>

      <section aria-label="Nyckeltal" class="kpis">
        <div class="kpi"><span class="label">Köpt</span><span class="value">{{ p.purchases.length }} gånger</span><span class="sub" v-if="p.purchases.length">sedan {{ date(p.purchases[0].purchased_at) }}</span></div>
        <div class="kpi"><span class="label">Summa</span><span class="value">{{ kr(p.spent_ore) }}</span><span class="sub" v-if="p.this_year">{{ kr(p.spent_this_year_ore) }} under {{ p.this_year }}</span></div>
        <div v-if="last" class="kpi">
          <span class="label">Pris nu</span><span class="value">{{ kr2(last.unit_price_ore) }} kr</span>
          <span class="sub" :class="change && change > 0 ? 'up' : change && change < 0 ? 'down' : ''">
            <template v-if="change && Math.abs(change) >= 0.5">{{ change > 0 ? '▲' : '▼' }} {{ pct(Math.abs(change)) }} sedan första köpet</template>
            <template v-else>per {{ unitLabel(last.unit) }}, oförändrat</template>
          </span>
        </div>
        <div v-if="cheapest" class="kpi"><span class="label">Billigast på</span><span class="value">{{ chainName(cheapest.chain) }}</span><span class="sub">{{ kr2(cheapest.diff) }} kr billigare i snitt</span></div>
      </section>

      <section v-if="priced.length > 1" class="card">
        <div class="card-head">
          <h2>Pris per {{ unitLabel(last?.unit) }} över tid</h2>
          <div v-if="usedChains.length > 1" class="legend">
            <span v-for="c in usedChains" :key="c"><span class="swatch" :style="{ background: COLORS[c] }" />{{ chainName(c) }}</span>
          </div>
        </div>
        <PriceChart :purchases="p.purchases" />
      </section>

      <section class="row">
        <div class="card half">
          <h2>Namn på kvittona</h2>
          <p class="muted small">Butikerna skriver samma vara på olika sätt. Alla dessa räknas som den här produkten.</p>
          <ul class="aliases">
            <li v-for="a in p.aliases" :key="a.id">
              <span class="mono">{{ a.raw_name }}</span>
              <span class="muted small">{{ a.chain ? chainName(a.chain) + ' · ' : '' }}{{ a.count }}×</span>
              <button v-if="p.aliases.length > 1" class="btn small" type="button" @click="split(a.id)">Dela upp</button>
            </li>
          </ul>
        </div>
        <div v-if="p.suggestions.length" class="card half warn">
          <h2>Kanske samma produkt</h2>
          <p class="muted small">Hittad via liknande namn. Sammanslagning flyttar alla köp hit.</p>
          <div v-for="s in p.suggestions" :key="s.id" class="sugg">
            <div>
              <RouterLink :to="`/produkter/${s.id}`" class="mono">{{ s.raw_name }}</RouterLink>
              <div class="muted small">{{ s.name }} · {{ s.count }}× · {{ Math.round(s.score * 100) }} % lika</div>
            </div>
            <div class="sugg-actions">
              <button class="btn primary small" type="button" @click="merge(s.id)">Slå ihop</button>
              <button class="btn small" type="button" @click="notSame(s.id)">Inte samma</button>
            </div>
          </div>
        </div>
      </section>

      <section class="card">
        <h2>Senaste köpen</h2>
        <div class="table-wrap">
          <table class="t">
            <thead>
              <tr>
                <th scope="col" style="width: 24%">Datum</th>
                <th scope="col" style="width: 30%">Butik</th>
                <th scope="col" class="r" style="width: 14%">Antal</th>
                <th scope="col" class="r" style="width: 14%">Styckpris</th>
                <th scope="col" class="r" style="width: 18%">Betalt</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="x in recent" :key="x.line_id">
                <th scope="row"><RouterLink :to="`/kvitton/${x.receipt_id}`">{{ dateLong(x.purchased_at) }}</RouterLink></th>
                <td>{{ x.store }}</td>
                <td class="num r">{{ qty(x.qty, x.unit) }}</td>
                <td class="num r">{{ kr2(x.unit_price_ore) }}</td>
                <td class="num r">
                  {{ kr2(x.net_ore) }}
                  <span v-if="x.net_ore < x.amount_ore" class="down small">−{{ kr2(x.amount_ore - x.net_ore) }}</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </template>
    <p v-else-if="!error" class="loading">Laddar…</p>
  </main>
</template>

<style scoped>
.head-actions { display: flex; gap: 8px; }
.title { display: flex; flex-direction: column; gap: 10px; }
.meta { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; font-size: 14px; }
.cat { display: flex; align-items: center; gap: 8px; }
.cat .input { min-height: 40px; padding: 6px 10px; }
.rename { display: flex; gap: 8px; flex-wrap: wrap; }
.rename .input { min-width: 320px; font-size: 20px; }
.aliases { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
.aliases li { display: flex; align-items: center; gap: 10px; padding: 8px 8px 8px 12px; background: var(--surface-2); border-radius: 8px; font-size: 13px; }
.aliases li .mono { flex: 1; }
.sugg { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 10px; padding: 12px; background: #fff; border-radius: 10px; }
.sugg .mono { font-size: 13px; color: var(--ink); }
.sugg-actions { display: flex; gap: 8px; }
.r { text-align: right; }
</style>
