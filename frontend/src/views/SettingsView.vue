<script setup lang="ts">
import { ref } from 'vue'
import { api, type User } from '../api'
import { loadYears, state } from '../state'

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

const users = ref<User[]>([])
const newUser = ref({ username: '', password: '', is_admin: false })
const userErr = ref('')
async function loadUsers() {
  if (state.user?.is_admin) users.value = await api.get<User[]>('/api/users')
}
loadUsers()
async function addUser() {
  userErr.value = ''
  try {
    await api.post('/api/users', newUser.value)
    newUser.value = { username: '', password: '', is_admin: false }
    loadUsers()
  } catch (e) {
    userErr.value = (e as Error).message
  }
}
async function removeUser(u: User) {
  if (!confirm(`Ta bort ${u.username} och alla deras kvitton?`)) return
  await api.del(`/api/users/${u.id}`)
  loadUsers()
}

const reparsing = ref(false)
const reparseMsg = ref('')
async function reparse() {
  if (!confirm('Tolka om alla dina kvitton från PDF:erna? Sammanslagningar och kategorier behålls.')) return
  reparsing.value = true
  try {
    const res = await api.post<{ counts: Record<string, number> }>('/api/import/reparse')
    reparseMsg.value = Object.entries(res.counts).map(([k, v]) => `${v} ${({ ok: 'stämmer', review: 'att granska', duplicate: 'dubbletter', queued: 'till AI', failed: 'misslyckades' } as Record<string, string>)[k] ?? k}`).join(', ')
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

    <section v-if="state.user?.is_admin" class="card">
      <h2>Användare</h2>
      <p class="muted">Varje användare ser bara sina egna kvitton.</p>
      <ul class="users">
        <li v-for="u in users" :key="u.id">
          <span><strong>{{ u.username }}</strong> <span v-if="u.is_admin" class="chip neutral">Admin</span></span>
          <button v-if="u.id !== state.user?.id" class="btn small danger" type="button" @click="removeUser(u)">Ta bort</button>
        </li>
      </ul>
      <form class="form" @submit.prevent="addUser">
        <h3>Lägg till användare</h3>
        <label class="field"><span>Användarnamn</span><input v-model="newUser.username" class="input" autocomplete="off" required /></label>
        <label class="field"><span>Lösenord</span><input v-model="newUser.password" class="input" type="password" autocomplete="new-password" minlength="8" required /></label>
        <label class="check"><input v-model="newUser.is_admin" type="checkbox" /> Administratör</label>
        <div v-if="userErr" class="error-box" role="alert">{{ userErr }}</div>
        <div><button class="btn primary" type="submit">Lägg till</button></div>
      </form>
    </section>
  </main>
</template>

<style scoped>
.narrow { max-width: 720px; }
.form { display: flex; flex-direction: column; gap: 12px; }
h3 { font-size: 15px; margin-top: 8px; }
.users { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 6px; }
.users li { display: flex; justify-content: space-between; align-items: center; padding: 8px 12px; background: var(--surface-2); border-radius: 8px; }
.check { display: flex; align-items: center; gap: 8px; font-size: 14px; min-height: 44px; }
.check input { width: 18px; height: 18px; }
</style>
