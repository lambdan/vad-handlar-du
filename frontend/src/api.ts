import { router } from './router'

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message)
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { 'X-Requested-With': 'vhd' }
  let payload: BodyInit | undefined
  if (body instanceof FormData) {
    payload = body
  } else if (body !== undefined) {
    headers['Content-Type'] = 'application/json'
    payload = JSON.stringify(body)
  }
  const res = await fetch(path, { method, headers, body: payload, credentials: 'same-origin' })
  if (res.status === 401 && !path.startsWith('/api/auth/')) {
    const current = router.currentRoute.value
    if (current.name !== 'login') {
      router.push({ name: 'login', query: { next: current.fullPath } })
    }
  }
  if (!res.ok) {
    let msg = `Något gick fel (${res.status})`
    try {
      const data = await res.json()
      if (typeof data.detail === 'string') msg = data.detail
      else if (Array.isArray(data.detail)) msg = 'Ogiltiga uppgifter'
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, msg)
  }
  return (await res.json()) as T
}

export const api = {
  get: <T>(path: string, params?: Record<string, string | number | undefined | null>) => {
    const qs = params
      ? '?' +
        new URLSearchParams(
          Object.entries(params)
            .filter(([, v]) => v !== undefined && v !== null && v !== '')
            .map(([k, v]) => [k, String(v)]),
        ).toString()
      : ''
    return request<T>('GET', path + (qs === '?' ? '' : qs))
  },
  post: <T>(path: string, body?: unknown) => request<T>('POST', path, body ?? {}),
  put: <T>(path: string, body: unknown) => request<T>('PUT', path, body),
  patch: <T>(path: string, body: unknown) => request<T>('PATCH', path, body),
  del: <T>(path: string) => request<T>('DELETE', path),
}

// ---- Types shared by views ----

export interface User {
  id: number
  username: string
}

export interface Totals {
  visits: number
  spent: number
  avg_basket: number
  median_basket: number
  saved: number
  per_week: number
  per_day: number
}

export interface SeriesPoint {
  period: number
  coop: number
  ica: number
  other: number
  visits: number
}

export interface TopProduct {
  id: number
  name: string
  category: string | null
  times: number
  spent: number
  price_change: number | null
}

export interface Overview {
  year: number | null
  totals: Totals
  previous_spent: number
  previous_is_ytd: boolean
  period: 'month' | 'year'
  series: SeriesPoint[]
  stores: { id: number; name: string; chain: string; spent: number; visits: number; avg_basket: number }[]
  heatmap: { buckets: string[]; rows: number[][] }
  categories: { slug: string | null; name: string; spent: number }[]
  uncategorized: { n: number; total: number }
  top_products: TopProduct[]
  review_count: number
}

export interface ReceiptRow {
  id: number
  purchased_at: string
  store: string
  chain: string
  total_ore: number
  items: number
  saved_ore: number
  status: 'ok' | 'review'
  format: string
}

export interface ReceiptLine {
  id: number
  raw_name: string
  product_id: number
  product: string
  category: string | null
  qty: number
  unit: string
  unit_price_ore: number
  amount_ore: number
  net_ore: number
  is_deposit: boolean
  discounts: { label: string; amount_ore: number; informational: boolean }[]
}

export interface ReceiptDetail {
  id: number
  purchased_at: string
  store: string
  store_id: number
  chain: string
  external_id: string
  total_ore: number
  computed_ore: number
  status: 'ok' | 'review'
  format: string
  format_label: string
  has_pdf: boolean
  lines: ReceiptLine[]
  adjustments: { label: string; amount_ore: number }[]
}

export interface Category {
  id: number
  slug: string
  name: string
  examples: string
  patterns: string[]
  rule_order: number
  products: number
  protected: boolean
  top: string[]
}

export interface ProductRow {
  id: number
  name: string
  category: string | null
  category_slug: string | null
  category_source: string | null
  times: number
  spent: number
  last_price: number | null
  unit: string | null
  last_bought: string | null
}

export interface Purchase {
  line_id: number
  receipt_id: number
  purchased_at: string
  store: string
  chain: string
  qty: number
  unit: string
  unit_price_ore: number
  amount_ore: number
  net_ore: number
  raw_name: string
}

export interface ProductDetail {
  id: number
  name: string
  category: string | null
  category_name: string | null
  category_source: string | null
  aliases: { id: number; raw_name: string; count: number; chain: string | null }[]
  purchases: Purchase[]
  chain_prices: { chain: string; avg_price: number; n: number }[]
  spent_ore: number
  spent_this_year_ore: number
  this_year: number | null
  suggestions: { id: number; name: string; raw_name: string; score: number; count: number }[]
}

export interface ImportResult {
  filename: string
  status: 'ok' | 'review' | 'duplicate' | 'failed'
  message: string | null
  receipt_id: number | null
  source_file_id: number | null
}

export interface SourceFileRow {
  id: number
  filename: string
  status: 'pending' | 'done' | 'failed' | 'duplicate'
  message: string | null
  uploaded_at: string
  receipt_id: number | null
  receipt_status: 'ok' | 'review' | null
  total_ore: number | null
  purchased_at: string | null
  format_label: string | null
  store: string | null
  lines: number | null
}

export interface Recap {
  year: number
  empty: boolean
  totals: Totals
  previous: { spent: number; visits: number; per_week: number }
  favorite_store: { name: string; chain: string; visits: number; spent: number; share: number; usual_dow: number; usual_dow_visits: number }
  most_bought: { id: number; name: string; times: number; qty: number; unit: string }[]
  biggest_trip: { id: number; total_ore: number; at: string; store: string; items: number }
  price_climbers: { id: number; name: string; times: number; first_price: number; last_price: number; change: number }[]
  best_deal: { label: string; times: number; saved: number } | null
  deposit: { paid: number; returned: number; return_trips: number }
  months: { month: number; spent: number; visits: number }[]
  new_products: { count: number; stuck: { id: number; name: string; times: number }[] }
  snacks: { spent: number; share: number; friday_share: number }
}
