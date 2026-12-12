const TZ = 'Europe/Stockholm'

const krFmt = new Intl.NumberFormat('sv-SE', { maximumFractionDigits: 0 })
const kr2Fmt = new Intl.NumberFormat('sv-SE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const numFmt = new Intl.NumberFormat('sv-SE', { maximumFractionDigits: 1 })

/** öre -> "1 234 kr" */
export const kr = (ore: number) => `${krFmt.format(Math.round(ore / 100))} kr`
/** öre -> "29,95" */
export const kr2 = (ore: number) => kr2Fmt.format(ore / 100)
export const num = (n: number) => numFmt.format(n)
export const pct = (n: number) => `${numFmt.format(n)} %`

export const MONTHS = ['jan', 'feb', 'mar', 'apr', 'maj', 'jun', 'jul', 'aug', 'sep', 'okt', 'nov', 'dec']
export const MONTHS_LONG = [
  'januari', 'februari', 'mars', 'april', 'maj', 'juni',
  'juli', 'augusti', 'september', 'oktober', 'november', 'december',
]
export const DAYS = ['mån', 'tis', 'ons', 'tor', 'fre', 'lör', 'sön']
export const DAYS_PLURAL = ['måndagar', 'tisdagar', 'onsdagar', 'torsdagar', 'fredagar', 'lördagar', 'söndagar']

export const date = (iso: string) =>
  new Date(iso).toLocaleDateString('sv-SE', { timeZone: TZ, day: 'numeric', month: 'short', year: 'numeric' })
export const dateShort = (iso: string) =>
  new Date(iso).toLocaleDateString('sv-SE', { timeZone: TZ, day: 'numeric', month: 'short' })
export const dateLong = (iso: string) =>
  new Date(iso).toLocaleDateString('sv-SE', { timeZone: TZ, weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' })
export const dateTime = (iso: string) =>
  new Date(iso).toLocaleString('sv-SE', { timeZone: TZ, weekday: 'short', day: 'numeric', month: 'long', year: 'numeric', hour: '2-digit', minute: '2-digit' })

export const unitLabel = (unit: string | null | undefined) => (unit === 'kg' ? 'kg' : 'st')

const kgFmt = new Intl.NumberFormat('sv-SE', { maximumFractionDigits: 3 })
export const qty = (q: number, unit: string) => (unit === 'kg' ? `${kgFmt.format(q)} kg` : `${num(q)} st`)

export const chainName = (chain: string) => ({ coop: 'Coop', ica: 'ICA' } as Record<string, string>)[chain] ?? 'Övriga'

/** Google search for a product; the store name helps find it among the chain's own pages. */
export function googleUrl(p: { name: string; aliases: { chain: string | null }[] }) {
  const chain = p.aliases[0]?.chain
  const q = chain === 'coop' || chain === 'ica' ? `${p.name} ${chainName(chain)}` : p.name
  return `https://www.google.com/search?q=${encodeURIComponent(q)}`
}
