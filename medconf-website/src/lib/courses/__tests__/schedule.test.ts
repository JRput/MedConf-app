import { describe, expect, it } from 'vitest'
import {
  centresInRegionLine,
  isMultiLocation,
  multiLocationLine,
  parseRegionParam,
  scheduleNotice,
  undatedLabel,
  type ScheduleInput,
} from '../schedule'

const course = (over: Partial<ScheduleInput> = {}): ScheduleInput => ({
  conference_name: 'Immediate Life Support (ILS)',
  source_id: 29,
  source_url: 'https://www.resus.org.uk/courses/ils',
  booking_url: null,
  start_date: null,
  event_format: 'in_person',
  schedule_type: null,
  ...over,
})

describe('scheduleNotice', () => {
  it('local centres, in person: headline, centre count, CTA to the course page, no centre list', () => {
    const n = scheduleNotice(course({ schedule_type: 'local_centres', location_count: 115 }), false)!
    expect(n.kind).toBe('local_centres')
    expect(n.headline).toBe('In person · Dates set by local course centres · Run at 115 centres across the UK')
    expect(n.cta).toEqual({ label: 'Find a centre near you on the Resus Council site', href: 'https://www.resus.org.uk/courses/ils' })
    expect(n.regionLine).toBeNull()
  })
  it('local centres, hybrid format says Hybrid', () => {
    const n = scheduleNotice(course({ schedule_type: 'local_centres', location_count: 90, event_format: 'hybrid' }), false)!
    expect(n.headline).toBe('Hybrid · Dates set by local course centres · Run at 90 centres across the UK')
  })
  it('local centres without a count or a known format drops those parts instead of inventing them', () => {
    const n = scheduleNotice(course({ schedule_type: 'local_centres', location_count: null, event_format: null }), false)!
    expect(n.headline).toBe('Dates set by local course centres')
  })
  it('local centres uses the booking url when source_url is empty, and has no CTA with neither', () => {
    expect(scheduleNotice(course({ schedule_type: 'local_centres', source_url: '', booking_url: 'https://b' }), false)!.cta!.href).toBe('https://b')
    expect(scheduleNotice(course({ schedule_type: 'local_centres', source_url: '', booking_url: null }), false)!.cta).toBeNull()
  })
  it('names the selected region only when the course has centres there', () => {
    const counts = { 'Yorkshire and the Humber': 9, London: 14 }
    const base = course({ schedule_type: 'local_centres', location_count: 115, location_region_counts: counts })
    expect(scheduleNotice(base, false, ['Yorkshire and the Humber'])!.regionLine).toBe('9 centres in Yorkshire and the Humber')
    expect(scheduleNotice(base, false, ['Wales'])!.regionLine).toBeNull()
    expect(scheduleNotice(base, false, [])!.regionLine).toBeNull()
  })
  it('none_published: the "check back later" line with a link', () => {
    const n = scheduleNotice(course({ schedule_type: 'none_published', conference_name: 'ALS Modular' }), false)!
    expect(n.kind).toBe('none_published')
    expect(n.headline).toBe('No courses currently listed on the Resus Council site — check back later')
    expect(n.cta!.href).toBe('https://www.resus.org.uk/courses/ils')
  })
  it('GIC: invitation only', () => {
    for (const name of ['Generic Instructor Course (GIC)', 'GIC']) {
      const n = scheduleNotice(course({ conference_name: name }), false)!
      expect(n.kind).toBe('invitation_only')
      expect(n.headline).toBe('By invitation after an RCUK provider course')
    }
  })
  it('BLSi and Anaphylaxis: no date line, link to the course page', () => {
    for (const name of ['BLSi: Basic Life Support instructor', 'Anaphylaxis essentials']) {
      const n = scheduleNotice(course({ conference_name: name }), false)!
      expect(n.kind).toBe('no_schedule')
      expect(n.headline).toBeNull()
      expect(n.cta!.href).toBe('https://www.resus.org.uk/courses/ils')
    }
  })
  it('title rules apply only to Resus (source 29) rows with no schedule type, sessions or date', () => {
    expect(scheduleNotice(course({ conference_name: 'GIC', source_id: 5 }), false)).toBeNull()
    expect(scheduleNotice(course({ conference_name: 'GIC' }), true)).toBeNull()
    expect(scheduleNotice(course({ conference_name: 'GIC', start_date: '2027-03-01' }), false)).toBeNull()
    expect(scheduleNotice(course({ conference_name: 'GIC', schedule_type: 'sessions' }), false)).toBeNull()
  })
  it('an ordinary course or event gets no notice', () => {
    expect(scheduleNotice(course({ conference_name: 'ALS: 2 Day Course', schedule_type: 'sessions' }), true)).toBeNull()
    expect(scheduleNotice(course({ conference_name: 'ALS: 2 Day Course' }), true)).toBeNull()
    expect(scheduleNotice(course({ source_id: 1, conference_name: 'Annual Conference' }), false)).toBeNull()
  })
})

describe('centresInRegionLine', () => {
  it('singular, plural and multiple regions', () => {
    expect(centresInRegionLine({ Wales: 1 }, ['Wales'])).toBe('1 centre in Wales')
    expect(centresInRegionLine({ Wales: 4, Scotland: 6 }, ['Wales', 'Scotland'])).toBe('4 centres in Wales, 6 in Scotland')
    expect(centresInRegionLine({ Wales: 4 }, ['Scotland'])).toBeNull()
    expect(centresInRegionLine(null, ['Wales'])).toBeNull()
  })
})

describe('multi-location line', () => {
  it('"{N} locations · e.g. a, b, c +{M} more"', () => {
    expect(multiLocationLine(50, ['Manchester', 'London', 'Leeds'])).toBe('50 locations · e.g. Manchester, London, Leeds +47 more')
  })
  it('no "+0 more" when the sample covers every location', () => {
    expect(multiLocationLine(2, ['Leeds', 'York'])).toBe('2 locations · e.g. Leeds, York')
  })
  it('works with no sample', () => {
    expect(multiLocationLine(6, null)).toBe('6 locations')
  })
  it('isMultiLocation needs sessions schedule type and more than one location', () => {
    expect(isMultiLocation({ schedule_type: 'sessions', location_count: 2 })).toBe(true)
    expect(isMultiLocation({ schedule_type: 'sessions', location_count: 1 })).toBe(false)
    expect(isMultiLocation({ schedule_type: 'local_centres', location_count: 80 })).toBe(false)
    expect(isMultiLocation({ schedule_type: null, location_count: 5 })).toBe(false)
  })
})

describe('small helpers', () => {
  it('undatedLabel', () => {
    expect(undatedLabel('local_centres')).toBe('Local centres')
    expect(undatedLabel('none_published')).toBe('No dates listed')
    expect(undatedLabel('sessions')).toBeNull()
    expect(undatedLabel(null)).toBeNull()
  })
  it('parseRegionParam trims, de-duplicates and accepts repeats', () => {
    expect(parseRegionParam(undefined)).toEqual([])
    expect(parseRegionParam(' London ')).toEqual(['London'])
    expect(parseRegionParam(['London', 'London', 'Wales', ''])).toEqual(['London', 'Wales'])
  })
})
