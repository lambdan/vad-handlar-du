<script setup lang="ts">
import { nextTick, ref } from 'vue'
import { api, type Category } from '../api'

interface Draft { name: string; examples: string; patterns: string; rule_order: number }

const categories = ref<Category[]>([])
const drafts = ref<Record<number, Draft>>({})
const open = ref<number | null>(null)
const newName = ref('')
const error = ref('')
const message = ref('')
const busy = ref(false)

async function load() {
  categories.value = await api.get<Category[]>('/api/categories')
  drafts.value = Object.fromEntries(categories.value.map((c) => [c.id, {
    name: c.name, examples: c.examples, patterns: c.patterns.join('\n'), rule_order: c.rule_order,
  }]))
}
load()

function changedText(n: number) {
  return n ? ` ${n} produkter fick ny kategori.` : ''
}

async function run(fn: () => Promise<string>) {
  busy.value = true
  error.value = message.value = ''
  try {
    message.value = await fn()
    await load()
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    busy.value = false
  }
}

const create = () => run(async () => {
  const res = await api.post<{ id: number }>('/api/categories', { name: newName.value })
  newName.value = ''
  open.value = res.id
  nextTick(() => document.getElementById(`cat-${res.id}`)?.scrollIntoView({ block: 'start' }))
  return 'Kategorin är skapad. Lägg till mönster och spara.'
})

const save = (c: Category) => run(async () => {
  const res = await api.patch<{ changed: number }>(`/api/categories/${c.id}`, drafts.value[c.id])
  return `Sparat.${changedText(res.changed)}`
})

const remove = (c: Category) => run(async () => {
  if (!confirm(`Ta bort ”${c.name}”? ${c.products} produkter blir utan kategori eller sorteras om av reglerna.`)) return ''
  const res = await api.del<{ changed: number }>(`/api/categories/${c.id}`)
  return `Borttagen.${changedText(res.changed)}`
})

const move = (i: number, step: number) => run(async () => {
  const ids = categories.value.map((c) => c.id)
  ;[ids[i], ids[i + step]] = [ids[i + step], ids[i]]
  await api.put('/api/categories/order', { ids })
  return ''
})
</script>

<template>
  <main class="page narrow">
    <div class="page-head">
      <div>
        <h1>Kategorier</h1>
        <p class="muted">Mönstren matchas mot namnet på kvittot, utan hänsyn till stora/små bokstäver (reguljära uttryck, ett per rad). Lägst regelordning vinner. Produkter du valt kategori för själv rörs aldrig.</p>
      </div>
      <RouterLink to="/produkter/granska" class="btn">Sätt kategorier</RouterLink>
    </div>

    <form class="card new" @submit.prevent="create">
      <label class="field grow"><span>Ny kategori</span><input v-model="newName" class="input" maxlength="64" required placeholder="t.ex. Städ" /></label>
      <button class="btn primary" type="submit" :disabled="busy">Skapa</button>
    </form>

    <div v-if="error && open === null" class="error-box" role="alert">{{ error }}</div>

    <section class="card list">
      <details v-for="(c, i) in categories" :id="`cat-${c.id}`" :key="c.id" :open="open === c.id" @toggle="(e) => { if ((e.target as HTMLDetailsElement).open) open = c.id }">
        <summary>
          <strong>{{ c.name }}</strong>
          <span class="muted small grow">
            <RouterLink :to="{ path: '/produkter', query: { category: c.slug } }" @click.stop>{{ c.products }} produkter</RouterLink>
            · {{ c.patterns.length ? `${c.patterns.length} mönster` : 'inga mönster' }}
          </span>
          <button class="btn small" type="button" :disabled="busy || i === 0" aria-label="Flytta upp" @click.prevent="move(i, -1)">↑</button>
          <button class="btn small" type="button" :disabled="busy || i === categories.length - 1" aria-label="Flytta ner" @click.prevent="move(i, 1)">↓</button>
        </summary>
        <form v-if="drafts[c.id]" class="form" @submit.prevent="save(c)">
          <label class="field"><span>Namn</span><input v-model="drafts[c.id].name" class="input" maxlength="64" required /></label>
          <label class="field"><span>Exempel (visas när du sätter kategorier)</span><input v-model="drafts[c.id].examples" class="input" maxlength="500" /></label>
          <label class="field"><span>Mönster, ett per rad</span><textarea v-model="drafts[c.id].patterns" class="input mono" rows="8" spellcheck="false" /></label>
          <label class="field order"><span>Regelordning</span><input v-model.number="drafts[c.id].rule_order" class="input" type="number" /></label>
          <div class="actions">
            <button class="btn primary" type="submit" :disabled="busy">Spara</button>
            <button v-if="!c.protected" class="btn danger" type="button" :disabled="busy" @click="remove(c)">Ta bort</button>
            <span v-else class="muted small">Används av statistiken och kan inte tas bort.</span>
          </div>
          <template v-if="open === c.id">
            <div v-if="error" class="error-box" role="alert">{{ error }}</div>
            <p v-if="message" role="status">{{ message }}</p>
          </template>
        </form>
      </details>
    </section>
  </main>
</template>

<style scoped>
.narrow { max-width: 820px; }
.new { flex-direction: row; align-items: flex-end; }
.grow { flex: 1 1 auto; }
.list { gap: 0; padding: 8px 24px; }
details { border-bottom: 1px solid var(--line); }
details:last-child { border-bottom: none; }
summary { display: flex; align-items: center; gap: 12px; padding: 10px 0; cursor: pointer; }
.form { display: flex; flex-direction: column; gap: 12px; padding: 4px 0 20px; }
.order { max-width: 160px; }
.actions { display: flex; align-items: center; gap: 8px; }
</style>
