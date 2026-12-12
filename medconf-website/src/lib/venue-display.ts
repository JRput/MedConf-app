// Place display for in-person events: "venue name · address, city, country".
// Pure and shared by the event page, JSON-LD and the directory card.

export interface VenueParts {
  venue_name?: string | null
  venue_address?: string | null
  city?: string | null
  country?: string | null
}

export interface VenueDisplay {
  /** The venue name (null when the row has none). */
  name: string | null
  /** Everything after the name: address, city, country with repeats removed. */
  detail: string | null
  /** name · detail, ready to render as one line. */
  text: string
}

const clean = (v: string | null | undefined) => (v ?? '').replace(/\s+/g, ' ').trim()

function containsWholeWords(haystack: string, needle: string): boolean {
  const esc = needle.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  return new RegExp(`(?<![\\p{L}\\p{N}])${esc}(?![\\p{L}\\p{N}])`, 'iu').test(haystack)
}

/** Keep each part unless an earlier kept part already contains it as whole words. */
function dedupe(parts: string[]): string[] {
  const kept: string[] = []
  for (const p of parts) {
    if (!p) continue
    if (kept.some((k) => containsWholeWords(k, p))) continue
    kept.push(p)
  }
  return kept
}

export function formatVenue(v: VenueParts): VenueDisplay {
  const name = clean(v.venue_name) || null
  const rest = dedupe([name ?? '', clean(v.venue_address), clean(v.city), clean(v.country)])
  const detailParts = name ? rest.slice(1) : rest
  const detail = detailParts.length ? detailParts.join(', ') : null
  const text = name && detail ? `${name} · ${detail}` : (name ?? detail ?? '')
  return { name, detail, text }
}

/** Directory card: venue name, city (no address, no country). */
export function formatVenueCard(v: Pick<VenueParts, 'venue_name' | 'city'>): string | null {
  const parts = dedupe([clean(v.venue_name), clean(v.city)])
  return parts.length ? parts.join(', ') : null
}
