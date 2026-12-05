import { describe, expect, it } from 'vitest'
import {
  SESSION_FILTER_THRESHOLD,
  SESSION_PAGE_SIZE,
  filterSessions,
  nextSessionInRegion,
  sessionRegions,
  visibleSessions,
} from '../session-filter'

type S = Parameters<typeof filterSessions>[0][number]
const s = (start_date: string, city: string | null, region: string | null, over: Partial<S> = {}): S => ({
  start_date, city, region, venue_name: null, availability_status: 'available', ...over,
})

const list: S[] = [
  s('2027-01-10', 'Leeds', 'Yorkshire and the Humber', { availability_status: 'sold_out' }),
  s('2027-01-12', 'Manchester', 'North West'),
  s('2027-02-01', 'Leeds', 'Yorkshire and the Humber'),
  s('2027-02-05', 'Sheffield', 'Yorkshire and the Humber', { venue_name: 'Northern General' }),
  s('2027-03-01', 'Glasgow', 'Scotland'),
  s('2027-03-02', 'Unknown town', null),
]

describe('session filter', () => {
  it('constants', () => {
    expect(SESSION_FILTER_THRESHOLD).toBe(20)
    expect(SESSION_PAGE_SIZE).toBe(20)
  })
  it('regions are the course own, distinct, sorted, no blanks', () => {
    expect(sessionRegions(list)).toEqual(['North West', 'Scotland', 'Yorkshire and the Humber'])
  })
  it('filters by region', () => {
    expect(filterSessions(list, { region: 'Scotland', town: '' }).map((x) => x.city)).toEqual(['Glasgow'])
    expect(filterSessions(list, { region: null, town: '' })).toHaveLength(6)
  })
  it('filters by town text, case-insensitive, on city or venue', () => {
    expect(filterSessions(list, { region: null, town: 'LEED' })).toHaveLength(2)
    expect(filterSessions(list, { region: null, town: 'northern' }).map((x) => x.city)).toEqual(['Sheffield'])
    expect(filterSessions(list, { region: null, town: '  ' })).toHaveLength(6)
  })
  it('combines region and town', () => {
    expect(filterSessions(list, { region: 'Yorkshire and the Humber', town: 'shef' }).map((x) => x.city)).toEqual(['Sheffield'])
    expect(filterSessions(list, { region: 'Scotland', town: 'leeds' })).toEqual([])
  })
  it('keeps date order', () => {
    const out = filterSessions(list, { region: 'Yorkshire and the Humber', town: '' }).map((x) => x.start_date)
    expect(out).toEqual([...out].sort())
  })
  it('pages: first 20 then 20 more, never past the end', () => {
    const many = Array.from({ length: 45 }, (_, i) => i)
    expect(visibleSessions(many, SESSION_PAGE_SIZE)).toHaveLength(20)
    expect(visibleSessions(many, SESSION_PAGE_SIZE * 2)).toHaveLength(40)
    expect(visibleSessions(many, SESSION_PAGE_SIZE * 3)).toHaveLength(45)
    expect(visibleSessions(many, -5)).toEqual([])
  })
  it('next session in region prefers one that is not sold out', () => {
    const n = nextSessionInRegion(list, 'Yorkshire and the Humber')!
    expect(n.start_date).toBe('2027-02-01')
    expect(n.city).toBe('Leeds')
  })
  it('next session in region falls back to a sold-out one, and is null with no region or no match', () => {
    const only = [s('2027-01-10', 'Cardiff', 'Wales', { availability_status: 'sold_out' })]
    expect(nextSessionInRegion(only, 'Wales')!.city).toBe('Cardiff')
    expect(nextSessionInRegion(list, null)).toBeNull()
    expect(nextSessionInRegion(list, 'Wales')).toBeNull()
  })
})
