// src/lib/admin/read-restrictions.ts
// Sources we DO read although their site rules limit copying or automated reading, or the site blocks part of it.
// They live in the admin-only table `source_restrictions` (not in the code: it must stay visible to admins alone, and
// a new source can be tagged without a website release). Sources left out or read in part: restricted-sources.ts.

export type RestrictionKind = 'copying' | 'robots' | 'blocked'

export interface ReadRestriction {
  sourceId: number
  name: string
  site: string
  kind: RestrictionKind
  reason: string
  /** Who decided to read it anyway, and when. */
  decided: string | null
  checkedOn: string
}

export const KIND_ORDER: RestrictionKind[] = ['robots', 'copying', 'blocked']
export const KIND_TITLE: Record<RestrictionKind, string> = {
  robots: 'Read, but the rules ban automated reading or AI',
  copying: 'Read, but the rules limit copying',
  blocked: 'Read, but the site blocks automated visits',
}

function siteOf(url: unknown): string {
  try {
    return new URL(String(url)).hostname.replace(/^www\./, '')
  } catch {
    return ''
  }
}

export function parseReadRestrictions(data: unknown): ReadonlyMap<number, ReadRestriction> {
  const out = new Map<number, ReadRestriction>()
  for (const r of Array.isArray(data) ? (data as Record<string, unknown>[]) : []) {
    const kind = r.kind as RestrictionKind
    if (typeof r.source_id !== 'number' || typeof r.reason !== 'string' || !KIND_ORDER.includes(kind)) continue
    const source = (Array.isArray(r.scraper_sources) ? r.scraper_sources[0] : r.scraper_sources) as Record<string, unknown> | null
    out.set(r.source_id, {
      sourceId: r.source_id,
      name: typeof source?.source_name === 'string' ? source.source_name : `Source ${r.source_id}`,
      site: siteOf(source?.base_url),
      kind,
      reason: r.reason,
      decided: typeof r.decided === 'string' ? r.decided : null,
      checkedOn: String(r.checked_on ?? ''),
    })
  }
  return out
}
