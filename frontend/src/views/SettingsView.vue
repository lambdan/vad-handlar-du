<script setup lang="ts">
import { ref } from 'vue'
import { api } from '../api'
import { loadYears } from '../state'

const current = ref('')
const next = ref('')
const pwMsg = ref('')
const pwErr = ref('')

async function changePassword() {
  pwMsg.value = pwErr.value = ''
  try {
    await api.post('/api/auth/password', { current_password: current.value, new_password: next.value })
    pwMsg.value = 'Lösenordet är bytt. Andra inloggningar har loggats ut.'
    current.value = next.value = ''
  } catch (e) {
    pwErr.value = (e as Error).message
  }
}

const reparsing = ref(false)
const reparseMsg = ref('')
async function reparse() {
  if (!confirm('Tolka om alla dina kvitton från PDF:erna? Sammanslagningar och kategorier behålls.')) return
  reparsing.value = true
  try {
    const res = await api.post<{ counts: Record<string, number> }>('/api/import/reparse')
    reparseMsg.value = Object.entries(res.counts).map(([k, v]) => `${v} ${({ ok: 'stämmer', review: 'att granska', duplicate: 'dubbletter', failed: 'misslyckades' } as Record<string, string>)[k] ?? k}`).join(', ')
    await loadYears()
  } finally {
    reparsing.value = false
  }
}
</script>

<template>
  <main class="page narrow">
    <h1>Inställningar</h1>

    <section class="card">
      <h2>Byt lösenord</h2>
      <form class="form" @submit.prevent="changePassword">
        <label class="field"><span>Nuvarande lösenord</span><input v-model="current" class="input" type="password" autocomplete="current-password" required /></label>
        <label class="field"><span>Nytt lösenord (minst 8 tecken)</span><input v-model="next" class="input" type="password" autocomplete="new-password" minlength="8" required /></label>
        <div v-if="pwErr" class="error-box" role="alert">{{ pwErr }}</div>
        <p v-if="pwMsg" class="down" role="status">{{ pwMsg }}</p>
        <div><button class="btn primary" type="submit">Byt lösenord</button></div>
      </form>
    </section>

    <section class="card">
      <h2>Tolka om kvitton</h2>
      <p class="muted">Läser alla uppladdade PDF:er igen med den senaste tolkaren. Bra efter en uppdatering. Dina sammanslagna produkter, namn och kategorier behålls.</p>
      <div><button class="btn" type="button" :disabled="reparsing" @click="reparse">{{ reparsing ? 'Tolkar…' : 'Tolka om alla' }}</button></div>
      <p v-if="reparseMsg" role="status">Klart: {{ reparseMsg }}.</p>
    </section>

  </main>
</template>

<style scoped>
.narrow { max-width: 720px; }
.form { display: flex; flex-direction: column; gap: 12px; }
</style>
