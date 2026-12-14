<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api } from '../api'
import { useRouter } from 'vue-router'
import { loadSession, loadYears, state } from '../state'

const router = useRouter()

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

interface Pushover { token: string; user: string; enabled: boolean }
const pushover = ref<Pushover>({ token: '', user: '', enabled: false })
const pushMsg = ref('')
const pushErr = ref('')
onMounted(async () => { pushover.value = await api.get<Pushover>('/api/notifications') })

async function savePushover() {
  pushMsg.value = pushErr.value = ''
  try {
    pushover.value = await api.put<Pushover>('/api/notifications', { token: pushover.value.token, user: pushover.value.user })
    pushMsg.value = pushover.value.enabled ? 'Sparat. Notiser är på.' : 'Sparat. Notiser är av.'
  } catch (e) {
    pushErr.value = (e as Error).message
  }
}

async function testPushover() {
  pushMsg.value = pushErr.value = ''
  try {
    await api.post('/api/notifications/test')
    pushMsg.value = 'Testnotis skickad.'
  } catch (e) {
    pushErr.value = (e as Error).message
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

const resetPassword = ref('')
const resetErr = ref('')
const resetting = ref(false)
async function factoryReset() {
  if (!confirm('Radera ALLT: kvitton, produkter, kategorier och kontot? Det går inte att ångra.')) return
  resetErr.value = ''
  resetting.value = true
  try {
    await api.post('/api/auth/factory-reset', { password: resetPassword.value })
    state.user = null
    state.year = undefined
    state.years = []
    await loadSession()
    router.push({ name: 'login' })
  } catch (e) {
    resetErr.value = (e as Error).message
  } finally {
    resetting.value = false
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
      <h2>Notiser</h2>
      <p class="muted">Få en notis via <a href="https://pushover.net" target="_blank" rel="noopener">Pushover</a> när ett kvitto i importmappen läses in. Lämna tomt för att stänga av.</p>
      <form class="form" @submit.prevent="savePushover">
        <label class="field"><span>Användarnyckel (User Key)</span><input v-model="pushover.user" class="input" autocomplete="off" maxlength="64" /></label>
        <label class="field"><span>App-token (API Token)</span><input v-model="pushover.token" class="input" autocomplete="off" maxlength="64" /></label>
        <div v-if="pushErr" class="error-box" role="alert">{{ pushErr }}</div>
        <p v-if="pushMsg" class="down" role="status">{{ pushMsg }}</p>
        <div class="buttons">
          <button class="btn primary" type="submit">Spara</button>
          <button class="btn" type="button" :disabled="!pushover.enabled" @click="testPushover">Skicka testnotis</button>
        </div>
      </form>
    </section>

    <section class="card">
      <h2>Tolka om kvitton</h2>
      <p class="muted">Läser alla uppladdade PDF:er igen med den senaste tolkaren. Bra efter en uppdatering. Dina sammanslagna produkter, namn och kategorier behålls.</p>
      <div><button class="btn" type="button" :disabled="reparsing" @click="reparse">{{ reparsing ? 'Tolkar…' : 'Tolka om alla' }}</button></div>
      <p v-if="reparseMsg" role="status">Klart: {{ reparseMsg }}.</p>
    </section>

    <section class="card">
      <h2>Fabriksåterställning</h2>
      <p class="muted">Raderar allt och börjar om som en ny installation: kvitton, produkter, kategorier och kontot. Kvitton i importmappen läses in igen när du skapat ett nytt konto.</p>
      <form class="form" @submit.prevent="factoryReset">
        <label class="field"><span>Lösenord</span><input v-model="resetPassword" class="input" type="password" autocomplete="current-password" required /></label>
        <div v-if="resetErr" class="error-box" role="alert">{{ resetErr }}</div>
        <div><button class="btn danger" type="submit" :disabled="resetting">{{ resetting ? 'Återställer…' : 'Radera allt' }}</button></div>
      </form>
    </section>
  </main>
</template>

<style scoped>
.narrow { max-width: 720px; }
.form { display: flex; flex-direction: column; gap: 12px; }
.buttons { display: flex; gap: 8px; }
</style>
