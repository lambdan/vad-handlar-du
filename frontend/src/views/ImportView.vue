<script setup lang="ts">
import { computed, ref } from 'vue'
import { api, type ImportResult, type SourceFileRow } from '../api'
import { date, kr2 } from '../format'
import { loadYears } from '../state'

interface FilesResponse {
  watch: { dir: string; interval: number; exists: boolean } | null
  counts: Record<string, number>
  files: SourceFileRow[]
}

const data = ref<FilesResponse | null>(null)
const dragging = ref(false)
const progress = ref<{ done: number; total: number } | null>(null)
const lastBatch = ref<Record<string, number> | null>(null)
const error = ref('')
const scanning = ref(false)

async function scanNow() {
  scanning.value = true
  error.value = ''
  try {
    const res = await api.post<{ counts: Record<string, number> }>('/api/import/scan')
    lastBatch.value = res.counts
    await load()
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    scanning.value = false
  }
}

async function load() {
  data.value = await api.get<FilesResponse>('/api/import/files', { limit: 200 })
}
load()

async function upload(files: File[]) {
  const pdfs = files.filter((f) => f.name.toLowerCase().endsWith('.pdf') || f.type === 'application/pdf')
  if (!pdfs.length) {
    error.value = 'Inga PDF-filer hittades'
    return
  }
  error.value = ''
  progress.value = { done: 0, total: pdfs.length }
  const counts: Record<string, number> = {}
  try {
    for (let i = 0; i < pdfs.length; i += 20) {
      const form = new FormData()
      for (const f of pdfs.slice(i, i + 20)) form.append('files', f, f.name)
      const res = await api.post<ImportResult[]>('/api/import', form)
      for (const r of res) counts[r.status] = (counts[r.status] ?? 0) + 1
      progress.value = { done: Math.min(i + 20, pdfs.length), total: pdfs.length }
    }
  } catch (e) {
    error.value = (e as Error).message
  }
  lastBatch.value = counts
  progress.value = null
  await loadYears()
  load()
}

function onDrop(e: DragEvent) {
  dragging.value = false
  upload([...(e.dataTransfer?.files ?? [])])
}
function onPick(e: Event) {
  const el = e.target as HTMLInputElement
  upload([...(el.files ?? [])])
  el.value = ''
}

async function retry(id: number) {
  await api.post(`/api/import/files/${id}/retry`)
  load()
}
async function removeFile(id: number) {
  if (!confirm('Ta bort filen och dess kvitto?')) return
  await api.del(`/api/import/files/${id}`)
  load()
}

const STATUS: Record<string, { label: string; cls: string }> = {
  ok: { label: 'Stämmer', cls: 'ok' },
  review: { label: 'Granska', cls: 'warn' },
  failed: { label: 'Misslyckades', cls: 'warn' },
  duplicate: { label: 'Dubblett', cls: 'neutral' },
}
const statusOf = (f: SourceFileRow) =>
  STATUS[f.status === 'done' ? (f.receipt_status ?? 'ok') : f.status] ?? STATUS.failed
const c = computed(() => data.value?.counts ?? {})
const batchText = computed(() => {
  const b = lastBatch.value
  if (!b) return ''
  const parts = []
  if (b.ok) parts.push(`${b.ok} importerade`)
  if (b.review) parts.push(`${b.review} behöver granskas`)
  if (b.duplicate) parts.push(`${b.duplicate} ${b.duplicate === 1 ? 'dubblett' : 'dubbletter'}`)
  if (b.failed) parts.push(`${b.failed} misslyckades`)
  return parts.length ? parts.join(', ') : 'Inga nya kvitton i mappen'
})
</script>

<template>
  <main class="page">
    <div class="page-head">
      <div>
        <h1>Importera kvitton</h1>
        <p>PDF:er från Coop-appen och ICA via Kivra. Butik och format känns igen automatiskt.</p>
      </div>
    </div>

    <label
      class="drop"
      :class="{ dragging }"
      @dragover.prevent="dragging = true"
      @dragleave.prevent="dragging = false"
      @drop.prevent="onDrop"
    >
      <svg width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 16V4" /><path d="M7 9l5-5 5 5" /><path d="M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3" /></svg>
      <span class="drop-title">{{ progress ? `Laddar upp ${progress.done} av ${progress.total}…` : 'Släpp PDF:er här eller klicka för att välja' }}</span>
      <span class="muted small">Markera många filer på en gång. Dubbletter hoppas över.</span>
      <input type="file" multiple accept="application/pdf,.pdf" class="sr-only" :disabled="!!progress" @change="onPick" />
      <progress v-if="progress" :value="progress.done" :max="progress.total" />
    </label>
    <div v-if="data?.watch" class="card watch">
      <div>
        <strong>Bevakad mapp</strong>
        <p v-if="data.watch.exists" class="muted small">
          PDF:er som läggs i mappen (monterad på <code>{{ data.watch.dir }}</code>) importeras automatiskt, var {{ data.watch.interval }}:e sekund.
          Undermappar räknas med. Filerna lämnas kvar som de är.
        </p>
        <p v-else class="muted small">Mappen <code>{{ data.watch.dir }}</code> finns inte. Kontrollera volymen i docker-compose.yml.</p>
      </div>
      <button v-if="data.watch.exists" class="btn" type="button" :disabled="scanning" @click="scanNow">{{ scanning ? 'Söker…' : 'Sök nu' }}</button>
    </div>
    <div v-if="error" class="error-box" role="alert">{{ error }}</div>
    <p v-if="batchText" class="card done" role="status">{{ batchText }}.</p>


    <section v-if="data" aria-label="Resultat" class="kpis">
      <div class="kpi"><span class="label">Uppladdade</span><span class="value">{{ data.files.length < 200 ? data.files.length : '200+' }}</span></div>
      <div class="kpi"><span class="label">Stämmer mot totalen</span><span class="value down">{{ (c.done ?? 0) - (c.review ?? 0) }}</span></div>
      <div class="kpi"><span class="label">Behöver granskas</span><span class="value" :class="{ up: c.review }">{{ c.review ?? 0 }}</span></div>
      <div class="kpi"><span class="label">Misslyckade</span><span class="value">{{ c.failed ?? 0 }}</span></div>
    </section>

    <section v-if="data?.files.length" class="card">
      <h2>Uppladdade filer</h2>
      <div class="table-wrap">
        <table class="t">
          <thead>
            <tr>
              <th scope="col" style="width: 28%">Kvitto</th>
              <th scope="col" style="width: 20%">Format</th>
              <th scope="col" class="r" style="width: 8%">Rader</th>
              <th scope="col" class="r" style="width: 12%">Total</th>
              <th scope="col" style="width: 18%">Status</th>
              <th scope="col" style="width: 14%"><span class="sr-only">Åtgärder</span></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="f in data.files" :key="f.id">
              <th scope="row">
                <RouterLink v-if="f.receipt_id && f.status === 'done'" :to="`/kvitton/${f.receipt_id}`">{{ f.store }}, {{ date(f.purchased_at!) }}</RouterLink>
                <span v-else>{{ f.filename }}</span>
                <div v-if="f.message" class="muted small msg">{{ f.message }}</div>
              </th>
              <td class="muted">{{ f.format_label ?? '—' }}</td>
              <td class="num r">{{ f.lines ?? '—' }}</td>
              <td class="num r">{{ f.total_ore !== null ? kr2(f.total_ore) : '—' }}</td>
              <td><span class="chip" :class="statusOf(f).cls">{{ statusOf(f).label }}</span></td>
              <td>
                <div class="acts">
                <RouterLink v-if="f.receipt_status === 'review'" :to="`/kvitton/${f.receipt_id}`" class="btn small">Granska</RouterLink>
                <button v-if="f.status === 'failed'" class="btn small" type="button" @click="retry(f.id)">Försök igen</button>
                <button v-if="f.status === 'failed' || f.status === 'duplicate'" class="btn small" type="button" @click="removeFile(f.id)">Ta bort</button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </main>
</template>

<style scoped>
.drop { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 10px; padding: 40px 24px; border: 2px dashed #b7c0ce; border-radius: 16px; background: var(--surface); text-align: center; cursor: pointer; color: var(--coop); }
.drop:hover, .drop.dragging, .drop:focus-within { border-color: var(--coop); background: #f7fbff; }
.drop-title { font-size: 17px; font-weight: 600; color: var(--ink); }
.drop progress { width: min(360px, 80%); }
.done { flex-direction: row; padding: 14px 18px; }
.msg { font-weight: 400; margin-top: 2px; }
.acts { display: flex; gap: 6px; justify-content: flex-end; flex-wrap: wrap; }
.r { text-align: right; }
.card.watch { display: flex; flex-direction: row; justify-content: space-between; align-items: center; gap: 16px; margin-bottom: 16px; }
.watch .btn { flex: none; }
.watch p { margin: 4px 0 0; }
.watch code { background: var(--track); padding: 1px 6px; border-radius: 4px; }
</style>
