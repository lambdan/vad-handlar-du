<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, type ReceiptRow } from '../api'
import { chainName, dateLong, kr, kr2 } from '../format'
import { state } from '../state'

const route = useRoute()
const router = useRouter()
const rows = ref<ReceiptRow[] | null>(null)
const stores = ref<{ id: number; name: string; visits: number }[]>([])
const storeId = ref<string>(typeof route.query.store === 'string' ? route.query.store : '')
const status = ref<string>(typeof route.query.status === 'string' ? route.query.status : '')
const error = ref('')

async function load() {
  rows.value = null
  try {
    rows.value = await api.get<ReceiptRow[]>('/api/receipts', {
      year: status.value === 'review' ? undefined : state.year ?? undefined,
      store_id: storeId.value || undefined,
      status: status.value || undefined,
    })
  } catch (e) {
    error.value = (e as Error).message
  }
}
api.get<typeof stores.value>('/api/stores').then((s) => (stores.value = s))
watch([() => state.year, storeId, status], () => {
  router.replace({ query: { ...(storeId.value ? { store: storeId.value } : {}), ...(status.value ? { status: status.value } : {}) } })
  load()
}, { immediate: true })

const total = computed(() => (rows.value ?? []).reduce((s, r) => s + r.total_ore, 0))
const saved = computed(() => (rows.value ?? []).reduce((s, r) => s + r.saved_ore, 0))
</script>

<template>
  <main class="page">
    <div class="page-head">
      <div>
        <h1>Kvitton</h1>
        <p v-if="rows">{{ rows.length }} kvitton · {{ kr(total) }}</p>
      </div>
      <div class="filters">
        <label class="field">
          <span>Butik</span>
          <select v-model="storeId" class="input">
            <option value="">Alla butiker</option>
            <option v-for="s in stores" :key="s.id" :value="String(s.id)">{{ s.name }}</option>
          </select>
        </label>
        <label class="field">
          <span>Status</span>
          <select v-model="status" class="input">
            <option value="">Alla</option>
            <option value="review">Behöver granskas</option>
            <option value="ok">Stämmer</option>
          </select>
        </label>
      </div>
    </div>
    <div v-if="error" class="error-box">{{ error }}</div>
    <section class="card">
      <p v-if="!rows" class="loading">Laddar…</p>
      <div v-else-if="!rows.length" class="empty">
        <p>Inga kvitton här.</p>
        <RouterLink to="/importera" class="btn">Importera kvitton</RouterLink>
      </div>
      <div v-else class="table-wrap">
        <table class="t">
          <thead>
            <tr>
              <th scope="col" style="width: 24%">Datum</th>
              <th scope="col" style="width: 30%">Butik</th>
              <th scope="col" class="r" style="width: 10%">Rader</th>
              <th scope="col" class="r" style="width: 14%">Sparat</th>
              <th scope="col" class="r" style="width: 14%">Total</th>
              <th scope="col" style="width: 8%"><span class="sr-only">Status</span></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in rows" :key="r.id" class="clickable" @click="router.push(`/kvitton/${r.id}`)">
              <th scope="row"><RouterLink :to="`/kvitton/${r.id}`" @click.stop>{{ dateLong(r.purchased_at) }}</RouterLink></th>
              <td>{{ r.store }} <span class="muted small">{{ chainName(r.chain) }}</span></td>
              <td class="num r">{{ r.items }}</td>
              <td class="num r down">{{ r.saved_ore ? kr(r.saved_ore) : '' }}</td>
              <td class="num r">{{ kr2(r.total_ore) }}</td>
              <td><span v-if="r.status === 'review'" class="chip warn">Granska</span></td>
            </tr>
          </tbody>
          <tfoot>
            <tr>
              <th scope="row">Summa</th>
              <td><br /></td>
              <td><br /></td>
              <td class="num r down">{{ kr(saved) }}</td>
              <td class="num r">{{ kr(total) }}</td>
              <td><br /></td>
            </tr>
          </tfoot>
        </table>
      </div>
    </section>
  </main>
</template>

<style scoped>
.filters { display: flex; gap: 12px; flex-wrap: wrap; }
.filters .field { min-width: 200px; }
.r { text-align: right; }
</style>
