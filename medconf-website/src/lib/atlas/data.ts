// Atlas data: the database payload (atlas_data(), ≈ 1.9 MB of JSON objects), the COMPACT wire format the
// /api/atlas endpoint sends (column arrays + dictionaries + day offsets, ≈ 9× smaller before gzip), and the decoded
// shape the map works with. Pure functions only: compactAtlas() runs on the server, decodeAtlas() in the browser.
//
// Wire format v1 (Level-2 decision, recorded in the ATLAS-B1 report):
//   g      the database's current_date (YYYY-MM-DD); every date below is a whole-day offset from it
//   dict   string dictionaries for repeated values (specialty, type, format, society, price band, currency, schedule)
//   pl     places: one row per distinct (city, country, position); lat/lon rounded to 2 dp (~1 km; pins are city-level)
//   ev     events as columns; strings from dict are indices; flags packed in one bit field
//   se     upcoming course sessions as columns (event index, place index, start, end)
// Dropped on purpose (the Atlas does not use them, or they are fetched with the full event page): organiser URL,
// source short name, region, the abstract note TEXT (only its date-independent reading `au` travels).

import { localTodayIso } from '@/lib/event/abstract-status'
import { statusFromCompact, undatedCode, type PinStatus } from '@/lib/atlas/status'

/* ------------------------------------------------------------------ database payload (atlas_data()) */

export interface AtlasRawEvent {
  id: number
  name: string
  specialty: string | null
  type: string | null
  start: string | null
  end: string | null
  format: string | null
  city: string | null
  region?: string | null
  country: string | null
  lat: number | null
  lon: number | null
  society: string | null
  sourceShortName?: string | null
  cpd: boolean | null
  cpdPoints: number | null
  abstractOpen: boolean | null
  abstractDeadline: string | null
  abstractNote: string | null
  priceBand: string | null
  priceFrom: number | null
  priceCurrency: string | null
  nextEarlyBird: string | null
  nonClinical: boolean | null
  flagship: boolean | null
  onDemand: boolean | null
  scheduleType: string | null
  locationCount: number | null
  mayBeCancelled: boolean | null
  organiserUrl?: string | null
}

export interface AtlasRawSession {
  id: number
  courseId: number
  start: string
  end: string | null
  city: string
  region?: string | null
  country: string | null
  lat: number | null
  lon: number | null
}

export interface AtlasRaw {
  generated: string
  events: AtlasRawEvent[] | null
  sessions: AtlasRawSession[] | null
}

/* ------------------------------------------------------------------ wire format */

export const ATLAS_PAYLOAD_VERSION = 1

type N = number | null

export interface AtlasPayload {
  v: typeof ATLAS_PAYLOAD_VERSION
  g: string
  dict: { sp: string[]; ty: string[]; fo: string[]; so: string[]; pb: string[]; cu: string[]; st: string[] }
  pl: { c: string[]; k: (string | null)[]; la: N[]; lo: N[] }
  ev: {
    id: number[]
    n: string[]
    sp: N[]
    ty: N[]
    fo: N[]
    so: N[]
    pb: N[]
    cu: N[]
    st: N[]
    /** start / end / abstract deadline / next early-bird deadline: day offsets from g */
    s: N[]
    e: N[]
    ad: N[]
    eb: N[]
    /** place index into pl (the event's own city), null when it has none */
    p: N[]
    /** bit field, see FLAG */
    fl: number[]
    /** abstract reading without a date: index into UNDATED_CODES */
    au: number[]
    cp: N[]
    pf: N[]
    lc: N[]
  }
  se: { ev: number[]; p: number[]; s: number[]; e: N[] }
}

export const FLAG = {
  cpd: 1,
  abstractOpen: 2,
  nonClinical: 4,
  flagship: 8,
  onDemand: 16,
  mayBeCancelled: 32,
} as const

/* ------------------------------------------------------------------ decoded shape */

export interface AtlasPlace {
  /** index in places */
  idx: number
  /** stable key for map features: "p<idx>" */
  key: string
  city: string
  country: string | null
  lat: number | null
  lon: number | null
}

export interface AtlasEvent {
  idx: number
  id: number
  name: string
  specialty: string | null
  type: string | null
  format: string | null
  society: string | null
  start: string | null
  end: string | null
  /** the event's own place (index), or null */
  place: number | null
  status: PinStatus
  abstractOpen: boolean
  abstractDeadline: string | null
  cpd: boolean
  cpdPoints: number | null
  priceBand: string | null
  priceFrom: number | null
  priceCurrency: string | null
  nextEarlyBird: string | null
  nonClinical: boolean
  flagship: boolean
  onDemand: boolean
  mayBeCancelled: boolean
  scheduleType: string | null
  locationCount: number | null
  /** indices into sessions (upcoming course sessions with a city) */
  sessions: number[]
}

export interface AtlasSession {
  idx: number
  event: number
  place: number
  start: string
  end: string | null
}

export interface AtlasData {
  generated: string
  places: AtlasPlace[]
  events: AtlasEvent[]
  sessions: AtlasSession[]
}

/* ------------------------------------------------------------------ dates */

const DAY_MS = 86_400_000

function isoToDay(iso: string | null | undefined): number | null {
  if (!iso) return null
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso)
  if (!m) return null
  return Math.round(Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3])) / DAY_MS)
}

function dayToIso(day: number): string {
  return new Date(day * DAY_MS).toISOString().slice(0, 10)
}

/* ------------------------------------------------------------------ compact (server) */

function round2(n: number | null | undefined): number | null {
  if (n == null || !Number.isFinite(n)) return null
  return Math.round(n * 100) / 100
}

function dictionary() {
  const list: string[] = []
  const index = new Map<string, number>()
  return {
    list,
    of(v: string | null | undefined): number | null {
      if (v == null || v === '') return null
      let i = index.get(v)
      if (i === undefined) {
        i = list.length
        list.push(v)
        index.set(v, i)
      }
      return i
    },
  }
}

function clean(s: string | null | undefined): string | null {
  const t = s?.trim()
  return t ? t : null
}

/** Turns the database payload into the compact wire format. Pure; no clock (dates are offsets from `generated`). */
export function compactAtlas(raw: AtlasRaw): AtlasPayload {
  const base = isoToDay(raw.generated)
  if (base === null) throw new Error('atlas_data: missing generated date')
  const rel = (iso: string | null | undefined) => {
    const d = isoToDay(iso)
    return d === null ? null : d - base
  }

  const dSp = dictionary(), dTy = dictionary(), dFo = dictionary(), dSo = dictionary(), dPb = dictionary(), dCu = dictionary(), dSt = dictionary()
  const pl: AtlasPayload['pl'] = { c: [], k: [], la: [], lo: [] }
  const placeIndex = new Map<string, number>()
  const placeOf = (city: string | null | undefined, country: string | null | undefined, lat: number | null, lon: number | null): number | null => {
    const c = clean(city)
    if (!c) return null
    const k = clean(country)
    const la = round2(lat), lo = round2(lon)
    const key = `${c.toLowerCase()}|${(k ?? '').toLowerCase()}|${la}|${lo}`
    let i = placeIndex.get(key)
    if (i === undefined) {
      i = pl.c.length
      pl.c.push(c)
      pl.k.push(k)
      pl.la.push(la === null || lo === null ? null : la)
      pl.lo.push(la === null || lo === null ? null : lo)
      placeIndex.set(key, i)
    }
    return i
  }

  const ev: AtlasPayload['ev'] = { id: [], n: [], sp: [], ty: [], fo: [], so: [], pb: [], cu: [], st: [], s: [], e: [], ad: [], eb: [], p: [], fl: [], au: [], cp: [], pf: [], lc: [] }
  const eventIndex = new Map<number, number>()
  for (const r of raw.events ?? []) {
    if (!r || typeof r.id !== 'number' || eventIndex.has(r.id)) continue
    eventIndex.set(r.id, ev.id.length)
    const open = r.abstractOpen === true
    ev.id.push(r.id)
    ev.n.push(r.name ?? '')
    ev.sp.push(dSp.of(r.specialty))
    ev.ty.push(dTy.of(r.type))
    ev.fo.push(dFo.of(r.format))
    ev.so.push(dSo.of(r.society))
    ev.pb.push(dPb.of(r.priceBand))
    ev.cu.push(dCu.of(r.priceCurrency))
    ev.st.push(dSt.of(r.scheduleType))
    ev.s.push(rel(r.start))
    ev.e.push(rel(r.end))
    ev.ad.push(rel(r.abstractDeadline))
    ev.eb.push(rel(r.nextEarlyBird))
    ev.p.push(placeOf(r.city, r.country, r.lat, r.lon))
    ev.fl.push(
      (r.cpd ? FLAG.cpd : 0) |
        (open ? FLAG.abstractOpen : 0) |
        (r.nonClinical ? FLAG.nonClinical : 0) |
        (r.flagship ? FLAG.flagship : 0) |
        (r.onDemand ? FLAG.onDemand : 0) |
        (r.mayBeCancelled ? FLAG.mayBeCancelled : 0)
    )
    ev.au.push(undatedCode(open, r.abstractNote ?? null))
    ev.cp.push(r.cpdPoints ?? null)
    ev.pf.push(r.priceFrom ?? null)
    ev.lc.push(r.locationCount ?? null)
  }

  const se: AtlasPayload['se'] = { ev: [], p: [], s: [], e: [] }
  for (const s of raw.sessions ?? []) {
    const ei = eventIndex.get(s?.courseId)
    const start = rel(s?.start)
    if (ei === undefined || start === null) continue
    const p = placeOf(s.city, s.country, s.lat, s.lon)
    if (p === null) continue
    se.ev.push(ei)
    se.p.push(p)
    se.s.push(start)
    se.e.push(rel(s.end))
  }

  return {
    v: ATLAS_PAYLOAD_VERSION,
    g: dayToIso(base),
    dict: { sp: dSp.list, ty: dTy.list, fo: dFo.list, so: dSo.list, pb: dPb.list, cu: dCu.list, st: dSt.list },
    pl,
    ev,
    se,
  }
}

/* ------------------------------------------------------------------ decode (browser) */

export class AtlasPayloadError extends Error {}

function sameLength(cols: Record<string, unknown[]>, what: string): number {
  const lengths = Object.entries(cols).map(([k, v]) => {
    if (!Array.isArray(v)) throw new AtlasPayloadError(`${what}.${k} is not a list`)
    return v.length
  })
  const n = lengths[0] ?? 0
  if (lengths.some((l) => l !== n)) throw new AtlasPayloadError(`${what} columns differ in length`)
  return n
}

/** Wire format -> map data. `today` decides closing-soon/open/closed for dated calls (visitor's own calendar day). */
export function decodeAtlas(p: AtlasPayload, today: string = localTodayIso()): AtlasData {
  if (!p || p.v !== ATLAS_PAYLOAD_VERSION) throw new AtlasPayloadError('Unknown Atlas data version')
  const base = isoToDay(p.g)
  if (base === null) throw new AtlasPayloadError('Atlas data has no date')
  const date = (d: number | null | undefined) => (d == null ? null : dayToIso(base + d))
  const word = (list: string[], i: number | null | undefined) => (i == null ? null : list[i] ?? null)

  const nPlaces = sameLength(p.pl as unknown as Record<string, unknown[]>, 'pl')
  const places: AtlasPlace[] = []
  for (let i = 0; i < nPlaces; i++) {
    const lat = p.pl.la[i], lon = p.pl.lo[i]
    const ok = typeof lat === 'number' && typeof lon === 'number' && Math.abs(lat) <= 90 && Math.abs(lon) <= 180
    places.push({ idx: i, key: `p${i}`, city: p.pl.c[i], country: p.pl.k[i] ?? null, lat: ok ? lat : null, lon: ok ? lon : null })
  }

  const nEvents = sameLength(p.ev as unknown as Record<string, unknown[]>, 'ev')
  const events: AtlasEvent[] = []
  for (let i = 0; i < nEvents; i++) {
    const fl = p.ev.fl[i] ?? 0
    const open = (fl & FLAG.abstractOpen) !== 0
    const deadline = date(p.ev.ad[i])
    const place = p.ev.p[i]
    events.push({
      idx: i,
      id: p.ev.id[i],
      name: p.ev.n[i],
      specialty: word(p.dict.sp, p.ev.sp[i]),
      type: word(p.dict.ty, p.ev.ty[i]),
      format: word(p.dict.fo, p.ev.fo[i]),
      society: word(p.dict.so, p.ev.so[i]),
      start: date(p.ev.s[i]),
      end: date(p.ev.e[i]),
      place: place != null && place >= 0 && place < nPlaces ? place : null,
      status: statusFromCompact(open, deadline, p.ev.au[i] ?? 0, today),
      abstractOpen: open,
      abstractDeadline: deadline,
      cpd: (fl & FLAG.cpd) !== 0,
      cpdPoints: p.ev.cp[i] ?? null,
      priceBand: word(p.dict.pb, p.ev.pb[i]),
      priceFrom: p.ev.pf[i] ?? null,
      priceCurrency: word(p.dict.cu, p.ev.cu[i]),
      nextEarlyBird: date(p.ev.eb[i]),
      nonClinical: (fl & FLAG.nonClinical) !== 0,
      flagship: (fl & FLAG.flagship) !== 0,
      onDemand: (fl & FLAG.onDemand) !== 0,
      mayBeCancelled: (fl & FLAG.mayBeCancelled) !== 0,
      scheduleType: word(p.dict.st, p.ev.st[i]),
      locationCount: p.ev.lc[i] ?? null,
      sessions: [],
    })
  }

  const nSessions = sameLength(p.se as unknown as Record<string, unknown[]>, 'se')
  const sessions: AtlasSession[] = []
  for (let i = 0; i < nSessions; i++) {
    const ev = p.se.ev[i], place = p.se.p[i], start = date(p.se.s[i])
    if (!events[ev] || place < 0 || place >= nPlaces || !start) continue
    const idx = sessions.length
    sessions.push({ idx, event: ev, place, start, end: date(p.se.e[i]) })
    events[ev].sessions.push(idx)
  }

  return { generated: p.g, places, events, sessions }
}
