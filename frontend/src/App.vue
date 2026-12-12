<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from './api'
import { setYear, state } from './state'

const route = useRoute()
const router = useRouter()

const showChrome = computed(() => route.name !== 'login' && state.user)
const showYear = computed(() => ['overview', 'receipts'].includes(String(route.name)))
const nav = [
  { to: '/', label: 'Översikt', names: ['overview'] },
  { to: '/sammanfattning', label: 'Årssammanfattning', names: ['recap'] },
  { to: '/kvitton', label: 'Kvitton', names: ['receipts', 'receipt'] },
  { to: '/produkter', label: 'Produkter', names: ['products', 'product', 'categorize', 'categories'] },
  { to: '/importera', label: 'Importera', names: ['import'] },
]

const yearValue = computed({
  get: () => (state.year === null ? 'all' : String(state.year ?? '')),
  set: (v: string) => setYear(v === 'all' ? null : Number(v)),
})

async function logout() {
  await api.post('/api/auth/logout')
  state.user = null
  router.push({ name: 'login' })
}
</script>

<template>
  <header v-if="showChrome" class="top">
    <div class="top-inner">
      <RouterLink to="/" class="brand">vad handlar du<span>?</span></RouterLink>
      <nav aria-label="Huvudmeny" class="nav">
        <RouterLink
          v-for="n in nav"
          :key="n.to"
          :to="n.to"
          :class="{ active: n.names.includes(String(route.name)) }"
          >{{ n.label }}</RouterLink
        >
      </nav>
      <label v-if="showYear && state.years.length" class="year">
        <span>År</span>
        <select v-model="yearValue" class="input">
          <option v-for="y in state.years" :key="y" :value="String(y)">{{ y }}</option>
          <option value="all">Alla år</option>
        </select>
      </label>
      <details class="account">
        <summary :aria-label="`Konto: ${state.user?.username}`">{{ state.user?.username.slice(0, 1).toUpperCase() }}</summary>
        <div class="menu">
          <p class="muted small">Inloggad som <strong>{{ state.user?.username }}</strong></p>
          <RouterLink to="/installningar">Inställningar</RouterLink>
          <button type="button" @click="logout">Logga ut</button>
        </div>
      </details>
    </div>
  </header>
  <RouterView v-slot="{ Component }">
    <component :is="Component" :key="route.fullPath.split('?')[0]" />
  </RouterView>
</template>

<style scoped>
.top { background: var(--surface); border-bottom: 1px solid var(--line); }
.top-inner { max-width: 1200px; margin: 0 auto; padding: 12px 24px; display: flex; flex-wrap: wrap; align-items: center; gap: 12px 24px; }
.brand { font-family: var(--display); font-weight: 700; font-size: 20px; color: var(--ink); letter-spacing: -0.01em; }
.brand:hover { text-decoration: none; color: var(--ink); }
.brand span { color: var(--coop); }
.nav { display: flex; flex-wrap: wrap; gap: 4px; flex: 1 1 auto; }
.nav a { padding: 10px 14px; border-radius: 8px; color: var(--ink-2); font-size: 14px; }
.nav a:hover { background: var(--surface-2); text-decoration: none; }
.nav a.active { background: var(--accent-bg); color: var(--link); font-weight: 600; }
.year { display: flex; align-items: center; gap: 8px; font-size: 14px; color: var(--muted); }
.year .input { min-height: 40px; padding: 6px 10px; }
.account { position: relative; }
.account summary { list-style: none; width: 40px; height: 40px; border-radius: 50%; background: var(--ink); color: #fff; font-weight: 600; display: grid; place-items: center; cursor: pointer; }
.account summary::-webkit-details-marker { display: none; }
.menu { position: absolute; right: 0; top: 48px; z-index: 20; background: var(--surface); border: 1px solid var(--line); border-radius: 12px; box-shadow: 0 8px 24px #0002; padding: 12px; display: flex; flex-direction: column; gap: 4px; min-width: 200px; }
.menu a, .menu button { text-align: left; padding: 10px; border-radius: 8px; border: none; background: none; color: var(--ink); font-size: 14px; cursor: pointer; }
.menu a:hover, .menu button:hover { background: var(--surface-2); text-decoration: none; }
.menu p { padding: 4px 10px 8px; }
</style>
