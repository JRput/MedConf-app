// ATLAS-B2: one filtered selection feeds every number (pins, totals, months, menus, lists).
import { describe, expect, it } from 'vitest'
import { compactAtlas, decodeAtlas, type AtlasData } from '@/lib/atlas/data'
import { DEFAULT_FILTERS, type DirectoryFilters } from '@/lib/directory-query'
import { atlasFacets, atlasView, drawerFilterCount, monthRange, rollingMonths, selectAtlas, spanTouches, type AtlasFilterState } from '@/lib/atlas/filters'
import { countryCount } from '@/components/atlas/AtlasBottomBar'
import { GENERATED, PLACES, ev, raw, session } from './fixture'

const TODAY = GENERATED // 2026-12-23
const data = (...a: Parameters<typeof raw>): AtlasData => decodeAtlas(compactAtlas(raw(...a)), TODAY)
const state = (f: Partial<DirectoryFilters> = {}, month: string | null = null): AtlasFilterState => ({ filters: { ...DEFAULT_FILTERS, ...f }, month })
const sum = (xs: Iterable<{ total: number }>) => [...xs].reduce((n, x) => n + x.total, 0)

/** A small hand-counted catalogue. */
function handMade() {
  const a = ev({ name: 'Cardio London', at: 'london', specialty: 'Cardiology', start: '2027-01-10', end: '2027-01-12' })
  const b = ev({ name: 'Onco Paris', at: 'paris', specialty: 'Oncology', start: '2027-01-30', end: '2027-02-02', abstractOpen: true, abstractDeadline: '2027-01-01' }) // closing soon
  const c = ev({ name: 'Onco Lyon', at: 'lyon', specialty: 'Oncology', start: '2027-03-04', end: null, abstractOpen: true, abstractDeadline: '2027-02-20' }) // open
  const d = ev({ name: 'Course in three towns', at: 'leeds', type: 'course', specialty: 'Surgery', start: '2027-01-15', end: '2027-04-02' })
  const e = ev({ name: 'Webinar', at: null, format: 'online', start: '2027-02-10' })
  const f = ev({ name: 'No place yet', at: 'nowhere', start: '2027-05-01' })
  const g = ev({ name: 'Festive lunch', at: 'london', nonClinical: true, start: '2027-01-05' })
  const h = ev({ name: 'Boston meeting', at: 'boston', specialty: 'Cardiology', start: '2027-06-20', society: 'AHA' })
  const sessions = [session(d.id, 'london', '2027-01-15'), session(d.id, 'leeds', '2027-02-10'), session(d.id, 'paris', '2027-04-02'), session(d.id, 'leeds', '2027-03-01')]
  return data([a, b, c, d, e, f, g, h], sessions)
}

describe('the one selection', () => {
  it('hand count: pins, distinct events, online, unplaced, non-clinical hidden by default', () => {
    const d = handMade()
    const { placements: p } = atlasView(d, state(), TODAY)
    // placed events: a, b, c, d (course), h → 5; g is non-clinical (hidden); e online; f unplaced
    expect(p.placedEvents).toBe(5)
    expect(p.online).toBe(1)
    expect(p.unplaced).toBe(1)
    // pins: London (a, d) 2, Paris (b, d) 2, Lyon (c) 1, Leeds (d once, two sessions) 1, Boston (h) 1 → 7
    expect(p.pinTotal).toBe(7)
    expect(sum(p.cities.values())).toBe(p.pinTotal)
    expect(sum(p.countries.values())).toBe(p.pinTotal)
    expect(p.cities.size).toBe(5)
    expect(countryCount(p)).toBe(3)
  })

  it('pin numbers always add up to pinTotal and totals count DISTINCT placed events, for every filter', () => {
    const d = handMade()
    const variants: AtlasFilterState[] = [
      state(),
      state({ specialty: ['oncology'] }),
      state({ countryName: ['France'] }),
      state({ abstractsOpen: true }),
      state({ nonClinical: true }),
      state({ type: ['course'] }),
      state({}, '2027-02'),
      state({ countryName: ['United Kingdom'] }, '2027-01'),
      state({ q: 'onco' }),
      state({ society: ['AHA'] }),
      state({ scope: 'uk' }),
      state({ scope: 'online' }),
    ]
    for (const s of variants) {
      const { selection, placements: p } = atlasView(d, s, TODAY)
      expect(sum(p.cities.values())).toBe(p.pinTotal)
      expect(p.placedEvents).toBe(selection.placed.length)
      expect(new Set(selection.placed.map((x) => x.event)).size).toBe(p.placedEvents)
      expect(p.pinTotal).toBe(selection.placed.reduce((n, x) => n + x.places.length, 0))
    }
  })

  it('menu, month and drawer counts come from the same selection with only their own facet switched off', () => {
    const d = handMade()
    const s = state({ abstractsOpen: true })
    const f = atlasFacets(d, s, TODAY)
    const p = atlasView(d, s, TODAY).placements
    // no specialty chosen: "All specialties" = what the map shows
    expect(f.specialtyAll).toBe(p.placedEvents)
    expect(Object.values(f.specialty).reduce((a, b) => a + b, 0)).toBe(p.placedEvents)
    expect(f.monthsAll).toBe(p.placedEvents)
    expect(f.countriesAll).toBe(p.placedEvents)
    expect(f.specialty.oncology).toBe(2)
    expect(f.countries).toEqual([['France', 2]])
    // choosing a specialty does not change its own menu's counts
    const f2 = atlasFacets(d, state({ abstractsOpen: true, specialty: ['oncology'] }), TODAY)
    expect(f2.specialty).toEqual(f.specialty)
  })

  it('a course counts once per town however many sessions it has there, and is placed only at towns in the chosen countries', () => {
    const d = handMade()
    const uk = atlasView(d, state({ countryName: ['United Kingdom'] }), TODAY).placements
    const course = d.events.find((e) => e.name === 'Course in three towns')!
    const places = [...uk.cities.values()].filter((g) => g.events.includes(course.idx)).map((g) => g.place.city).sort()
    expect(places).toEqual(['Leeds', 'London'])
    expect(uk.countries.size).toBe(1)
    // online events have no country: they drop out while a country is chosen
    expect(uk.online).toBe(0)
  })

  it('abstracts open uses the site rule (open or closing soon), not the raw flag', () => {
    const d = data([
      ev({ name: 'flag on, deadline passed', abstractOpen: true, abstractDeadline: '2026-11-01' }),
      ev({ name: 'open', abstractOpen: true, abstractDeadline: '2027-03-01' }),
    ])
    const sel = selectAtlas(d, state({ abstractsOpen: true }), TODAY)
    expect(sel.placed.map((x) => d.events[x.event].name)).toEqual(['open'])
  })

  it('More filters badge counts only filters that are not on the top bar', () => {
    expect(drawerFilterCount({ ...DEFAULT_FILTERS, specialty: ['oncology'], countryName: ['France'], abstractsOpen: true, q: 'x' })).toBe(0)
    expect(drawerFilterCount({ ...DEFAULT_FILTERS, type: ['course'], cpd: true, price: 'free' })).toBe(3)
  })
})

describe('months', () => {
  it('12 rolling months from the current month, year marked on the first month and on January', () => {
    const m = rollingMonths('2026-12-23')
    expect(m).toHaveLength(12)
    expect(m[0]).toMatchObject({ key: '2026-12', from: '2026-12-01', to: '2026-12-31', short: 'Dec', long: 'December 2026', year: '\u201926' })
    expect(m[1]).toMatchObject({ key: '2027-01', year: '\u201927' })
    expect(m[2].year).toBe('')
    expect(m[11].key).toBe('2027-11')
    expect(rollingMonths('2027-02-10')[0].to).toBe('2027-02-28')
    expect(monthRange('2028-02')).toEqual({ from: '2028-02-01', to: '2028-02-29' })
    expect(monthRange('2027-13')).toBeNull()
  })

  it('an event belongs to every month it touches; no start = no month', () => {
    expect(spanTouches('2027-01-30', '2027-02-02', '2027-01-01', '2027-01-31')).toBe(true)
    expect(spanTouches('2027-01-30', '2027-02-02', '2027-02-01', '2027-02-28')).toBe(true)
    expect(spanTouches('2027-01-30', '2027-02-02', '2027-03-01', '2027-03-31')).toBe(false)
    expect(spanTouches('2027-03-04', null, '2027-03-01', '2027-03-31')).toBe(true)
    expect(spanTouches(null, null, '2027-03-01', '2027-03-31')).toBe(false)
  })

  it('month bars: spanning events count in each month; a course counts in the months of its sessions only', () => {
    const d = handMade()
    const f = atlasFacets(d, state(), TODAY)
    const months = rollingMonths(TODAY)
    const at = (key: string) => f.months[months.findIndex((m) => m.key === key)]
    // Jan: a, b, course (London session 15 Jan) → 3   (g non-clinical hidden)
    expect(at('2027-01')).toBe(3)
    // Feb: b (runs into Feb), course (Leeds 10 Feb) → 2
    expect(at('2027-02')).toBe(2)
    // Mar: c, course (Leeds 1 Mar) → 2
    expect(at('2027-03')).toBe(2)
    // Apr: course (Paris 2 Apr) → 1
    expect(at('2027-04')).toBe(1)
    expect(at('2027-06')).toBe(1)
    expect(at('2026-12')).toBe(0)
  })

  it('choosing a month pins a course only where a session falls in that month', () => {
    const d = handMade()
    const p = atlasView(d, state({}, '2027-04'), TODAY).placements
    expect([...p.cities.values()].map((g) => g.place.city)).toEqual(['Paris'])
    expect(p.placedEvents).toBe(1)
    // months facet ignores the month filter itself
    expect(atlasFacets(d, state({}, '2027-04'), TODAY).monthsAll).toBe(5)
  })

  it('dates (More filters) follow the directory rule', () => {
    const d = handMade()
    const p = atlasView(d, state({ dateFrom: '2027-02-01', dateTo: '2027-02-28' }), TODAY).placements
    const names = new Set([...p.cities.values()].flatMap((g) => g.events.map((i) => d.events[i].name)))
    expect(names).toEqual(new Set(['Onco Paris', 'Course in three towns']))
  })

  it('a place without a position is counted, never pinned at 0,0', () => {
    const d = handMade()
    const p = atlasView(d, state(), TODAY).placements
    for (const g of p.cities.values()) expect(Number.isFinite(g.place.lat) && Number.isFinite(g.place.lon)).toBe(true)
    expect(PLACES.nowhere.lat).toBeNull()
    expect(p.unplaced).toBe(1)
  })
})
