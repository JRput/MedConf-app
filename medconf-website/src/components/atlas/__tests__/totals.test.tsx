// F-A8 M1 (owner: "keep the note and show both numbers") and M3: the totals card shows the distinct events AND the
// place listings (= the sum of the pin numbers, the same selection), the note at every width, "N without a place yet"
// as plain text; M2: a carried region is named as not used on the map.
import { describe, expect, it } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { AtlasTotals } from '@/components/atlas/AtlasBottomBar'
import { compactAtlas, decodeAtlas } from '@/lib/atlas/data'
import { atlasView, clearedState, type AtlasFilterState } from '@/lib/atlas/filters'
import type { Placements } from '@/lib/atlas/group'
import { DEFAULT_FILTERS, type DirectoryFilters } from '@/lib/directory-query'
import { GENERATED, ev, raw, session } from '@/lib/atlas/__tests__/fixture'

const course = ev({ name: 'Airway course', at: 'leeds', type: 'course', specialty: 'Anaesthetics', start: '2027-01-15', end: '2027-04-02' })
const data = decodeAtlas(
  compactAtlas(
    raw(
      [
        ev({ name: 'Heart London', at: 'london', specialty: 'Cardiology' }),
        ev({ name: 'Heart Paris', at: 'paris', specialty: 'Cardiology' }),
        ev({ name: 'Onco Lyon', at: 'lyon', specialty: 'Oncology' }),
        course,
        ev({ name: 'Webinar', at: null, format: 'online' }),
        ev({ name: 'Somewhere', at: 'nowhere' }),
      ],
      [session(course.id, 'london', '2027-01-15'), session(course.id, 'leeds', '2027-02-10'), session(course.id, 'paris', '2027-03-01')]
    )
  ),
  GENERATED
)
const view = (f: Partial<DirectoryFilters> = {}): Placements => atlasView(data, { ...clearedState(), filters: { ...DEFAULT_FILTERS, ...f } } as AtlasFilterState, GENERATED).placements
const pinSum = (p: Placements) => [...p.cities.values()].reduce((a, g) => a + g.total, 0)
const html = (p: Placements, regionSet = false) => renderToStaticMarkup(<AtlasTotals placements={p} onlineHref="/conferences?format=online" regionSet={regionSet} hidden={false} />)
const listings = (h: string) => Number(/([\d,]+) place listings?/.exec(h)?.[1].replace(/,/g, ''))
const events = (h: string) => Number(/<b[^>]*>([\d,]+) events?<\/b>/.exec(h)?.[1].replace(/,/g, ''))

describe('the totals card shows both numbers', () => {
  it('default view: distinct events and place listings (the pin sum) — a course in three towns is one event, three listings', () => {
    const p = view()
    const h = html(p)
    expect(events(h)).toBe(p.placedEvents)
    expect(listings(h)).toBe(pinSum(p))
    expect(p.placedEvents).toBe(4)
    expect(pinSum(p)).toBe(6)
    expect(h).toContain('4 events</b> · 6 place listings')
    expect(h).toMatch(/4 places · 2 countries/)
  })

  it('after a filter the second number is still the pin sum of that selection', () => {
    for (const f of [{ specialty: ['anaesthetics'] }, { countryName: ['France'] }, { type: ['course' as const] }, { q: 'heart' }]) {
      const p = view(f)
      const h = html(p)
      expect(listings(h)).toBe(pinSum(p))
      expect(events(h)).toBe(p.placedEvents)
    }
    // France only: the course counts once at Paris, Heart Paris and Onco Lyon → 3 events, 3 listings
    expect(html(view({ countryName: ['France'] }))).toContain('3 events</b> · 3 place listings')
  })

  it('the note is shown at every width (never max-sm:hidden)', () => {
    const h = html(view())
    expect(h).toContain('Pin numbers count events per place. Courses running in several towns appear at each.')
    expect(h).not.toMatch(/max-sm:hidden[^>]*>Pin numbers/)
  })

  it('"+N online →" is a link; "N without a place yet" is plain text (no list of just those exists)', () => {
    const h = html(view())
    expect(h).toMatch(/<a [^>]*href="\/conferences\?format=online"[^>]*>\+1 online/)
    expect(h).toContain('1 without a place yet')
    expect(h).not.toMatch(/<a [^>]*>1 without a place yet/)
  })

  it('a carried directory region is named as not used on the map (F-A8 M2), only when set', () => {
    expect(html(view(), true)).toContain('Region isn’t used on the map.')
    expect(html(view(), false)).not.toContain('Region isn')
  })
})
