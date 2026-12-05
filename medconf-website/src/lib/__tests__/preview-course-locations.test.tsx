import { describe, expect, it } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { toEventPreview } from '../preview'
import { publicEventFields } from '../event-public'
import { teaserRowMeta, teaserScheduleNotice } from '../courses/schedule'
import { EventTeaser } from '@/components/event/EventTeaser'
import type { Conference } from '../types'

const base = {
  id: 1542,
  conference_name: 'Immediate Life Support (ILS)',
  specialty: 'Emergency Medicine',
  event_type: 'course',
  event_format: 'in_person',
  is_flagship: false,
  is_on_demand: false,
  start_date: null,
  end_date: null,
  city: null,
  region: null,
  society: 'Resus Council UK',
  description_excerpt: null,
}

describe('toEventPreview course-location keys', () => {
  it('passes schedule_type and count, drops centre towns for local_centres', () => {
    const out = toEventPreview({ ...base, schedule_type: 'local_centres', location_count: 119, location_sample: ['Leeds'], location_regions: ['X'] })
    expect(out.schedule_type).toBe('local_centres')
    expect(out.location_count).toBe(119)
    expect(out.location_sample).toBeNull()
    expect(JSON.stringify(out)).not.toContain('location_regions')
  })
  it('keeps at most three sample towns for sessions and rejects unknown types', () => {
    expect(toEventPreview({ ...base, schedule_type: 'sessions', location_count: 18, location_sample: ['A', 'B', 'C', 'D'] }).location_sample).toEqual(['A', 'B', 'C'])
    expect(toEventPreview({ ...base, schedule_type: 'bogus' }).schedule_type).toBeNull()
    expect(toEventPreview(base).location_count).toBeNull()
  })
  it('publicEventFields (signed-in fallback) never carries sample for local_centres', () => {
    const row = { ...base, schedule_type: 'local_centres', location_sample: ['Leeds'], location_count: 5, description: null } as unknown as Conference
    expect(publicEventFields(row, 'Resus Council UK').location_sample).toBeNull()
  })
})

describe('teaser rendering', () => {
  const html = (o: object) => renderToStaticMarkup(<EventTeaser event={{ ...(toEventPreview({ ...base, ...o })) }} />)
  it('local centres: notice, no Date TBC, no button', () => {
    const h = html({ schedule_type: 'local_centres', location_count: 119 })
    expect(h).toContain('In person · Dates set by local course centres · Run at 119 centres across the UK')
    expect(h).not.toContain('TBC')
    expect(h).not.toContain('Find a centre')
  })
  it('none published', () => {
    expect(html({ schedule_type: 'none_published' })).toContain('No courses currently listed')
  })
  it('GIC by invitation keys off the Resus society', () => {
    expect(teaserScheduleNotice({ ...base, conference_name: 'Generic Instructor Course (GIC)', event_format: 'in_person' } as never)?.headline).toContain('By invitation')
    expect(teaserScheduleNotice({ ...base, conference_name: 'Generic Instructor Course (GIC)', society: 'RCP', event_format: 'in_person' } as never)).toBeNull()
  })
  it('multi-location sessions course', () => {
    const h = html({ schedule_type: 'sessions', location_count: 18, location_sample: ['Leeds', 'York'], start_date: '2027-01-10' })
    expect(h).toContain('18 locations')
    expect(h).toContain('e.g. Leeds, York')
  })
  it('ordinary event unchanged', () => {
    expect(html({ start_date: '2027-01-10', city: 'Leeds' })).toContain('Leeds')
  })
})

describe('teaserRowMeta', () => {
  it('labels undated courses and appends locations', () => {
    expect(teaserRowMeta('', { schedule_type: 'local_centres' })).toBe('Local centres')
    expect(teaserRowMeta('', { schedule_type: 'none_published' })).toBe('No dates listed')
    expect(teaserRowMeta('10 Jan 2027', { schedule_type: 'sessions', location_count: 18 })).toBe('10 Jan 2027 · 18 locations')
    expect(teaserRowMeta('10 Jan 2027', {})).toBe('10 Jan 2027')
    expect(teaserRowMeta('10 Jan 2027', { schedule_type: 'sessions', location_count: 1 })).toBe('10 Jan 2027')
  })
})
