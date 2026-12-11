<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, type Category, type ProductRow } from '../api'
import { date, kr, kr2, unitLabel } from '../format'

const route = useRoute()
const router = useRouter()
const q = ref(typeof route.query.q === 'string' ? route.query.q : '')
const category = ref(typeof route.query.category === 'string' ? route.query.category : '')
const sort = ref(typeof route.query.sort === 'string' ? route.query.sort : 'times')
const page = ref(0)
const PAGE = 100
const data = ref<{ total: number; items: ProductRow[] } | null>(null)
const categories = ref<Category[]>([])
const selected = ref<Set<number>>(new Set())
const bulkCat = ref('')
const error = ref('')

api.get<Category[]>('/api/categories').then((c) => (categories.value = c))

let timer: number | undefined
async function load() {
  try {
    data.value = await api.get('/api/products', {
      q: q.value, category: category.value, sort: sort.value, limit: PAGE, offset: page.value * PAGE,
    })
  } catch (e) {
    error.value = (e as Error).message
  }
}
watch([category, sort, page], () => { syncQuery(); load() }, { immediate: true })
watch(q, () => {
  clearTimeout(timer)
  timer = window.setTimeout(() => { page.value = 0; syncQuery(); load() }, 250)
})
watch([category, sort], () => { page.value = 0; selected.value = new Set() })
function syncQuery() {
  const query: Record<string, string> = {}
  if (q.value) query.q = q.value
  if (category.value) query.category = category.value
  if (sort.value !== 'times') query.sort = sort.value
  router.replace({ query })
}

function toggle(id: number) {
  const s = new Set(selected.value)
  if (s.has(id)) s.delete(id)
  else s.add(id)
  selected.value = s
}
const allSelected = computed(() => !!data.value?.items.length && data.value.items.every((p) => selected.value.has(p.id)))
function toggleAll() {
  selected.value = allSelected.value ? new Set() : new Set(data.value?.items.map((p) => p.id))
}
async function applyBulk() {
  if (!bulkCat.value || !selected.value.size) return
  await api.post('/api/products/bulk-category', { product_ids: [...selected.value], category: bulkCat.value })
  selected.value = new Set()
  bulkCat.value = ''
  load()
}
async function merge() {
  const ids = [...selected.value]
  const items = data.value?.items.filter((p) => ids.includes(p.id)) ?? []
  if (items.length < 2) return
  const target = [...items].sort((a, b) => b.times - a.times)[0]
  if (!confirm(`Slå ihop ${items.length} produkter till ”${target.name}”?`)) return
  await api.post(`/api/products/${target.id}/merge`, { source_ids: ids.filter((i) => i !== target.id) })
  selected.value = new Set()
  load()
}
const pages = computed(() => Math.ceil((data.value?.total ?? 0) / PAGE))
</script>

<template>
  <main class="page">
    <div class="page-head">
      <div>
        <h1>Produkter</h1>
        <p v-if="data">{{ data.total }} produkter</p>
      </div>
    </div>
    <div class="toolbar">
      <label class="field grow">
        <span>Sök</span>
        <input v-model="q" class="input" type="search" placeholder="t.ex. mjölk" />
      </label>
      <label class="field">
        <span>Kategori</span>
        <select v-model="category" class="input">
          <option value="">Alla</option>
          <option value="none">Utan kategori</option>
          <option v-for="c in categories" :key="c.slug" :value="c.slug">{{ c.name }}</option>
        </select>
      </label>
      <label class="field">
        <span>Sortera</span>
        <select v-model="sort" class="input">
          <option value="times">Antal köp</option>
          <option value="spent">Summa</option>
          <option value="last">Senast köpt</option>
          <option value="name">Namn</option>
        </select>
      </label>
    </div>

    <div v-if="selected.size" class="bulk card">
      <strong>{{ selected.size }} valda</strong>
      <select v-model="bulkCat" class="input" aria-label="Kategori för valda">
        <option value="">Välj kategori…</option>
        <option v-for="c in categories" :key="c.slug" :value="c.slug">{{ c.name }}</option>
      </select>
      <button class="btn" type="button" :disabled="!bulkCat" @click="applyBulk">Sätt kategori</button>
      <button class="btn" type="button" :disabled="selected.size < 2" @click="merge">Slå ihop</button>
      <button class="btn" type="button" @click="selected = new Set()">Avmarkera</button>
    </div>

    <div v-if="error" class="error-box">{{ error }}</div>
    <section class="card">
      <p v-if="!data" class="loading">Laddar…</p>
      <p v-else-if="!data.items.length" class="empty">Inga produkter hittades.</p>
      <div v-else class="table-wrap">
        <table class="t">
          <thead>
            <tr>
              <th scope="col" style="width: 5%"><input type="checkbox" :checked="allSelected" aria-label="Markera alla" @change="toggleAll" /></th>
              <th scope="col" style="width: 35%">Produkt</th>
              <th scope="col" style="width: 18%">Kategori</th>
              <th scope="col" class="r" style="width: 10%">Köpt</th>
              <th scope="col" class="r" style="width: 12%">Summa</th>
              <th scope="col" class="r" style="width: 10%">Senaste pris</th>
              <th scope="col" class="r" style="width: 10%">Senast</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="p in data.items" :key="p.id">
              <td><input type="checkbox" :checked="selected.has(p.id)" :aria-label="`Markera ${p.name}`" @change="toggle(p.id)" /></td>
              <th scope="row"><RouterLink :to="`/produkter/${p.id}`">{{ p.name }}</RouterLink></th>
              <td>
                <span v-if="p.category">{{ p.category }} <span v-if="p.category_source === 'ai'" class="chip info" title="Förslag från AI">AI</span></span>
                <span v-else class="muted">—</span>
              </td>
              <td class="num r">{{ p.times }}×</td>
              <td class="num r">{{ kr(p.spent) }}</td>
              <td class="num r">{{ p.last_price !== null ? `${kr2(p.last_price)}/${unitLabel(p.unit)}` : '' }}</td>
              <td class="r muted">{{ p.last_bought ? date(p.last_bought) : "" }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="pages > 1" class="pager">
        <button class="btn small" type="button" :disabled="page === 0" @click="page--">← Föregående</button>
        <span class="muted small">Sida {{ page + 1 }} av {{ pages }}</span>
        <button class="btn small" type="button" :disabled="page >= pages - 1" @click="page++">Nästa →</button>
      </div>
    </section>
  </main>
</template>

<style scoped>
.toolbar { display: flex; flex-wrap: wrap; gap: 12px; }
.toolbar .grow { flex: 1 1 280px; }
.toolbar .field:not(.grow) { min-width: 180px; }
.bulk { flex-direction: row; flex-wrap: wrap; align-items: center; gap: 10px; padding: 14px 18px; position: sticky; top: 8px; z-index: 5; box-shadow: 0 4px 16px #0001; }
.bulk .input { min-width: 200px; }
.pager { display: flex; justify-content: center; align-items: center; gap: 12px; }
.r { text-align: right; }
input[type='checkbox'] { width: 18px; height: 18px; }
</style>
