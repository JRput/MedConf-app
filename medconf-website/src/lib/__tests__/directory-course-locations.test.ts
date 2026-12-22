import { describe, expect, it } from 'vitest'
import { DEFAULT_FILTERS, queryDirectory, regionOrFilter } from '../directory-query'
import { directoryEventFromRow, directoryEventForFilters, eventHref, locationLine, type DirectoryEventRow } from '../directory'

function recordingBuilder(result: { data: unknown; count?: number }, calls: Array<[string, unknown[]]>): unknown {
  const proxy: unknown = new Proxy(
    {},
    {
      get(_t, prop: string) {
        if (prop === 'then') return (resolve: (v: unknown) => void) => resolve({ error: null, count: 0, ...result })
        return (...args: unknown[]) => {
          calls.push([prop, args])
          return proxy
        }
      },
    }
  )
  return proxy
}

const baseRow = (over: Partial<DirectoryEventRow> = {}): DirectoryEventRow =>
  ({
    id: 7, conference_name: 'ILS', specialty: null, event_type: 'course', start_date: null, end_date: null, start_time: null,
    venue_name: null, city: null, region: null, event_format: 'in_person', is_sold_out: false, cpd_accredited: false,
    cpd_points: null, abstract_open: false, abstract_deadline: null, abstract_deadline_note: null, organiser_url: null,
    booking_url: null, source_url: 'u', description: null, is_on_demand: false, on_demand_original_date: null,
    is_flagship: false, created_at: '', updated_at: '', source_id: 29, society: 'Resus Council UK', source_short_name: 'Resus',
    price_from: null, price_currency: null, place_scope: 'uk', ...over,
  }) as DirectoryEventRow

describe('region filter query string', () => {
  it('matches the course region OR an overlap with its session/centre regions', () => {
    expect(regionOrFilter(['Yorkshire and the Humber'])).toBe(
      'region.in.("Yorkshire and the Humber"),location_regions.ov.{"Yorkshire and the Humber"}'
    )
    expect(regionOrFilter(['London', 'Scotland'])).toBe('region.in.("London","Scotland"),location_regions.ov.{"London","Scotland"}')
  })
  it('escapes quotes, backslashes and structural characters', () => {
    expect(regionOrFilter(['A"B', 'C\\D', 'E,F)'])).toBe(
      'region.in.("A\\"B","C\\\\D","E,F)"),location_regions.ov.{"A\\"B","C\\\\D","E,F)"}'
    )
  })
  it('queryDirectory sends that OR condition instead of a plain region IN', async () => {
    const calls: Array<[string, unknown[]]> = []
    const client = { from: () => recordingBuilder({ data: [] }, calls) } as never
    await queryDirectory(client, { ...DEFAULT_FILTERS, region: ['Scotland'], sort: 'newest' })
    expect(calls).toContainEqual(['or', [regionOrFilter(['Scotland'])]])
    expect(calls.find(([m, a]) => m === 'in' && a[0] === 'region')).toBeUndefined()
  })
  it('adds no region condition when no region is selected', async () => {
    const calls: Array<[string, unknown[]]> = []
    const client = { from: () => recordingBuilder({ data: [] }, calls) } as never
    await queryDirectory(client, { ...DEFAULT_FILTERS, sort: 'newest' })
    expect(calls.some(([m, a]) => m === 'or' && String(a[0]).includes('location_regions'))).toBe(false)
  })
})

describe('directory view-model for course hubs', () => {
  it('maps the five new columns', () => {
    const ev = directoryEventFromRow(baseRow({ schedule_type: 'sessions', location_count: 4, location_sample: ['Leeds', 'York', 'Hull'] }))
    expect(ev.scheduleType).toBe('sessions')
    expect(ev.locationCount).toBe(4)
    expect(ev.locationSample).toEqual(['Leeds', 'York', 'Hull'])
  })
  it('old rows without the columns map to null', () => {
    const ev = directoryEventFromRow(baseRow())
    expect(ev.scheduleType).toBeNull()
    expect(ev.locationCount).toBeNull()
  })
  it('card location: "{N} locations" for multi-location, nothing for local centres, city otherwise', () => {
    expect(locationLine({ city: null, region: null, format: 'in_person', scheduleType: 'sessions', locationCount: 12 })).toBe('12 locations')
    expect(locationLine({ city: 'London', region: 'London', format: 'in_person', scheduleType: 'sessions', locationCount: 1 })).toBe('London')
    expect(locationLine({ city: null, region: null, format: 'in_person', scheduleType: 'local_centres', locationCount: 115 })).toBeNull()
    expect(locationLine({ city: 'Leeds', region: 'Yorkshire and the Humber', format: 'in_person' })).toBe('Leeds, Yorkshire and the Humber')
  })
  it('carries the region filter on the link for local-centre and multi-location courses only', () => {
    const lc = baseRow({ schedule_type: 'local_centres', location_count: 115 })
    expect(directoryEventForFilters(lc, ['Yorkshire and the Humber']).href).toBe('/conferences/7?region=Yorkshire%20and%20the%20Humber')
    expect(directoryEventForFilters(lc, ['London', 'Wales']).href).toBe('/conferences/7?region=London&region=Wales')
    expect(directoryEventForFilters(lc, []).href).toBe('/conferences/7')
    const multi = baseRow({ schedule_type: 'sessions', location_count: 9 })
    expect(directoryEventForFilters(multi, ['Scotland']).href).toBe('/conferences/7?region=Scotland')
    const single = baseRow({ schedule_type: 'sessions', location_count: 1 })
    expect(directoryEventForFilters(single, ['Scotland']).href).toBe('/conferences/7')
    expect(directoryEventForFilters(baseRow(), ['Scotland']).href).toBe('/conferences/7')
    expect(eventHref(3)).toBe('/conferences/3')
  })
})

describe('createdAt on the view model', () => {
  it('carries the view row created_at, or null when empty', () => {
    expect(directoryEventFromRow(baseRow({ created_at: '2026-12-18T09:30:00+00:00' })).createdAt).toBe('2026-12-18T09:30:00+00:00')
    expect(directoryEventFromRow(baseRow({ created_at: '' })).createdAt).toBeNull()
  })
})
