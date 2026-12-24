// ATLAS-B2 §7: a copied link restores the same view; the Near me point is never in it.
import { describe, expect, it } from 'vitest'
import { DEFAULT_FILTERS } from '@/lib/directory-query'
import { parseDirectoryUrl } from '@/lib/directory-url'
import { ATLAS_PARAMS, directoryHref, formatCamera, monthDateFilters, monthInWindow, parseAtlasUrl, parseCamera, serializeAtlasUrl, type AtlasUrlState } from '@/lib/atlas/url'
import { atlasHrefFor } from '@/components/directory/atlas-link'
import { CLEAN_GUARD, guardEnterNear, urlForWrite } from '@/lib/atlas/camera-guard'

const full: AtlasUrlState = {
  filters: {
    ...DEFAULT_FILTERS,
    q: 'heart failure',
    specialty: ['cardiology', 'oncology'],
    countryName: ['United Kingdom', 'France'],
    abstractsOpen: true,
    type: ['conference'],
    format: ['hybrid'],
    price: '100-300',
    society: ['ESC'],
    cpd: true,
    nonClinical: true,
    earlyBirdSoon: true,
    scope: 'international',
    datePreset: 'next-3-months',
    sort: 'relevance',
  },
  month: '2027-03',
  city: { city: 'London', country: 'United Kingdom' },
  event: 4821,
  camera: { lng: -0.13, lat: 51.51, zoom: 6.5 },
}

describe('Atlas URL', () => {
  it('round-trips filters, month, city, event and camera', () => {
    const qs = serializeAtlasUrl(full).toString()
    const back = parseAtlasUrl(qs)
    expect(back.filters).toEqual(full.filters)
    expect(back.month).toBe('2027-03')
    expect(back.city).toEqual({ city: 'London', country: 'United Kingdom' })
    expect(back.event).toBe(4821)
    expect(back.camera).toEqual({ lng: -0.13, lat: 51.51, zoom: 6.5 })
    // serialising again gives the same link
    expect(serializeAtlasUrl(back).toString()).toBe(qs)
  })

  it('speaks the directory\'s filter language, so /conferences reads the same link the same way', () => {
    const qs = serializeAtlasUrl(full).toString()
    const asDirectory = parseDirectoryUrl(qs)
    expect(asDirectory.specialty).toEqual(full.filters.specialty)
    expect(asDirectory.countryName).toEqual(full.filters.countryName)
    expect(asDirectory.abstractsOpen).toBe(true)
    expect(asDirectory.q).toBe('heart failure')
  })

  it('a default view is an empty query string; list-only parameters are dropped; a region rides along untouched (F-A8 M2)', () => {
    expect(serializeAtlasUrl({ filters: DEFAULT_FILTERS, month: null, city: null, event: null, camera: null }).toString()).toBe('')
    const p = parseAtlasUrl('page=4&pageSize=90&sort=price&region=Wales&specialty=oncology')
    expect(p.filters.page).toBe(1)
    expect(p.filters.pageSize).toBe(DEFAULT_FILTERS.pageSize)
    expect(p.filters.sort).toBe('date')
    expect(p.filters.region).toEqual(['Wales'])
    expect(serializeAtlasUrl(p).toString()).toBe('specialty=oncology&region=Wales')
  })

  it('rejects bad values', () => {
    const p = parseAtlasUrl('month=2027-13&event=abc&at=1,2&city=')
    expect(p.month).toBeNull()
    expect(p.event).toBeNull()
    expect(p.camera).toBeNull()
    expect(p.city).toBeNull()
    expect(parseCamera('10,95,3')).toBeNull()
    expect(parseCamera('10,40,30')).toBeNull()
    expect(parseCamera('370,40,3')).toEqual({ lng: 10, lat: 40, zoom: 3 })
    // an event is only meaningful inside a city
    expect(parseAtlasUrl('event=12').event).toBeNull()
  })

  it('a city without a country, and a city name with a hyphen, survive', () => {
    expect(parseAtlasUrl('city=East+Malling').city).toEqual({ city: 'East Malling', country: null })
    expect(parseAtlasUrl(serializeAtlasUrl({ ...full, city: { city: 'Stoke-on-Trent', country: 'United Kingdom' } })).city).toEqual({ city: 'Stoke-on-Trent', country: 'United Kingdom' })
  })

  it('rounds the camera to what the zoom can show', () => {
    expect(formatCamera({ lng: -22.123456, lat: 33.98765, zoom: 1.4321 })).toBe('-22.1,34,1.43')
    expect(formatCamera({ lng: -0.127812, lat: 51.507412, zoom: 6.04 })).toBe('-0.13,51.51,6.04')
    expect(formatCamera({ lng: -0.127812, lat: 51.507412, zoom: 11 })).toBe('-0.128,51.507,11')
  })

  it('never carries a location: only directory filters and the four Atlas parameters exist', () => {
    const keys = [...serializeAtlasUrl(full).keys()]
    const allowed = new Set([...ATLAS_PARAMS, 'q', 'datePreset', 'dateFrom', 'dateTo', 'format', 'type', 'specialty', 'region', 'scope', 'countries', 'nonclinical', 'price', 'society', 'cpd', 'abstractsOpen', 'earlybird', 'sort'])
    for (const k of keys) expect(allowed.has(k)).toBe(true)
    // the state type has no field for a Near me point: a stray one passed in is ignored
    const withNear = { ...full, near: { lat: 51.4, lon: -0.2 }, nearLat: 51.4 } as AtlasUrlState
    const qs = serializeAtlasUrl(withNear).toString()
    expect(qs).toBe(serializeAtlasUrl(full).toString())
    expect(qs).not.toMatch(/51\.4\b|near|(^|&)(lat|lon|lng)=/i)
  })

  it('while Near me is on the camera (centred on the visitor) is left out of the URL', () => {
    const cam = { lng: -0.13, lat: 51.51, zoom: 7.6 }
    const on = serializeAtlasUrl(urlForWrite({ ...full, camera: null }, cam, guardEnterNear(CLEAN_GUARD))).toString()
    expect(new URLSearchParams(on).has('at')).toBe(false)
    expect(on).not.toMatch(/51\.51|-0\.13/)
    expect(serializeAtlasUrl(urlForWrite({ ...full, camera: null }, cam, CLEAN_GUARD)).get('at')).toBe('-0.13,51.51,7.6')
  })

  it('links back to the directory with the same filters', () => {
    expect(directoryHref(DEFAULT_FILTERS)).toBe('/conferences')
    expect(directoryHref({ ...DEFAULT_FILTERS, specialty: ['oncology'] }, { format: ['online'] })).toBe('/conferences?format=online&specialty=oncology')
  })
})

describe('the Map round trip keeps a directory region (F-A8 M2)', () => {
  it('directory → Map → "← Directory": the region is carried untouched and comes back', () => {
    const dir = { ...DEFAULT_FILTERS, region: ['London', 'Wales'], specialty: ['oncology'] }
    const toMap = atlasHrefFor(dir)
    expect(toMap).toBe('/atlas?specialty=oncology&region=London%2CWales')
    const atlas = parseAtlasUrl(toMap.split('?')[1])
    expect(atlas.filters.region).toEqual(['London', 'Wales'])
    // the Atlas rewrites its own address with it…
    expect(serializeAtlasUrl({ ...atlas }).get('region')).toBe('London,Wales')
    // …and every way back to the directory carries it
    const back = directoryHref(atlas.filters, {}, null)
    expect(parseDirectoryUrl(back.split('?')[1]).region).toEqual(['London', 'Wales'])
    expect(parseDirectoryUrl(directoryHref(atlas.filters, { format: ['online'] }, '2027-03').split('?')[1]).region).toEqual(['London', 'Wales'])
  })
})

describe('directory links count what the map counts: the Atlas month becomes the list\'s dates (F-A8 M3)', () => {
  const today = new Date('2026-12-23T12:00:00')
  const q = (href: string) => new URLSearchParams(href.split('?')[1] ?? '')

  it('a month alone → its first and last day', () => {
    const href = directoryHref(DEFAULT_FILTERS, {}, '2027-03', today)
    expect(q(href).get('dateFrom')).toBe('2027-03-01')
    expect(q(href).get('dateTo')).toBe('2027-03-31')
    expect(directoryHref(DEFAULT_FILTERS, {}, '2028-02', today)).toContain('dateTo=2028-02-29')
  })

  it('"+N online →" keeps the month too', () => {
    const p = q(directoryHref({ ...DEFAULT_FILTERS, specialty: ['oncology'] }, { format: ['online'] }, '2027-03', today))
    expect(p.get('format')).toBe('online')
    expect(p.get('dateFrom')).toBe('2027-03-01')
    expect(p.get('dateTo')).toBe('2027-03-31')
  })

  it('intersected with a date range already set (dates or a preset)', () => {
    expect(monthDateFilters({ ...DEFAULT_FILTERS, dateFrom: '2027-03-10', dateTo: null }, '2027-03', today)).toEqual({ datePreset: null, dateFrom: '2027-03-10', dateTo: '2027-03-31' })
    expect(monthDateFilters({ ...DEFAULT_FILTERS, dateFrom: '2027-01-01', dateTo: '2027-03-15' }, '2027-03', today)).toEqual({ datePreset: null, dateFrom: '2027-03-01', dateTo: '2027-03-15' })
    // "this month" (from today) ∩ December 2026 = today..31 Dec, written as dates, not the preset
    const preset = monthDateFilters({ ...DEFAULT_FILTERS, datePreset: 'this-month' }, '2026-12', today)
    expect(preset.datePreset).toBeNull()
    expect(preset.dateTo).toBe('2026-12-31')
    expect(preset.dateFrom! >= '2026-12-22' && preset.dateFrom! <= '2026-12-23').toBe(true)
    // no overlap: stays empty (from after to), as the map shows nothing
    const none = monthDateFilters({ ...DEFAULT_FILTERS, dateFrom: '2027-05-01', dateTo: '2027-05-31' }, '2027-03', today)
    expect(none.dateFrom! > none.dateTo!).toBe(true)
  })

  it('no month → the filters\' own dates, unchanged', () => {
    expect(directoryHref({ ...DEFAULT_FILTERS, datePreset: 'next-3-months' }, {}, null, today)).toBe('/conferences?datePreset=next-3-months')
    expect(directoryHref(DEFAULT_FILTERS, {}, null, today)).toBe('/conferences')
  })
})

describe('a shared month outside the 12-month timeline is dropped (F-A8 L4)', () => {
  it('keeps the current month and the 11 after it, nothing else', () => {
    expect(monthInWindow('2026-12', '2026-12-23')).toBe('2026-12')
    expect(monthInWindow('2027-11', '2026-12-23')).toBe('2027-11')
    expect(monthInWindow('2027-12', '2026-12-23')).toBeNull()
    expect(monthInWindow('2026-11', '2026-12-23')).toBeNull()
    expect(monthInWindow('2026-12', '2027-01-02')).toBeNull()
    expect(monthInWindow(null, '2026-12-23')).toBeNull()
    expect(monthInWindow('2027-13', '2026-12-23')).toBeNull()
  })

  it('AtlasApp applies it when the link is read', async () => {
    const { readFileSync } = await import('node:fs')
    const { join } = await import('node:path')
    const app = readFileSync(join(__dirname, '..', '..', '..', 'components', 'atlas', 'AtlasApp.tsx'), 'utf8')
    expect(app).toContain('month: monthInWindow(initial.month, today)')
  })
})
