// Home, the public browse pages (/conferences, /societies) and abstract deadlines, the public Atlas teaser, the MediConnect "coming soon" page, About, FAQ, the CPD log's public page, the two auth entry points, every non-archived event page and every
// public specialty / society page with at least 3 upcoming events (UX Brief E
// §5). Event pages are public teasers (header + locked panel), so they are
// indexable.

import type { MetadataRoute } from 'next'
import { createSupabaseServerClient } from '@/lib/supabase-server'
import { fetchSitemapEvents, type RpcClient } from '@/lib/preview'
import { allLandingPages, landingHasMinimum } from '@/lib/landing'

export const revalidate = 3600

const BASE = process.env.NEXT_PUBLIC_SITE_URL ?? 'https://www.medi-con.co.uk'
const CAP = 5000
const CHUNK = 1000
/** Landing-page checks run this many at a time; each reads at most 3 rows. */
const LANDING_CONCURRENCY = 8
/** Upper bound on landing pages listed (533 candidates on 1 January 2027). */
const LANDING_CAP = 1000

/**
 * Specialty and society pages with >= 3 upcoming events, through the anonymous
 * landing_events() function only (bounded by the taxonomy files). A missing
 * function (not applied yet) lists none; a failed check leaves that page out
 * rather than failing the whole sitemap. Logs carry no data.
 */
async function landingEntries(supabase: RpcClient): Promise<MetadataRoute.Sitemap> {
  const pages = allLandingPages().slice(0, LANDING_CAP)
  const keep: boolean[] = new Array(pages.length).fill(false)
  let missing = false
  let next = 0
  const worker = async () => {
    while (!missing && next < pages.length) {
      const i = next++
      const r = await landingHasMinimum(supabase, pages[i].kind, pages[i].key)
      if (r === 'missing') missing = true
      keep[i] = r === 'yes'
    }
  }
  await Promise.all(Array.from({ length: Math.min(LANDING_CONCURRENCY, pages.length) }, worker))
  if (missing) return []
  return pages
    .filter((_, i) => keep[i])
    .map((p) => ({ url: `${BASE}${p.path}`, changeFrequency: 'daily' as const, priority: p.kind === 'specialty' ? 0.7 : 0.6 }))
}

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const entries: MetadataRoute.Sitemap = [
    { url: `${BASE}/`, changeFrequency: 'daily', priority: 1 },
    { url: `${BASE}/conferences`, changeFrequency: 'daily', priority: 0.9 },
    { url: `${BASE}/abstract-deadlines`, changeFrequency: 'daily', priority: 0.9 },
    { url: `${BASE}/societies`, changeFrequency: 'daily', priority: 0.7 },
    { url: `${BASE}/atlas`, changeFrequency: 'daily', priority: 0.7 },
    { url: `${BASE}/mediconnect`, changeFrequency: 'monthly', priority: 0.6 },
    { url: `${BASE}/about`, changeFrequency: 'monthly', priority: 0.5 },
    { url: `${BASE}/faq`, changeFrequency: 'monthly', priority: 0.6 },
    { url: `${BASE}/cpd-log`, changeFrequency: 'monthly', priority: 0.6 },
    { url: `${BASE}/auth/login`, changeFrequency: 'yearly', priority: 0.3 },
    { url: `${BASE}/auth/signup`, changeFrequency: 'yearly', priority: 0.5 },
    { url: `${BASE}/terms`, changeFrequency: 'yearly', priority: 0.3 },
    { url: `${BASE}/privacy`, changeFrequency: 'yearly', priority: 0.3 },
    { url: `${BASE}/cookies`, changeFrequency: 'yearly', priority: 0.3 },
  ]

  const supabase = createSupabaseServerClient()
  const viaFunction = await fetchSitemapEvents(supabase)
  // A real error must not be cached as a near-empty sitemap for an hour:
  // throw (outside any try) so ISR keeps serving the last good copy.
  if (viaFunction.status === 'error') throw new Error('sitemap_events failed')
  if (viaFunction.status === 'ok') {
    for (const r of viaFunction.data.slice(0, CAP)) {
      entries.push({
        url: `${BASE}/conferences/${r.id}`,
        lastModified: r.updated_at ? new Date(r.updated_at) : undefined,
        changeFrequency: 'weekly',
        priority: 0.6,
      })
    }
    entries.push(...(await landingEntries(supabase)))
    return entries
  }

  try {
    const ids: number[] = []
    // TODO(access-gate): remove after Phase 2b is applied (function missing -> direct read)
    for (let from = 0; from < CAP; from += CHUNK) {
      const { data, error } = await supabase
        .from('directory_events')
        .select('id')
        .order('id', { ascending: true })
        .range(from, Math.min(from + CHUNK, CAP) - 1)
      if (error || !data) {
        console.error('[sitemap]', error?.code ?? error)
        break
      }
      ids.push(...data.map((r: { id: number }) => r.id))
      if (data.length < CHUNK) break
    }
    for (const id of ids) entries.push({ url: `${BASE}/conferences/${id}`, changeFrequency: 'weekly', priority: 0.6 })
  } catch (err) {
    console.error('[sitemap]', err instanceof Error ? err.message : err)
    // Database unreachable: ship the static entries rather than failing the sitemap.
  }

  entries.push(...(await landingEntries(supabase)))
  return entries
}
