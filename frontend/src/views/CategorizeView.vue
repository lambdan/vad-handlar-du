<script setup lang="ts">
import { ref } from 'vue'
import { api, type Category, type ProductDetail, type ProductRow } from '../api'
import { chainName, date, googleUrl, kr } from '../format'

const categories = ref<Category[]>([])
const product = ref<ProductDetail | null>(null)
const remaining = ref<number | null>(null)
const skipped = ref(0)
const busy = ref(false)
const error = ref('')

api.get<Category[]>('/api/categories').then((c) => (categories.value = c))

// Products set here leave the "none" list, so the skipped ones are always the first `skipped` rows.
async function load() {
  busy.value = true
  error.value = ''
  try {
    const list = await api.get<{ total: number; items: ProductRow[] }>('/api/products', {
      category: 'none', sort: 'times', limit: 1, offset: skipped.value,
    })
    remaining.value = list.total
    product.value = list.items.length ? await api.get<ProductDetail>(`/api/products/${list.items[0].id}`) : null
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    busy.value = false
  }
}
load()

async function pick(slug: string) {
  if (!product.value || busy.value) return
  busy.value = true
  try {
    await api.patch(`/api/products/${product.value.id}`, { category: slug })
  } catch (e) {
    error.value = (e as Error).message
    busy.value = false
    return
  }
  load()
}

const newName = ref('')
async function createAndPick() {
  if (!newName.value.trim() || busy.value) return
  try {
    const res = await api.post<{ slug: string }>('/api/categories', { name: newName.value })
    newName.value = ''
    categories.value = await api.get<Category[]>('/api/categories')
    await pick(res.slug)
  } catch (e) {
    error.value = (e as Error).message
  }
}

function skip() {
  skipped.value++
  load()
}

function restart() {
  skipped.value = 0
  load()
}

const lastBought = (p: ProductDetail) => p.purchases.at(-1)?.purchased_at
</script>

<template>
  <main class="page">
    <div class="page-head">
      <div>
        <h1>Sätt kategorier</h1>
        <p v-if="remaining !== null">{{ remaining }} utan kategori<template v-if="skipped"> · {{ skipped }} överhoppade</template></p>
      </div>
      <div class="head-actions">
        <RouterLink to="/produkter/kategorier" class="btn">Redigera kategorier</RouterLink>
        <RouterLink :to="{ path: '/produkter', query: { category: 'none' } }" class="btn">Visa som lista</RouterLink>
      </div>
    </div>

    <div v-if="error" class="error-box">{{ error }}</div>

    <section v-if="product" class="card">
      <div class="card-head">
        <h2><RouterLink :to="`/produkter/${product.id}`">{{ product.name }}</RouterLink></h2>
        <a class="btn small" :href="googleUrl(product)" target="_blank" rel="noopener noreferrer">Googla</a>
        <span class="muted grow-right">{{ product.purchases.length }}× · {{ kr(product.spent_ore) }}<template v-if="lastBought(product)"> · senast {{ date(lastBought(product)!) }}</template></span>
      </div>
      <ul class="aliases">
        <li v-for="a in product.aliases" :key="a.id">
          <code>{{ a.raw_name }}</code>
          <span class="muted small">{{ a.chain ? chainName(a.chain) : '' }} {{ a.count }}×</span>
        </li>
      </ul>
      <div class="choices">
        <button v-for="c in categories" :key="c.slug" class="btn choice" type="button" :disabled="busy" @click="pick(c.slug)">
          <strong>{{ c.name }}</strong>
          <span class="muted small">{{ c.examples }}</span>
          <span v-if="c.top.length" class="muted small">t.ex. {{ c.top.join(', ') }}</span>
        </button>
      </div>
      <form class="new" @submit.prevent="createAndPick">
        <input v-model="newName" class="input" maxlength="64" placeholder="Ny kategori…" aria-label="Ny kategori" />
        <button class="btn" type="submit" :disabled="busy || !newName.trim()">Skapa och välj</button>
        <button class="btn small skip" type="button" :disabled="busy" @click="skip">Hoppa över</button>
      </form>
    </section>

    <section v-else-if="remaining !== null" class="card empty">
      <template v-if="skipped">
        <p>Inga fler kvar, men du hoppade över {{ skipped }}.</p>
        <div><button class="btn" type="button" @click="restart">Börja om med de överhoppade</button></div>
      </template>
      <p v-else>Alla produkter har en kategori.</p>
    </section>

    <p v-else class="loading">Laddar…</p>
  </main>
</template>

<style scoped>
.aliases { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 4px; }
.choices { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 8px; }
.head-actions, .new { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.skip { margin-left: auto; }
.grow-right { margin-left: auto; }
.choice { display: flex; flex-direction: column; align-items: flex-start; gap: 2px; text-align: left; white-space: normal; }
</style>
