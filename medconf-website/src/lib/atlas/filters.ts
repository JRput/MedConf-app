// Atlas filtering (pure). ONE selection feeds every number on the page: the pins, the totals card, the month bars, the
// specialty / country menus, the More filters counts and the panels (ATLAS-B2 §3). Each facet's counts are the same
// selection with only that facet switched off ("counts respect the other filters", like the directory's facets).
//
// The filter state IS the directory's (DirectoryFilters, lib/directory-query.ts) so a URL means the same thing on both
// pages, plus the Atlas's month. How each filter reads an Atlas event (Level-2 decisions, recorded in the B2 report):
//   specialty   canonical parent of the raw specialty (lib/taxonomy/specialties.ts), as the directory
//   format/type/society/price band/CPD/non-clinical/early bird   the same columns as the directory view
//   dates       directory rule: starts on/before `to` and runs to/after `from`
//   abstracts   the site's ONE abstract rule (lib/event/abstract-status.ts via the pin status): open or closing soon,
//               so the switch, the pin colours and the cards always agree
//   country / scope (UK, international)   a PLACE filter: a course is kept at its session towns inside the chosen
//               countries only; online events have no country and drop out while a country or UK/international is set
//   month       an event belongs to every month it touches (start..end); a course with sessions belongs to the months
//               of its sessions, and is pinned only where a session falls in the chosen month
//   search text name, specialty, city, country or society contains the words (the Atlas has no full-text index)
//   region      not carried by the Atlas payload: ignored here and dropped from Atlas URLs (lib/atlas/url.ts)
//
// Counting unit: events ON THE MAP (distinct placed events), except the Online format count, which counts online
// events (they are never on the map). Online and "no place yet" totals are shown separately on the totals card.

import { DEFAULT_FILTERS, type DirectoryFacets, type DirectoryFilters } from '@/lib/directory-query'
import { effectiveDateRange } from '@/lib/directory-filter-spec'
import { earlyBirdSoonWindow } from '@/lib/reminders/labels'
import { canonicalSpecialty } from '@/lib/taxonomy/specialties'
import type { AtlasData, AtlasEvent, AtlasPlace, AtlasSession } from '@/lib/atlas/data'
import { isOnline, placementsOf, type PlacedItem, type Placements } from '@/lib/atlas/group'

/** The directory's default view (non-clinical events hidden until asked for, directory `?nonclinical=1`). */
export function atlasDefaultInclude(e: AtlasEvent): boolean {
  return !e.nonClinical
}

export const UK = 'United Kingdom'

export interface AtlasFilterState {
  filters: DirectoryFilters
  /** 'YYYY-MM' or null (all dates) */
  month: string | null
}

export const DEFAULT_ATLAS_STATE: AtlasFilterState = { filters: { ...DEFAULT_FILTERS }, month: null }

export type Facet =
  | 'q'
  | 'date'
  | 'format'
  | 'type'
  | 'specialty'
  | 'scope'
  | 'country'
  | 'nonClinical'
  | 'price'
  | 'society'
  | 'cpd'
  | 'abstracts'
  | 'earlyBird'
  | 'month'

/* ------------------------------------------------------------------ months */

export interface AtlasMonth {
  /** 'YYYY-MM' */
  key: string
  from: string
  to: string
  /** 'Dec' */
  short: string
  /** 'December 2026' */
  long: string
  /** "'26" on the first month and on each January, else '' */
  year: string
}

const MONTH_SHORT = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
const MONTH_LONG = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
const pad = (n: number) => String(n).padStart(2, '0')

/** The current month and the 11 after it (visitor's own calendar). */
export function rollingMonths(today: string): AtlasMonth[] {
  const y0 = Number(today.slice(0, 4)), m0 = Number(today.slice(5, 7)) - 1
  return Array.from({ length: 12 }, (_, i) => {
    const y = y0 + Math.floor((m0 + i) / 12), m = (m0 + i) % 12
    const last = new Date(Date.UTC(y, m + 1, 0)).getUTCDate()
    return {
      key: `${y}-${pad(m + 1)}`,
      from: `${y}-${pad(m + 1)}-01`,
      to: `${y}-${pad(m + 1)}-${pad(last)}`,
      short: MONTH_SHORT[m],
      long: `${MONTH_LONG[m]} ${y}`,
      year: i === 0 || m === 0 ? `\u2019${String(y).slice(2)}` : '',
    }
  })
}

export function monthRange(key: string): { from: string; to: string } | null {
  const m = /^(\d{4})-(\d{2})$/.exec(key)
  if (!m) return null
  const y = Number(m[1]), mo = Number(m[2])
  if (mo < 1 || mo > 12) return null
  const last = new Date(Date.UTC(y, mo, 0)).getUTCDate()
  return { from: `${m[1]}-${m[2]}-01`, to: `${m[1]}-${m[2]}-${pad(last)}` }
}

/** A span [start, end ?? start] touches [from, to]. No start = touches no month. */
export function spanTouches(start: string | null, end: string | null, from: string, to: string): boolean {
  if (!start) return false
  const e = end && end >= start ? end : start
  return start <= to && e >= from
}

/* ------------------------------------------------------------------ selection */

export interface AtlasSelection {
  placed: PlacedItem[]
  /** event indices */
  online: number[]
  unplaced: number[]
}

interface Ctx {
  data: AtlasData
  f: DirectoryFilters
  month: { from: string; to: string } | null
  date: { from: string | null; to: string | null }
  early: { from: string; to: string }
  q: string[]
  specialty: Set<string>
  countries: Set<string>
  parents: string[]
}

const parentCache = new WeakMap<AtlasData, string[]>()

/** Canonical specialty parent per event, computed once per data set. */
export function specialtyParents(data: AtlasData): string[] {
  let p = parentCache.get(data)
  if (!p) {
    p = data.events.map((e) => canonicalSpecialty(e.specialty).parent)
    parentCache.set(data, p)
  }
  return p
}

function makeCtx(data: AtlasData, state: AtlasFilterState, today: string): Ctx {
  const f = state.filters
  const todayDate = new Date(`${today}T12:00:00`)
  return {
    data,
    f,
    month: state.month ? monthRange(state.month) : null,
    date: effectiveDateRange(f, todayDate),
    early: earlyBirdSoonWindow(new Date(`${today}T00:00:00Z`)),
    q: f.q.trim().toLowerCase().split(/\s+/).filter(Boolean),
    specialty: new Set(f.specialty),
    countries: new Set(f.countryName),
    parents: specialtyParents(data),
  }
}

function textOf(data: AtlasData, e: AtlasEvent): string {
  const place = e.place !== null ? data.places[e.place] : null
  return [e.name, e.specialty, place?.city, place?.country, e.society].filter(Boolean).join(' \u0001 ').toLowerCase()
}

/** Every event-level filter (everything except place and month). */
function eventPasses(c: Ctx, e: AtlasEvent, ex: ReadonlySet<Facet>): boolean {
  const f = c.f
  if (!ex.has('nonClinical') && !f.nonClinical && e.nonClinical) return false
  if (!ex.has('format') && f.format.length && !(e.format && (f.format as string[]).includes(e.format))) return false
  if (!ex.has('type') && f.type.length && !(e.type && (f.type as string[]).includes(e.type))) return false
  if (!ex.has('specialty') && c.specialty.size && !c.specialty.has(c.parents[e.idx])) return false
  if (!ex.has('price') && f.price !== 'any' && e.priceBand !== f.price) return false
  if (!ex.has('society') && f.society.length && !(e.society && f.society.includes(e.society))) return false
  if (!ex.has('cpd') && f.cpd && !e.cpd) return false
  if (!ex.has('abstracts') && f.abstractsOpen && e.status !== 'open' && e.status !== 'closing') return false
  if (!ex.has('earlyBird') && f.earlyBirdSoon) {
    const d = e.nextEarlyBird
    if (!d || d < c.early.from || d > c.early.to) return false
  }
  if (!ex.has('date') && (c.date.from || c.date.to)) {
    if (!e.start) return false
    if (c.date.to && e.start > c.date.to) return false
    if (c.date.from && !(e.end ? e.end >= c.date.from : e.start >= c.date.from)) return false
  }
  if (!ex.has('q') && c.q.length) {
    const t = textOf(c.data, e)
    if (!c.q.every((w) => t.includes(w))) return false
  }
  return true
}

/** The place filters (countries, UK / international). `country` may be null (place without a country). */
function countryPasses(c: Ctx, country: string | null, ex: ReadonlySet<Facet>): boolean {
  if (!ex.has('country') && c.countries.size && !(country && c.countries.has(country))) return false
  if (!ex.has('scope') && c.f.scope) {
    if (c.f.scope === 'online') return false
    if (c.f.scope === 'uk' && country !== UK) return false
    if (c.f.scope === 'international' && (!country || country === UK)) return false
  }
  return true
}

const placed = (p: AtlasPlace | undefined): p is AtlasPlace & { lat: number; lon: number } => !!p && p.lat !== null && p.lon !== null

function sessionInMonth(c: Ctx, s: AtlasSession, ex: ReadonlySet<Facet>): boolean {
  if (ex.has('month') || !c.month) return true
  return spanTouches(s.start, s.end, c.month.from, c.month.to)
}

function eventInMonth(c: Ctx, e: AtlasEvent, ex: ReadonlySet<Facet>): boolean {
  if (ex.has('month') || !c.month) return true
  return spanTouches(e.start, e.end, c.month.from, c.month.to)
}

/** The selection for this filter state with the facets in `except` switched off. */
export function selectAtlas(data: AtlasData, state: AtlasFilterState, today: string, except: Iterable<Facet> = []): AtlasSelection {
  const ex = new Set(except)
  const c = makeCtx(data, state, today)
  const out: AtlasSelection = { placed: [], online: [], unplaced: [] }

  for (const e of data.events) {
    if (!eventPasses(c, e, ex)) continue

    if (isOnline(e)) {
      // An online event has no place: it is dropped while a country or UK / international is chosen.
      const placeFilter = (!ex.has('country') && c.countries.size) || (!ex.has('scope') && c.f.scope && c.f.scope !== 'online')
      if (!placeFilter && eventInMonth(c, e, ex)) out.online.push(e.idx)
      continue
    }
    if (!ex.has('scope') && c.f.scope === 'online') continue

    // Courses with placed sessions: pinned at each session town (in the month, in the countries).
    const sessionPlaces = new Set<number>()
    let hasPlacedSessions = false
    for (const si of e.sessions) {
      const s = data.sessions[si]
      const p = s ? data.places[s.place] : undefined
      if (!s || !placed(p)) continue
      hasPlacedSessions = true
      if (sessionInMonth(c, s, ex) && countryPasses(c, p.country, ex)) sessionPlaces.add(s.place)
    }
    if (hasPlacedSessions) {
      if (sessionPlaces.size) out.placed.push({ event: e.idx, places: [...sessionPlaces] })
      continue
    }

    if (!eventInMonth(c, e, ex)) continue
    const own = e.place !== null ? data.places[e.place] : undefined
    if (!countryPasses(c, own?.country ?? null, ex)) continue
    if (placed(own)) out.placed.push({ event: e.idx, places: [own.idx] })
    else out.unplaced.push(e.idx)
  }
  return out
}

export interface AtlasView {
  selection: AtlasSelection
  placements: Placements
}

export function atlasView(data: AtlasData, state: AtlasFilterState, today: string): AtlasView {
  const selection = selectAtlas(data, state, today)
  return { selection, placements: placementsOf(data, selection.placed, selection.online.length, selection.unplaced.length) }
}

/* ------------------------------------------------------------------ facet counts */

export interface AtlasFacets {
  /** canonical specialty parent slug -> events on the map */
  specialty: Record<string, number>
  /** events on the map under every filter but specialty */
  specialtyAll: number
  /** every country with events on the map, largest first (UK included) */
  countries: [string, number][]
  countriesAll: number
  /** one count per rolling month (same order as rollingMonths), plus the "All" count */
  months: number[]
  monthsAll: number
  /** the shape the directory's FilterControls reads */
  directory: DirectoryFacets
}

function bump(r: Record<string, number>, k: string | null | undefined, n = 1) {
  if (!k) return
  r[k] = (r[k] ?? 0) + n
}

export function atlasFacets(data: AtlasData, state: AtlasFilterState, today: string, months: readonly AtlasMonth[] = rollingMonths(today)): AtlasFacets {
  const ev = (i: number) => data.events[i]
  const run = (...ex: Facet[]) => selectAtlas(data, state, today, ex)
  const parents = specialtyParents(data)

  const sp = run('specialty')
  const specialty: Record<string, number> = {}
  for (const p of sp.placed) bump(specialty, parents[p.event])

  const ct = run('country')
  const countryCounts: Record<string, number> = {}
  for (const p of ct.placed) {
    const seen = new Set<string>()
    for (const pi of p.places) {
      const k = data.places[pi].country
      if (k && !seen.has(k)) {
        seen.add(k)
        bump(countryCounts, k)
      }
    }
  }
  const countries = Object.entries(countryCounts).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))

  // Months: a course counts in the months of its sessions; anything else in every month its dates touch.
  const mo = run('month')
  const counts = months.map(() => 0)
  for (const p of mo.placed) {
    const e = ev(p.event)
    const spans: [string | null, string | null][] = e.sessions.length
      ? e.sessions.map((si) => data.sessions[si]).filter((s) => s && p.places.includes(s.place)).map((s) => [s.start, s.end])
      : [[e.start, e.end]]
    if (!spans.length) spans.push([e.start, e.end])
    months.forEach((m, i) => {
      if (spans.some(([a, b]) => spanTouches(a, b, m.from, m.to))) counts[i]++
    })
  }

  const fo = run('format')
  const format: Record<string, number> = {}
  for (const p of fo.placed) bump(format, ev(p.event).format)
  if (fo.online.length) format.online = fo.online.length

  const ty = run('type')
  const type: Record<string, number> = {}
  for (const p of ty.placed) bump(type, ev(p.event).type)

  const so = run('society')
  const society: Record<string, number> = {}
  for (const p of so.placed) bump(society, ev(p.event).society)

  const pr = run('price')
  const band: Record<string, number> = {}
  for (const p of pr.placed) bump(band, ev(p.event).priceBand ?? 'unknown')

  const sc = run('scope')
  const scope: Record<string, number> = {}
  for (const p of sc.placed) {
    const ks = new Set(p.places.map((pi) => (data.places[pi].country === UK ? 'uk' : data.places[pi].country ? 'international' : 'unknown')))
    for (const k of ks) bump(scope, k)
  }
  if (sc.online.length) scope.online = sc.online.length

  const nc = run('nonClinical')
  const nonClinical = nc.placed.filter((p) => ev(p.event).nonClinical).length

  const eb = run('earlyBird')
  const ew = earlyBirdSoonWindow(new Date(`${today}T00:00:00Z`))
  const earlyBirdSoon = eb.placed.filter((p) => {
    const d = ev(p.event).nextEarlyBird
    return !!d && d >= ew.from && d <= ew.to
  }).length

  const countryName = Object.fromEntries(countries.filter(([k]) => k !== UK))

  return {
    specialty,
    specialtyAll: sp.placed.length,
    countries,
    countriesAll: ct.placed.length,
    months: counts,
    monthsAll: mo.placed.length,
    directory: {
      format,
      type,
      region: {},
      society,
      cpd: {},
      scope,
      countryName,
      band,
      nonClinical,
      earlyBirdSoon,
      societiesLive: null,
      specialty,
    },
  }
}

/* ------------------------------------------------------------------ small helpers for the UI */

/** Filters shown on the top bar (specialty, country, abstracts, search) are not counted on the More filters badge. */
export function drawerFilterCount(f: DirectoryFilters): number {
  let n = 0
  if (f.datePreset || f.dateFrom || f.dateTo) n++
  if (f.format.length) n++
  if (f.type.length) n++
  if (f.scope) n++
  if (f.price !== 'any') n++
  if (f.society.length) n++
  if (f.cpd) n++
  if (f.earlyBirdSoon) n++
  if (f.nonClinical) n++
  return n
}

/** Back to the directory's defaults, keeping nothing. */
export function clearedState(): AtlasFilterState {
  return { filters: { ...DEFAULT_FILTERS }, month: null }
}
