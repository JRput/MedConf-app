// UX Brief E §5: the public landing pages' data path and pure helpers.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  LANDING_FIELDS,
  allLandingPages,
  buildLandingModel,
  fetchLandingEvents,
  groupByMonth,
  jsonLdString,
  landingHasMinimum,
  landingIntro,
  landingJsonLd,
  landingSociety,
  landingSpecialty,
  landingStats,
  placeLine,
  resetLandingWarnings,
  societyPageFor,
  specialtyPageForRaw,
  toLandingEvent,
  yearsLabel,
  type LandingEvent,
} from '../landing'
import { expandSpecialtyFilter } from '../directory-query'
import { SPECIALTY_PARENTS } from '../taxonomy/specialties'
import { SOCIETIES } from '../taxonomy/societies'
import type { RpcClient } from '../preview'

const TODAY = '2026-12-13'

/** What an over-eager function might return: the nine public keys PLUS locked ones. */
const LEAKY = {
  id: 548,
  conference_name: 'Cardiology Update 2027',
  start_date: '2027-03-01',
  end_date: '2027-03-03',
  city: 'Leeds',
  country: 'United Kingdom',
  event_format: 'in_person',
  event_type: 'conference',
  society: 'RCP',
  price_gbp: 999,
  price_from: 499,
  cpd_points: 12,
  cpd_accredited: true,
  abstract_deadline: '2026-12-15',
  next_early_bird_deadline: '2027-01-10',
  venue_name: 'Secret Venue Hall',
  booking_url: 'https://organiser.example/book',
}

const ev = (over: Partial<LandingEvent> = {}): LandingEvent => ({
  id: 1,
  conference_name: 'Event',
  start_date: '2027-01-10',
  end_date: null,
  city: 'London',
  country: 'United Kingdom',
  event_format: 'in_person',
  event_type: 'conference',
  society: 'RCP',
  ...over,
})

let warn: ReturnType<typeof vi.spyOn>
let err: ReturnType<typeof vi.spyOn>
beforeEach(() => {
  resetLandingWarnings()
  warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
  err = vi.spyOn(console, 'error').mockImplementation(() => {})
})
afterEach(() => vi.restoreAllMocks())

describe('E5.1: the data path carries only the nine public fields', () => {
  it('toLandingEvent copies exactly the nine keys', () => {
    const out = toLandingEvent(LEAKY)!
    expect(Object.keys(out).sort()).toEqual([...LANDING_FIELDS].sort())
    const json = JSON.stringify(out)
    for (const k of ['price', 'fee', 'cpd', 'deadline', 'early_bird', 'venue', 'url', '999', '499', '2026-12-15']) {
      expect(json.toLowerCase()).not.toContain(k)
    }
  })

  it('fetchLandingEvents returns only the nine keys even when the function over-returns', async () => {
    const client: RpcClient = { rpc: async () => ({ data: [LEAKY, { ...LEAKY, id: 549 }], error: null }) }
    const r = await fetchLandingEvents(client, 'society', 'RCP')
    expect(r.status).toBe('ok')
    if (r.status !== 'ok') return
    expect(r.data).toHaveLength(2)
    for (const row of r.data) expect(Object.keys(row).sort()).toEqual([...LANDING_FIELDS].sort())
    expect(JSON.stringify(r.data)).not.toMatch(/price|fee|cpd|deadline|venue|organiser/i)
  })

  it('drops rows without an id, a name or a start date, and bad enum values', () => {
    expect(toLandingEvent({ ...LEAKY, id: null })).toBeNull()
    expect(toLandingEvent({ ...LEAKY, conference_name: '  ' })).toBeNull()
    expect(toLandingEvent({ ...LEAKY, start_date: null })).toBeNull()
    expect(toLandingEvent({ ...LEAKY, event_format: 'teleport', event_type: 'party' })).toMatchObject({ event_format: null, event_type: null })
  })
})

describe('fetchLandingEvents', () => {
  it('specialty: passes the parent slug and the directory expansion of it (same mapping as the directory)', async () => {
    const calls: Array<[string, unknown]> = []
    const client: RpcClient = { rpc: async (fn, args) => (calls.push([fn, args]), { data: [], error: null }) }
    await fetchLandingEvents(client, 'specialty', 'oncology')
    expect(calls).toEqual([
      ['landing_events', { p_kind: 'specialty', p_key: 'oncology', p_specialty_raw: expandSpecialtyFilter(['oncology']) }],
    ])
    expect(expandSpecialtyFilter(['oncology'])).toContain('Clinical Oncology')
  })

  it('society: passes the code only', async () => {
    const calls: Array<[string, unknown]> = []
    const client: RpcClient = { rpc: async (fn, args) => (calls.push([fn, args]), { data: [], error: null }) }
    await fetchLandingEvents(client, 'society', 'Resus Council UK')
    expect(calls).toEqual([['landing_events', { p_kind: 'society', p_key: 'Resus Council UK' }]])
  })

  it('unknown slug / code / Community / other: no database call, zero rows', async () => {
    const rpc = vi.fn()
    const client = { rpc } as unknown as RpcClient
    for (const [k, key] of [['specialty', 'other'], ['specialty', 'nope'], ['society', 'Community'], ['society', 'NOPE'], ['society', 'toString']] as const) {
      expect(await fetchLandingEvents(client, k, key)).toEqual({ status: 'ok', data: [] })
    }
    expect(rpc).not.toHaveBeenCalled()
  })

  it('PGRST202 is "missing" (warns once, no data in the log); other codes are "error" with the code only', async () => {
    const missing: RpcClient = { rpc: async () => ({ data: null, error: { code: 'PGRST202', message: 'nf' } }) }
    expect(await fetchLandingEvents(missing, 'society', 'RCP')).toEqual({ status: 'missing' })
    expect(await fetchLandingEvents(missing, 'society', 'RCP')).toEqual({ status: 'missing' })
    expect(warn).toHaveBeenCalledTimes(1)
    const failing: RpcClient = { rpc: async () => ({ data: null, error: { code: '42501', message: 'secret detail' } }) }
    expect(await fetchLandingEvents(failing, 'society', 'RCP')).toEqual({ status: 'error' })
    expect(JSON.stringify(err.mock.calls)).not.toContain('secret detail')
    expect(await fetchLandingEvents({ rpc: async () => ({ data: {}, error: null }) }, 'society', 'RCP')).toEqual({ status: 'error' })
  })

  it('landingHasMinimum reads at most 3 rows (Range 0-2)', async () => {
    const ranges: Array<[number, number]> = []
    const make = (n: number): RpcClient => ({
      rpc: () => {
        const p = Promise.resolve({ data: [], error: null })
        return Object.assign(p, {
          range: (a: number, b: number) => {
            ranges.push([a, b])
            return Promise.resolve({ data: Array.from({ length: n }, (_, i) => ({ ...LEAKY, id: i + 1 })), error: null })
          },
        })
      },
    })
    expect(await landingHasMinimum(make(3), 'society', 'RCP')).toBe('yes')
    expect(await landingHasMinimum(make(2), 'specialty', 'oncology')).toBe('no')
    expect(ranges).toEqual([[0, 2], [0, 2]])
    expect(await landingHasMinimum(make(9), 'society', 'Community')).toBe('no')
  })
})

describe('which pages exist', () => {
  it('every taxonomy parent except "other"; every society code except Community', () => {
    expect(landingSpecialty('oncology')?.label).toBe('Oncology')
    expect(landingSpecialty('other')).toBeNull()
    expect(landingSociety('RCGP')?.name).toBe('Royal College of General Practitioners')
    expect(landingSociety('Community')).toBeNull()
    expect(landingSociety('constructor')).toBeNull()
    const pages = allLandingPages()
    expect(pages.filter((p) => p.kind === 'specialty')).toHaveLength(SPECIALTY_PARENTS.length - 1)
    expect(pages.filter((p) => p.kind === 'society')).toHaveLength(Object.keys(SOCIETIES).length - 1)
    expect(pages.length).toBeLessThan(400)
  })

  it('maps a raw stored specialty to its parent page, and a society code to its page (encoded)', () => {
    expect(specialtyPageForRaw('Clinical Oncology')).toBe('/specialties/oncology')
    expect(specialtyPageForRaw('Totally Unknown Label')).toBeNull() // "other" has no page
    expect(specialtyPageForRaw(null)).toBeNull()
    expect(societyPageFor('Resus Council UK')).toBe('/societies/Resus%20Council%20UK')
    expect(societyPageFor('Community')).toBeNull()
    expect(societyPageFor(null)).toBeNull()
  })
})

describe('presentation helpers', () => {
  it('groups by month in order; a running event sits under the current month', () => {
    const g = groupByMonth(
      [
        ev({ id: 3, start_date: '2027-02-01' }),
        ev({ id: 1, start_date: '2026-11-20', end_date: '2027-01-30' }),
        ev({ id: 2, start_date: '2026-12-20' }),
      ],
      TODAY
    )
    expect(g.map((x) => [x.label, x.events.map((e) => e.id)])).toEqual([
      ['December 2026', [1, 2]],
      ['February 2027', [3]],
    ])
  })

  it('years label from the data, else the 12-month window', () => {
    expect(yearsLabel([ev({ start_date: '2026-12-20' }), ev({ start_date: '2027-06-01' })], TODAY)).toBe('2026–27')
    expect(yearsLabel([ev({ start_date: '2027-03-01' })], TODAY)).toBe('2027')
    expect(yearsLabel([], TODAY)).toBe('2026–27')
  })

  it('intro is factual and built from counts only', () => {
    const events = [
      ev({ id: 1, event_type: 'conference', city: 'London', country: 'United Kingdom', society: 'RCP' }),
      ev({ id: 2, event_type: 'course', city: 'Paris', country: 'France', society: 'ESMO' }),
      ev({ id: 3, event_type: 'course', event_format: 'online', city: null, country: null, society: 'ESMO' }),
    ]
    const text = landingIntro('in Oncology', landingStats(events), 'specialty')
    expect(text).toBe(
      'MedConf lists 3 upcoming events in Oncology starting in the next 12 months: 1 conference and 2 courses. They take place in 2 cities across 2 countries, and 1 is online. They come from 2 societies and organisers.'
    )
    expect(landingIntro('from RCP', landingStats([]), 'society')).toBe('')
    const capped = landingIntro('in Oncology', landingStats(Array.from({ length: 200 }, (_, i) => ev({ id: i + 1 }))), 'specialty')
    expect(capped).toMatch(/^These are the next 200 upcoming events in Oncology/)
  })

  it('place line by format', () => {
    expect(placeLine({ city: 'Leeds', country: 'United Kingdom', event_format: 'in_person' })).toBe('Leeds, United Kingdom')
    expect(placeLine({ city: 'Leeds', country: 'United Kingdom', event_format: 'online' })).toBe('Online')
    expect(placeLine({ city: 'Leeds', country: null, event_format: 'hybrid' })).toBe('Leeds and online')
    expect(placeLine({ city: null, country: null, event_format: 'in_person' })).toBe('Location to be confirmed')
  })

  it('JSON-LD ItemList of Events: name, dates, location by format, url; never an offer or price', () => {
    const ld = landingJsonLd(
      [ev({ id: 7, event_format: 'online' }), ev({ id: 8, event_format: 'hybrid', end_date: '2027-01-12' }), ev({ id: 9 })],
      { name: 'Oncology events', pageUrl: 'https://x.test/specialties/oncology', siteUrl: 'https://x.test/' }
    ) as { itemListElement: Array<{ position: number; item: Record<string, unknown> }> }
    expect(ld).toMatchObject({ '@type': 'ItemList', numberOfItems: 3 })
    const [a, b, c] = ld.itemListElement
    expect(a.position).toBe(1)
    expect(a.item).toMatchObject({ '@type': 'Event', url: 'https://x.test/conferences/7', location: { '@type': 'VirtualLocation' } })
    expect(Array.isArray(b.item.location)).toBe(true)
    expect(b.item.endDate).toBe('2027-01-12')
    expect(c.item.location).toMatchObject({ '@type': 'Place', name: 'London' })
    expect(JSON.stringify(ld)).not.toMatch(/offer|price|currency|cpd|deadline/i)
  })

  it('jsonLdString escapes "<" so a scraped name cannot close the script tag', () => {
    const s = jsonLdString({ name: '</script><script>alert(1)</script>' })
    expect(s).not.toContain('<')
    expect(JSON.parse(s).name).toBe('</script><script>alert(1)</script>')
  })

  it('page model: H1, canonical, noindex under 3 events', () => {
    const base = { kind: 'specialty' as const, key: 'oncology', subject: 'Oncology', introSubject: 'in Oncology', describe: 'Oncology', today: TODAY, siteUrl: 'https://medconf.example' }
    const two = buildLandingModel({ ...base, events: [ev({ id: 1, start_date: '2026-12-20' }), ev({ id: 2, start_date: '2027-05-01' })] })
    expect(two.heading).toBe('Oncology conferences, courses and CPD events 2026–27')
    expect(two.pageUrl).toBe('https://medconf.example/specialties/oncology')
    expect(two.index).toBe(false)
    const three = buildLandingModel({ ...base, events: [ev({ id: 1 }), ev({ id: 2 }), ev({ id: 3 })] })
    expect(three.index).toBe(true)
    expect(three.title).toBe('Oncology conferences, courses and CPD events 2027 — MedConf')
    expect(buildLandingModel({ ...base, events: [] }).jsonLd).toBeNull()
  })
})
