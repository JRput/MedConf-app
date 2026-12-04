// GBP price bands (UX Brief A §5). Same semantics as medconf-scraper/price_bands.py and the SQL CASE
// documented at the top of that file. Keep the three aligned.

export type PriceBand = 'unknown' | 'free' | 'under-100' | '100-300' | '300-500' | 'over-500'

export const PRICE_BANDS: ReadonlyArray<{ value: Exclude<PriceBand, 'unknown'>; label: string }> = [
  { value: 'free', label: 'Free' },
  { value: 'under-100', label: 'Under £100' },
  { value: '100-300', label: '£100–£300' },
  { value: '300-500', label: '£300–£500' },
  { value: 'over-500', label: '£500+' },
]

/** rates: GBP per 1 unit of the currency (fx_rates.rate_to_gbp). */
export function bandFor(
  priceFrom: number | null | undefined,
  currency: string | null | undefined,
  rates: Readonly<Record<string, number>>,
): PriceBand {
  if (priceFrom === null || priceFrom === undefined || Number.isNaN(priceFrom)) return 'unknown'
  if (priceFrom === 0) return 'free'
  const rate = currency ? rates[currency] : undefined
  if (rate === undefined || !(rate > 0)) return 'unknown'
  const gbp = priceFrom * rate
  if (gbp < 100) return 'under-100'
  if (gbp < 300) return '100-300'
  if (gbp < 500) return '300-500'
  return 'over-500'
}
