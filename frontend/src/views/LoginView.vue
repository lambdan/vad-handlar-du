<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, type User } from '../api'
import { loadYears, state } from '../state'

const route = useRoute()
const router = useRouter()
const username = ref('')
const password = ref('')
const password2 = ref('')
const error = ref('')
const busy = ref(false)

async function submit() {
  error.value = ''
  if (state.needsSetup && password.value !== password2.value) {
    error.value = 'Lösenorden matchar inte'
    return
  }
  busy.value = true
  try {
    const path = state.needsSetup ? '/api/auth/setup' : '/api/auth/login'
    state.user = await api.post<User>(path, { username: username.value, password: password.value })
    state.needsSetup = false
    await loadYears()
    const next = typeof route.query.next === 'string' && route.query.next.startsWith('/') ? route.query.next : null
    router.push(next ?? (state.years.length ? '/' : '/importera'))
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <main class="login">
    <form class="card" @submit.prevent="submit">
      <div class="brand">vad handlar du<span>?</span></div>
      <template v-if="state.needsSetup">
        <h1>Välkommen</h1>
        <p class="muted">Skapa det första kontot. Det blir administratör och kan lägga till fler användare.</p>
      </template>
      <h1 v-else>Logga in</h1>
      <label class="field">
        <span>Användarnamn</span>
        <input v-model="username" class="input" autocomplete="username" required autofocus />
      </label>
      <label class="field">
        <span>Lösenord</span>
        <input v-model="password" class="input" type="password" :autocomplete="state.needsSetup ? 'new-password' : 'current-password'" required />
      </label>
      <label v-if="state.needsSetup" class="field">
        <span>Lösenord igen</span>
        <input v-model="password2" class="input" type="password" autocomplete="new-password" required />
      </label>
      <p v-if="state.needsSetup" class="muted small">Minst 8 tecken.</p>
      <div v-if="error" class="error-box" role="alert">{{ error }}</div>
      <button class="btn primary" type="submit" :disabled="busy">{{ state.needsSetup ? 'Skapa konto' : 'Logga in' }}</button>
    </form>
  </main>
</template>

<style scoped>
.login { min-height: 100vh; display: grid; place-items: center; padding: 24px; }
.card { width: min(400px, 100%); gap: 16px; padding: 32px; }
.brand { font-family: var(--display); font-weight: 700; font-size: 20px; }
.brand span { color: var(--coop); }
h1 { font-size: 28px; }
</style>
