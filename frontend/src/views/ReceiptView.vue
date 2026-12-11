<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, type ReceiptDetail } from '../api'
import { dateTime, kr2, qty } from '../format'

const route = useRoute()
const router = useRouter()
const r = ref<ReceiptDetail | null>(null)
const error = ref('')
const editing = ref(false)
const busy = ref(false)

interface EditRow { name: string; qty: number; unit: string; amount: string; discount: string }
const rows = ref<EditRow[]>([])

async function load() {
  try {
    r.value = await api.get<ReceiptDetail>(`/api/receipts/${route.params.id}`)
    if (r.value.status === 'review') startEdit()
  } catch (e) {
    error.value = (e as Error).message
  }
}
load()

function startEdit() {
  if (!r.value) return
  rows.value = r.value.lines.map((l) => ({
    name: l.raw_name,
    qty: l.qty,
    unit: l.unit,
    amount: kr2(l.amount_ore),
    discount: kr2(-l.discounts.filter((d) => !d.informational).reduce((s, d) => s + d.amount_ore, 0)),
  }))
  editing.value = true
}
const parse = (s: string) => Number(String(s).replace(/\s/g, '').replace(',', '.')) || 0
const editSum = computed(() => {
  const lines = rows.value.reduce((s, x) => s + Math.round(parse(x.amount) * 100) - Math.round(Math.abs(parse(x.discount)) * 100), 0)
  const adj = (r.value?.adjustments ?? []).reduce((s, a) => s + a.amount_ore, 0)
  return lines + adj
})
const diff = computed(() => (r.value ? r.value.total_ore - editSum.value : 0))

async function save(accept: boolean) {
  if (!r.value) return
  busy.value = true
  error.value = ''
  try {
    const updated = await api.put<ReceiptDetail>(`/api/receipts/${r.value.id}/lines`, {
      accept,
      lines: rows.value.filter((x) => x.name.trim()).map((x) => ({
        name: x.name, qty: x.qty || 1, unit: x.unit, amount: parse(x.amount), discount: Math.abs(parse(x.discount)),
      })),
    })
    editing.value = false
    r.value = updated
    router.replace(`/kvitton/${updated.id}`)
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    busy.value = false
  }
}

async function remove() {
  if (!r.value || !confirm('Ta bort kvittot? PDF:en tas också bort, så du kan ladda upp den igen.')) return
  await api.del(`/api/receipts/${r.value.id}`)
  router.push('/kvitton')
}
</script>

<template>
  <main class="page">
    <RouterLink to="/kvitton" class="small">← Kvitton</RouterLink>
    <div v-if="error" class="error-box" role="alert">{{ error }}</div>
    <template v-if="r">
      <div class="page-head">
        <div>
          <h1>{{ r.store }}</h1>
          <p>{{ dateTime(r.purchased_at) }} · Kvitto {{ r.external_id }} · {{ r.format_label }}</p>
        </div>
        <div class="actions">
          <a v-if="r.has_pdf" :href="`/api/receipts/${r.id}/pdf`" target="_blank" rel="noopener" class="btn">Öppna PDF</a>
          <button v-if="!editing" class="btn" type="button" @click="startEdit">Redigera rader</button>
          <button class="btn danger" type="button" @click="remove">Ta bort</button>
        </div>
      </div>

      <div v-if="r.status === 'review'" class="card warn">
        <strong>Raderna stämmer inte med totalen</strong>
        <p>Raderna summerar till {{ kr2(r.computed_ore) }} kr men kvittot säger {{ kr2(r.total_ore) }} kr. Rätta raderna nedan, jämför gärna med PDF:en.</p>
      </div>

      <section v-if="!editing" class="receipt-wrap">
        <div class="receipt mono">
          <template v-for="l in r.lines" :key="l.id">
            <div class="line">
              <RouterLink :to="`/produkter/${l.product_id}`" :title="l.product">{{ l.raw_name }}</RouterLink>
              <span>{{ kr2(l.amount_ore) }}</span>
            </div>
            <div v-if="l.qty !== 1 || l.unit === 'kg'" class="line sub">
              <span>  {{ qty(l.qty, l.unit) }} × {{ kr2(l.unit_price_ore) }}</span><span />
            </div>
            <div v-for="(d, i) in l.discounts" :key="i" class="line sub" :class="{ info: d.informational }">
              <span>  {{ d.label }}{{ d.informational ? ' (ingår)' : '' }}</span><span>{{ kr2(d.amount_ore) }}</span>
            </div>
          </template>
          <div v-for="(a, i) in r.adjustments" :key="'a' + i" class="line adj">
            <span>{{ a.label }}</span><span>{{ kr2(a.amount_ore) }}</span>
          </div>
          <div class="line total"><span>TOTAL</span><span>{{ kr2(r.total_ore) }}</span></div>
          <div class="check" :class="r.status === 'ok' ? 'down' : 'up'">
            {{ r.status === 'ok' ? '✓ Raderna stämmer med totalen' : `✗ Raderna summerar till ${kr2(r.computed_ore)}` }}
          </div>
        </div>
      </section>

      <section v-else class="card">
        <div class="card-head">
          <h2>Redigera rader</h2>
          <span class="num" :class="Math.abs(diff) < 2 ? 'down' : 'up'">
            Summa {{ kr2(editSum) }} av {{ kr2(r.total_ore) }} kr
            <template v-if="Math.abs(diff) >= 2"> (skillnad {{ kr2(diff) }})</template>
          </span>
        </div>
        <div class="table-wrap">
          <table class="t edit">
            <thead>
              <tr>
                <th scope="col" style="width: 44%">Namn</th>
                <th scope="col" style="width: 12%">Antal</th>
                <th scope="col" style="width: 10%">Enhet</th>
                <th scope="col" style="width: 14%">Belopp</th>
                <th scope="col" style="width: 14%">Rabatt</th>
                <th scope="col" style="width: 6%"><span class="sr-only">Ta bort</span></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(row, i) in rows" :key="i">
                <td><input v-model="row.name" class="input" :aria-label="`Namn rad ${i + 1}`" /></td>
                <td><input v-model.number="row.qty" class="input" type="number" step="0.001" min="0" :aria-label="`Antal rad ${i + 1}`" /></td>
                <td>
                  <select v-model="row.unit" class="input" :aria-label="`Enhet rad ${i + 1}`"><option value="st">st</option><option value="kg">kg</option></select>
                </td>
                <td><input v-model="row.amount" class="input num" inputmode="decimal" :aria-label="`Belopp rad ${i + 1}`" /></td>
                <td><input v-model="row.discount" class="input num" inputmode="decimal" :aria-label="`Rabatt rad ${i + 1}`" /></td>
                <td><button type="button" class="btn small" :aria-label="`Ta bort rad ${i + 1}`" @click="rows.splice(i, 1)">✕</button></td>
              </tr>
            </tbody>
          </table>
        </div>
        <div class="actions">
          <button type="button" class="btn" @click="rows.push({ name: '', qty: 1, unit: 'st', amount: '0,00', discount: '0,00' })">+ Lägg till rad</button>
          <span class="spacer" />
          <button v-if="r.status !== 'review'" type="button" class="btn" @click="editing = false">Avbryt</button>
          <button type="button" class="btn" :disabled="busy" @click="save(true)">Spara ändå</button>
          <button type="button" class="btn primary" :disabled="busy || Math.abs(diff) >= 2" @click="save(false)">Spara</button>
        </div>
      </section>
    </template>
    <p v-else-if="!error" class="loading">Laddar…</p>
  </main>
</template>

<style scoped>
.actions { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.spacer { flex: 1; }
.receipt-wrap { display: flex; justify-content: center; }
.receipt { width: min(520px, 100%); background: #fff; border-radius: 6px; padding: 28px 24px; font-size: 14px; display: flex; flex-direction: column; gap: 4px; box-shadow: 0 1px 2px #0001, 0 8px 24px #0000000d; }
.line { display: flex; justify-content: space-between; gap: 12px; white-space: pre; }
.line a { color: var(--ink); overflow: hidden; text-overflow: ellipsis; }
.line a:hover { color: var(--link); }
.line.sub { color: var(--muted); }
.line.info { text-decoration: line-through; text-decoration-color: #0004; }
.line.adj { margin-top: 8px; }
.line.total { border-top: 1px dashed var(--axis); margin-top: 10px; padding-top: 10px; font-weight: 600; }
.check { margin-top: 12px; font-family: var(--font); font-size: 13px; }
.edit td { padding: 6px; }
.edit .input { width: 100%; min-height: 38px; padding: 6px 8px; }
</style>
