import { describe, expect, it } from 'vitest'
import { compactAtlas, decodeAtlas, type AtlasData, type AtlasEvent } from '@/lib/atlas/data'
import { cityFeatures, countryFeatures, placeEvents, placesForEvent } from '@/lib/atlas/group'
import { atlasDefaultInclude } from '@/lib/atlas/filters'
import { GENERATED, PLACES, ev, raw, session } from './fixture'

function data(...args: Parameters<typeof raw>): AtlasData {
  return decodeAtlas(compactAtlas(raw(...args)), GENERATED)
}

/** A seeded pseudo-random catalogue: every format, status, place, courses with sessions, unplaced and online rows. */
function catalogue(seed = 7): AtlasData {
  let s = seed
  const rnd = () => ((s = (s * 1103515245 + 12345) % 2 ** 31) / 2 ** 31)
  const pick = <T,>(xs: readonly T[]) => xs[Math.floor(rnd() * xs.length)]
  const at = Object.keys(PLACES) as (keyof typeof PLACES)[]
  const events = Array.from({ length: 240 }, () =>
    ev({
      at: rnd() < 0.05 ? null : pick(at),
      format: pick(['in_person', 'in_person', 'hybrid', 'online', null] as const),
      type: pick(['conference', 'course', 'workshop'] as const),
      specialty: pick(['Cardiology', 'Oncology', 'Surgery']),
      abstractOpen: rnd() < 0.4,
      abstractDeadline: rnd() < 0.5 ? pick(['2026-12-30', '2027-02-10', '2026-11-01']) : null,
      nonClinical: rnd() < 0.08,
      start: pick(['2027-01-10', '2027-03-04', '2027-06-20']),
    })
  )
  const sessions = events
    .filter((e) => e.type === 'course' && rnd() < 0.6)
    .flatMap((e) => Array.from({ length: 1 + Math.floor(rnd() * 4) }, () => session(e.id, pick(at), pick(['2027-01-15', '2027-04-02']))))
  return data(events, sessions)
}

const sum = (xs: Iterable<{ total: number }>) => [...xs].reduce((n, x) => n + x.total, 0)

describe('placeEvents', () => {
  it('pin numbers add up to the placed total for any filter set', () => {
    const d = catalogue()
    const filters: ((e: AtlasEvent) => boolean)[] = [
      () => true,
      atlasDefaultInclude,
      (e) => e.specialty === 'Oncology',
      (e) => e.status === 'open' || e.status === 'closing',
      (e) => e.type === 'course' && e.format !== 'hybrid',
      (e) => e.start === '2027-03-04',
      () => false,
    ]
    for (const include of filters) {
      for (const includeSession of [undefined, (x: { start: string }) => x.start === '2027-01-15']) {
        const p = placeEvents(d, { include, includeSession })
        const cityTotal = sum(p.cities.values())
        expect(cityTotal).toBe(p.pinTotal)
        expect(sum(p.countries.values())).toBe(p.pinTotal)
        expect(sum(cityFeatures(p).features.map((f) => f.properties))).toBe(p.pinTotal)
        expect(sum(countryFeatures(p).features.map((f) => f.properties))).toBe(p.pinTotal)
        for (const c of p.cities.values()) {
          expect(c.closing + c.open + c.none + c.closed).toBe(c.total)
          expect(c.events).toHaveLength(c.total)
          expect(new Set(c.events).size).toBe(c.total) // one count per event per city
        }
        // every passing event is online, unplaced, pinned, or (a course) outside the session filter
        const passing = d.events.filter(include).length
        expect(p.online + p.unplaced + p.placedEvents).toBeLessThanOrEqual(passing)
        if (!includeSession) expect(p.online + p.unplaced + p.placedEvents).toBe(passing)
      }
    }
  })

  it('counts online events without pinning them, and unplaced events without a 0,0 pin', () => {
    const d = data([ev({ format: 'online' }), ev({ at: 'nowhere' }), ev({ at: null }), ev()])
    const p = placeEvents(d)
    expect(p.online).toBe(1)
    expect(p.unplaced).toBe(2)
    expect(p.placedEvents).toBe(1)
    expect(p.pinTotal).toBe(1)
    expect(cityFeatures(p).features.every((f) => f.geometry.coordinates[0] !== 0 || f.geometry.coordinates[1] !== 0)).toBe(true)
  })

  it('places a course at each upcoming session city, once per city', () => {
    const course = ev({ type: 'course', at: 'london' })
    const d = data([course], [session(course.id, 'leeds'), session(course.id, 'leeds', '2027-05-01'), session(course.id, 'paris')])
    const p = placeEvents(d)
    expect([...p.cities.values()].map((c) => [c.place.city, c.total])).toEqual([
      ['Leeds', 1],
      ['Paris', 1],
    ])
    expect(p.placedEvents).toBe(1)
    expect(p.pinTotal).toBe(2)
    // a session filter (e.g. a month) keeps only the matching cities; nothing is counted as unplaced
    const may = placeEvents(d, { includeSession: (s) => s.start.startsWith('2027-05') })
    expect([...may.cities.values()].map((c) => c.place.city)).toEqual(['Leeds'])
    const none = placeEvents(d, { includeSession: () => false })
    expect(none.pinTotal).toBe(0)
    expect(none.unplaced).toBe(0)
  })

  it('a course without placed sessions sits at its own city', () => {
    const course = ev({ type: 'course', at: 'lyon' })
    const d = data([course])
    expect(placesForEvent(d, d.events[0]).map((i) => d.places[i].city)).toEqual(['Lyon'])
  })

  it('colours a city by its best status and sorts its events by date', () => {
    const d = data([
      ev({ start: '2027-05-01', abstractOpen: false, abstractDeadline: '2026-01-01' }),
      ev({ start: '2027-02-01', abstractOpen: true, abstractDeadline: '2027-04-01' }),
      ev({ start: '2027-01-01' }),
    ])
    const london = [...placeEvents(d).cities.values()][0]
    expect(london).toMatchObject({ total: 3, closing: 0, open: 1, none: 1, closed: 1 })
    expect(london.events.map((i) => d.events[i].start)).toEqual(['2027-01-01', '2027-02-01', '2027-05-01'])
  })
})

describe('country pins', () => {
  it('sit at the count-weighted centre of the country’s placed cities', () => {
    const d = data([ev({ at: 'london' }), ev({ at: 'london' }), ev({ at: 'london' }), ev({ at: 'leeds' })])
    const uk = placeEvents(d).countries.get('c:United Kingdom')!
    expect(uk.total).toBe(4)
    expect(uk.cities.map((c) => c.place.city)).toEqual(['London', 'Leeds']) // biggest first
    // between the two, much nearer London (3 : 1)
    expect(uk.lat).toBeGreaterThan(51.51)
    expect(uk.lat).toBeLessThan(52.5)
    expect(uk.lon).toBeLessThan(-0.13)
    expect(uk.lon).toBeGreaterThan(-0.7)
  })

  it('sum their cities’ status counts and name a place with no country after itself', () => {
    const d = data([
      ev({ at: 'paris', abstractOpen: true, abstractDeadline: '2026-12-30' }),
      ev({ at: 'lyon' }),
      ev({ at: 'nocountry' }),
    ])
    const p = placeEvents(d)
    expect(p.countries.get('c:France')).toMatchObject({ label: 'France', total: 2, closing: 1, none: 1 })
    expect(p.countries.get('x:East Malling')).toMatchObject({ label: 'East Malling', total: 1 })
    const f = countryFeatures(p).features.find((x) => x.properties.key === 'c:France')!
    expect(f.properties).toMatchObject({ cities: 2, total: 2, closing: 1 })
  })

  it('the default view hides non-clinical events like the directory does', () => {
    const d = data([ev(), ev({ nonClinical: true })])
    expect(placeEvents(d, { include: atlasDefaultInclude }).pinTotal).toBe(1)
  })
})
