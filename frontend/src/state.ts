import { reactive } from 'vue'
import { api, type User } from './api'

const savedYear = localStorage.getItem('vhd.year')

export const state = reactive({
  user: null as User | null,
  loaded: false,
  needsSetup: false,
  aiEnabled: false,
  years: [] as number[],
  /** Selected year; null = all time */
  year: savedYear === 'all' ? null : savedYear ? Number(savedYear) : (undefined as number | null | undefined),
})

export function setYear(y: number | null) {
  state.year = y
  localStorage.setItem('vhd.year', y === null ? 'all' : String(y))
}

export async function loadSession() {
  const status = await api.get<{ needs_setup: boolean; ai_enabled: boolean }>('/api/auth/status')
  state.needsSetup = status.needs_setup
  state.aiEnabled = status.ai_enabled
  try {
    state.user = await api.get<User>('/api/auth/me')
  } catch {
    state.user = null
  }
  if (state.user) await loadYears()
  state.loaded = true
}

export async function loadYears() {
  state.years = await api.get<number[]>('/api/stats/years')
  if (state.year === undefined || (state.year !== null && !state.years.includes(state.year))) {
    state.year = state.years[0] ?? null
  }
}
