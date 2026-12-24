// The directory's "Nearest" sort (ATLAS-P2-T2): distance order, ties by date then name, online / unplaced split,
// the Atlas's units words, course session towns, client-side pages and the per-document reload rule.
import { describe, expect, it } from 'vitest'
import { DEFAULT_FILTERS, type DirectoryFilters } from '@/lib/directory-query'
import { compactAtlas, decodeAtlas } from '@/lib/atlas/data'
import {
  clampPage,
  compareNearest,
  isDirectoryListPath,
  nearestDistanceLine,
  nearestEvents,
  nearestPage,
  nearestRow,
  notInNearestLine,
  shouldReloadForNearest,
} from '@/lib/atlas/nearest'
import { GENERATED, PLACES, ev, raw, session } from './fixture'

const TODAY = GENERATED
const f = (over: Partial<DirectoryFilters> = {}): DirectoryFilters => ({ ...DEFAULT_FILTERS, ...over })

// Near Leeds city centre (a town a visitor might choose).
const NEAR_LEEDS = { lat: 53.8, lon: -1.55 }

const london = ev({ name: 'London Cardiology Update', at: 'london', start: '2027-03-10' })
const leeds = ev({ name: 'Leeds Heart Day', at: 'leeds', start: '2027-04-01' })
const paris = ev({ name: 'Paris Congress', at: 'paris', start: '2027-01-15' })
const boston = ev({ name: 'Boston Summit', at: 'boston', start: '2027-02-01' })
const online = ev({ name: 'Webinar series', at: null, format: 'online', start: '2027-01-05' })
const online2 = ev({ name: 'Online masterclass', at: null, format: 'online', start: '2027-01-06' })
const unplaced = ev({ name: 'Venue to be confirmed', at: 'nowhere', start: '2027-05-01' })
// A course whose own city is Boston but which runs sessions in London and Paris: its distance is to the nearest
// session town, never to Boston.
const course = ev({ name: 'Airway Skills', at: 'boston', type: 'course', start: '2027-02-01', end: '2027-09-30' })
const sessions = [session(course.id, 'paris', '2027-02-01'), session(course.id, 'london', '2027-06-12')]

const data = decodeAtlas(compactAtlas(raw([london, leeds, paris, boston, online, online2, unplaced, course], sessions)), TODAY)
const names = (r: ReturnType<typeof nearestEvents>) => r.items.map((i) => data.events[i.event].name)

describe('nearestEvents', () => {
  it('sorts by distance to the chosen place, nearest first', () => {
    const r = nearestEvents(data, f(), NEAR_LEEDS, TODAY)
    // the course's London session ties with the London conference: the earlier date (the conference) goes first
    expect(names(r)).toEqual(['Leeds Heart Day', 'London Cardiology Update', 'Airway Skills', 'Paris Congress', 'Boston Summit'])
    const miles = r.items.map((i) => i.miles)
    expect([...miles].sort((a, b) => a - b)).toEqual(miles)
    expect(r.items[0].miles).toBeLessThan(1)
  })

  it('leaves online events and events without a place out, and counts them', () => {
    const r = nearestEvents(data, f(), NEAR_LEEDS, TODAY)
    expect(names(r)).not.toContain('Webinar series')
    expect(names(r)).not.toContain('Venue to be confirmed')
    expect(r.online).toBe(2)
    expect(r.unplaced).toBe(1)
  })

  it('measures a course to its nearest upcoming session town, and dates the tie-break by that session', () => {
    const r = nearestEvents(data, f(), NEAR_LEEDS, TODAY)
    const item = r.items.find((i) => data.events[i.event].name === 'Airway Skills')!
    expect(data.places[item.place].city).toBe('London')
    expect(item.viaSession).toBe(true)
    expect(item.date).toBe('2027-06-12')
    // nearer Paris, the Paris session wins
    const fromParis = nearestEvents(data, f(), { lat: PLACES.paris.lat, lon: PLACES.paris.lon }, TODAY)
    const p = fromParis.items.find((i) => data.events[i.event].name === 'Airway Skills')!
    expect(data.places[p.place].city).toBe('Paris')
    expect(p.date).toBe('2027-02-01')
  })

  it('uses the CURRENT directory filters through the Atlas filter code (re-sorting on the device)', () => {
    expect(names(nearestEvents(data, f({ countryName: ['France'] }), NEAR_LEEDS, TODAY))).toEqual(['Paris Congress', 'Airway Skills'])
    expect(names(nearestEvents(data, f({ type: ['course'] }), NEAR_LEEDS, TODAY))).toEqual(['Airway Skills'])
    const ukOnly = nearestEvents(data, f({ scope: 'uk' }), NEAR_LEEDS, TODAY)
    expect(names(ukOnly)).toEqual(['Leeds Heart Day', 'London Cardiology Update', 'Airway Skills'])
    // online events drop out while a place filter is on (same rule as the Atlas)
    expect(ukOnly.online).toBe(0)
    // a region filter cannot apply (the Atlas data has no region): ignored rather than emptying the list
    expect(names(nearestEvents(data, f({ region: ['Yorkshire and the Humber'] }), NEAR_LEEDS, TODAY))).toHaveLength(5)
  })

  it('breaks distance ties by date, then by name', () => {
    const a = ev({ name: 'Zeta meeting', at: 'leeds', start: '2027-02-01' })
    const b = ev({ name: 'alpha meeting', at: 'leeds', start: '2027-02-01' })
    const c = ev({ name: 'Early meeting', at: 'leeds', start: '2027-01-10' })
    const d = ev({ name: 'Undated meeting', at: 'leeds', start: null, end: null })
    const tie = decodeAtlas(compactAtlas(raw([a, b, c, d])), TODAY)
    const r = nearestEvents(tie, f(), NEAR_LEEDS, TODAY)
    expect(r.items.map((i) => tie.events[i.event].name)).toEqual(['Early meeting', 'alpha meeting', 'Zeta meeting', 'Undated meeting'])
    expect(new Set(r.items.map((i) => i.miles)).size).toBe(1)
  })

  it('compareNearest is a total order (same place, same date, same name → id)', () => {
    const a = ev({ name: 'Same', at: 'leeds', start: '2027-02-01' })
    const b = ev({ name: 'Same', at: 'leeds', start: '2027-02-01' })
    const twin = decodeAtlas(compactAtlas(raw([b, a].sort((x, y) => y.id - x.id))), TODAY)
    const r = nearestEvents(twin, f(), NEAR_LEEDS, TODAY)
    expect(r.items.map((i) => twin.events[i.event].id)).toEqual([a.id, b.id].sort((x, y) => x - y))
    expect(compareNearest(r.items[0], r.items[1], twin)).toBeLessThan(0)
  })
})

describe('distance words and units (the Atlas\'s words)', () => {
  const r = nearestEvents(data, f(), NEAR_LEEDS, TODAY)
  const at = (name: string) => r.items.find((i) => data.events[i.event].name === name)!

  it('miles by default wording, km on the switch', () => {
    expect(nearestDistanceLine(at('Leeds Heart Day'), data, 'mi')).toBe('Under 5 miles away')
    expect(nearestDistanceLine(at('Leeds Heart Day'), data, 'km')).toBe('Under 5 km away')
    expect(nearestDistanceLine(at('London Cardiology Update'), data, 'mi')).toMatch(/^About 1\d0 miles away$/)
    expect(nearestDistanceLine(at('London Cardiology Update'), data, 'km')).toMatch(/^About 2\d0 km away$/)
  })

  it('a course names its session town', () => {
    expect(nearestDistanceLine(at('Airway Skills'), data, 'mi')).toMatch(/^About 1\d0 miles away · nearest session in London$/)
  })

  it('says what is left out, with counts, or nothing', () => {
    expect(notInNearestLine(2, 1)).toBe('Not sorted by distance: 2 online events and 1 event without a place yet.')
    expect(notInNearestLine(1, 0)).toBe('Not sorted by distance: 1 online event.')
    expect(notInNearestLine(0, 1200)).toBe('Not sorted by distance: 1,200 events without a place yet.')
    expect(notInNearestLine(0, 0)).toBeNull()
  })

  it('rows link to the plain event page (not the Atlas return link)', () => {
    const row = nearestRow(at('Leeds Heart Day'), data)
    expect(row.href).toBe(`/conferences/${leeds.id}`)
    expect(row.city).toBe('Leeds')
    expect(row.name).toBe('Leeds Heart Day')
  })
})

describe('a course row shows the date of the session it names (F-ATLAS-P2 #4)', () => {
  // London on 5 Jan, Leeds on 12 Mar; the visitor is near Leeds.
  const skills = ev({ name: 'Suturing Skills', at: null, type: 'course', format: 'in_person', start: '2027-01-05', end: '2027-03-12' })
  const d = decodeAtlas(compactAtlas(raw([skills], [session(skills.id, 'london', '2027-01-05'), session(skills.id, 'leeds', '2027-03-12')])), TODAY)

  it('near Leeds: the row reads 12 Mar, the Leeds session, not the London one', () => {
    const r = nearestEvents(d, f(), NEAR_LEEDS, TODAY)
    expect(r.items).toHaveLength(1)
    expect(nearestDistanceLine(r.items[0], d, 'mi')).toBe('Under 5 miles away · nearest session in Leeds')
    const row = nearestRow(r.items[0], d)
    expect(row.startDate).toBe('2027-03-12')
    expect(row.endDate).toBe('2027-03-12')
  })

  it('near London: the same course reads 5 Jan', () => {
    const r = nearestEvents(d, f(), { lat: 51.5, lon: -0.12 }, TODAY)
    expect(nearestRow(r.items[0], d).startDate).toBe('2027-01-05')
  })

  it('a lowest price of 0 is not shown as "Free" (the highest price is not in the payload); other prices stay', () => {
    const member = ev({ name: 'Members Free Day', at: 'leeds', priceFrom: 0 })
    const d2 = decodeAtlas(compactAtlas(raw([member, ev({ name: 'Paid Day', at: 'leeds', priceFrom: 120 })])), TODAY)
    const r = nearestEvents(d2, f(), NEAR_LEEDS, TODAY)
    const rowOf = (n: string) => nearestRow(r.items.find((i) => d2.events[i.event].name === n)!, d2)
    expect(rowOf('Members Free Day').priceMin).toBeNull()
    expect(rowOf('Paid Day').priceMin).toBe(120)
    // no default stands in for facts the payload does not carry
    expect(rowOf('Paid Day').abstractDeadlineNote).toBeNull()
  })

  it('an event placed by its own city keeps its own dates', () => {
    const r = nearestEvents(data, f(), NEAR_LEEDS, TODAY)
    const row = nearestRow(r.items.find((i) => data.events[i.event].name === 'Leeds Heart Day')!, data)
    expect(row.startDate).toBe('2027-04-01')
  })
})

describe('client-side pages (the directory page size)', () => {
  const items = Array.from({ length: 65 }, (_, i) => i)
  it('slices with the page size and clamps the page', () => {
    expect(nearestPage(items, 1, 30)).toEqual({ rows: items.slice(0, 30), page: 1 })
    expect(nearestPage(items, 3, 30)).toEqual({ rows: items.slice(60), page: 3 })
    expect(nearestPage(items, 9, 30).page).toBe(3)
    expect(nearestPage(items, 0, 30).page).toBe(1)
    expect(nearestPage([], 4, 30)).toEqual({ rows: [], page: 1 })
    expect(clampPage(2.7, 100, 30)).toBe(2)
  })
})

describe('location permission on the directory (one reload at most, per document)', () => {
  it('reloads only when blocked AND the document was loaded somewhere other than /conferences', () => {
    expect(shouldReloadForNearest(false, 'https://www.medi-con.co.uk/')).toBe(true)
    expect(shouldReloadForNearest(false, 'https://www.medi-con.co.uk/conferences/42')).toBe(true)
    expect(shouldReloadForNearest(false, 'https://www.medi-con.co.uk/atlas')).toBe(true)
    expect(shouldReloadForNearest(false, 'https://www.medi-con.co.uk/conferences?sort=nearest')).toBe(false)
    expect(shouldReloadForNearest(false, 'https://www.medi-con.co.uk/conferences/')).toBe(false)
    expect(shouldReloadForNearest(true, 'https://www.medi-con.co.uk/')).toBe(false)
    expect(shouldReloadForNearest(null, 'https://www.medi-con.co.uk/')).toBe(false)
    expect(shouldReloadForNearest(false, null)).toBe(false)
    expect(shouldReloadForNearest(false, 'not a url')).toBe(false)
  })

  it('after the one reload the document is /conferences, so it never reloads again', () => {
    let doc = 'https://www.medi-con.co.uk/saved'
    let reloads = 0
    for (let i = 0; i < 5; i++) {
      if (!shouldReloadForNearest(false, doc)) break
      reloads++
      doc = 'https://www.medi-con.co.uk/conferences?sort=nearest'
    }
    expect(reloads).toBe(1)
  })

  it('matches exactly the directory list path', () => {
    expect(isDirectoryListPath('/conferences')).toBe(true)
    expect(isDirectoryListPath('/conferences/')).toBe(true)
    expect(isDirectoryListPath('/conferences/1')).toBe(false)
    expect(isDirectoryListPath('/conferencesx')).toBe(false)
  })
})
