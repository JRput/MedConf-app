import { describe, expect, it } from 'vitest'
import { AtlasPayloadError, compactAtlas, decodeAtlas, type AtlasPayload } from '@/lib/atlas/data'
import { pinStatus } from '@/lib/atlas/status'
import { GENERATED, ev, raw, session } from './fixture'

describe('compactAtlas / decodeAtlas', () => {
  it('round-trips every field the Atlas uses', () => {
    const e = ev({
      name: 'ESC Congress 2027',
      start: '2027-08-27',
      end: '2027-08-30',
      abstractOpen: true,
      abstractDeadline: '2027-01-05',
      nextEarlyBird: '2027-05-31',
      flagship: true,
      mayBeCancelled: true,
      cpdPoints: 24.5,
      at: 'paris',
    })
    const data = decodeAtlas(compactAtlas(raw([e])), GENERATED)
    const out = data.events[0]
    expect(out).toMatchObject({
      id: e.id,
      name: 'ESC Congress 2027',
      specialty: 'Cardiology',
      type: 'conference',
      format: 'in_person',
      society: 'ESC',
      start: '2027-08-27',
      end: '2027-08-30',
      abstractOpen: true,
      abstractDeadline: '2027-01-05',
      nextEarlyBird: '2027-05-31',
      cpd: true,
      cpdPoints: 24.5,
      priceBand: '300-500',
      priceFrom: 350,
      priceCurrency: 'EUR',
      flagship: true,
      mayBeCancelled: true,
      nonClinical: false,
      onDemand: false,
      status: 'closing', // 13 days before the deadline
    })
    expect(data.places[out.place!]).toMatchObject({ city: 'Paris', country: 'France', lat: 48.86, lon: 2.35 })
  })

  it('drops what the Atlas does not use (organiser URL, source name, region, note text)', () => {
    const payload = compactAtlas(raw([ev({ abstractNote: 'Poster submissions — see page for submission date', region: 'Île-de-France' })]))
    const json = JSON.stringify(payload)
    expect(json).not.toContain('organiser.example')
    expect(json).not.toContain('Poster submissions')
    expect(json).not.toContain('Île-de-France')
    expect(json).not.toContain('"esc"')
  })

  it('stores dates as whole-day offsets from the generated date', () => {
    const p = compactAtlas(raw([ev({ start: '2026-12-24', end: '2027-01-23', abstractDeadline: '2026-12-01' })]))
    expect(p.g).toBe(GENERATED)
    expect(p.ev.s[0]).toBe(1)
    expect(p.ev.e[0]).toBe(31)
    expect(p.ev.ad[0]).toBe(-22)
  })

  it('shares one dictionary entry per repeated string and one place per city', () => {
    const p = compactAtlas(raw([ev(), ev(), ev({ at: 'leeds', specialty: 'Oncology' })]))
    expect(p.dict.sp).toEqual(['Cardiology', 'Oncology'])
    expect(p.pl.c).toEqual(['London', 'Leeds'])
    expect(p.ev.p).toEqual([0, 0, 1])
  })

  it('keeps unplaced cities with no position (never 0,0) and events without a city with no place', () => {
    const data = decodeAtlas(compactAtlas(raw([ev({ at: 'nowhere' }), ev({ at: null })])), GENERATED)
    expect(data.places).toHaveLength(1)
    expect(data.places[0]).toMatchObject({ city: 'Atlantis', lat: null, lon: null })
    expect(data.events[1].place).toBeNull()
  })

  it('attaches course sessions to their course and skips sessions of unknown courses', () => {
    const course = ev({ type: 'course' })
    const data = decodeAtlas(compactAtlas(raw([course], [session(course.id, 'leeds'), session(course.id, 'paris'), session(99999, 'lyon')])), GENERATED)
    expect(data.sessions).toHaveLength(2)
    expect(data.events[0].sessions).toEqual([0, 1])
    expect(data.places[data.sessions[1].place].city).toBe('Paris')
  })

  it('reads every abstract state exactly as the site-wide rule does with the full note', () => {
    const cases = [
      { abstractOpen: true, abstractDeadline: '2027-01-06', abstractNote: null }, // 14 days: closing
      { abstractOpen: true, abstractDeadline: '2027-01-07', abstractNote: null }, // 15 days: open
      { abstractOpen: true, abstractDeadline: null, abstractNote: 'Abstract submission — see page for submission date' },
      { abstractOpen: true, abstractDeadline: null, abstractNote: null },
      { abstractOpen: false, abstractDeadline: '2026-11-30', abstractNote: null },
      { abstractOpen: false, abstractDeadline: null, abstractNote: 'Abstract submission — closed' },
      { abstractOpen: false, abstractDeadline: null, abstractNote: 'Call for papers — see page for submission date' },
      { abstractOpen: false, abstractDeadline: '2027-03-01', abstractNote: 'Submission opens 1 January 2027' },
    ]
    const events = cases.map((c) => ev(c))
    const data = decodeAtlas(compactAtlas(raw(events)), GENERATED)
    const expected = events.map((e) => pinStatus({ open: !!e.abstractOpen, deadline: e.abstractDeadline, note: e.abstractNote }, GENERATED))
    expect(data.events.map((e) => e.status)).toEqual(expected)
    expect(expected).toEqual(['closing', 'open', 'open', 'none', 'closed', 'closed', 'none', 'none'])
  })

  it('re-reads dated calls with the visitor’s own day', () => {
    const p = compactAtlas(raw([ev({ abstractOpen: true, abstractDeadline: '2027-02-01' })]))
    expect(decodeAtlas(p, '2026-12-23').events[0].status).toBe('open')
    expect(decodeAtlas(p, '2027-01-20').events[0].status).toBe('closing')
    expect(decodeAtlas(p, '2027-02-02').events[0].status).toBe('closed')
  })

  it('drops duplicate event ids and survives null lists', () => {
    const a = ev()
    expect(compactAtlas(raw([a, { ...a }])).ev.id).toEqual([a.id])
    expect(compactAtlas({ generated: GENERATED, events: null, sessions: null }).ev.id).toEqual([])
  })

  it('refuses a payload of another version or with uneven columns', () => {
    const good = compactAtlas(raw([ev(), ev()]))
    expect(() => decodeAtlas({ ...good, v: 2 } as unknown as AtlasPayload)).toThrow(AtlasPayloadError)
    const bad = { ...good, ev: { ...good.ev, n: ['only one'] } }
    expect(() => decodeAtlas(bad)).toThrow(AtlasPayloadError)
  })

  it('throws when the database payload has no date', () => {
    expect(() => compactAtlas({ generated: '', events: [], sessions: [] })).toThrow()
  })
})
