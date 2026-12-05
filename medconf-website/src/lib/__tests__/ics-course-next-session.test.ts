// FV1 M2: a course spans its whole published schedule (start = next session, end = last session, up
// to a year). The .ics export and the JSON-LD endDate must describe the NEXT session instead.
import { describe, expect, it } from 'vitest'
import { generateIcs, nextCourseSession } from '../ics'
import type { Conference, CourseSession } from '../types'

const conf = (over: Partial<Conference> = {}) =>
  ({
    id: 9,
    conference_name: 'ALS Provider',
    event_type: 'course',
    start_date: '2099-03-02',
    end_date: '2100-02-10',
    abstract_deadline: null,
    venue_name: null,
    city: null,
    region: null,
    event_format: 'in_person',
    description: null,
    booking_url: null,
    ...over,
  }) as unknown as Conference

const sess = (start: string, end: string | null = null) => ({ start_date: start, end_date: end }) as CourseSession

describe('nextCourseSession', () => {
  it('picks the earliest session starting today or later, regardless of order', () => {
    const s = [sess('2099-06-01'), sess('2099-03-02', '2099-03-03'), sess('2098-01-01')]
    expect(nextCourseSession({ event_type: 'course' }, s, '2099-03-02')?.start_date).toBe('2099-03-02')
    expect(nextCourseSession({ event_type: 'course' }, s, '2099-03-03')?.start_date).toBe('2099-06-01')
  })
  it('is null for non-courses, no sessions, or only past sessions', () => {
    expect(nextCourseSession({ event_type: 'conference' }, [sess('2099-01-01')], '2098-01-01')).toBeNull()
    expect(nextCourseSession({ event_type: 'course' }, [], '2098-01-01')).toBeNull()
    expect(nextCourseSession({ event_type: 'course' }, [sess('2090-01-01')], '2098-01-01')).toBeNull()
  })
})

describe('generateIcs for a course', () => {
  it('exports the next session, not the year-long span (old code: DTEND 2100-02-11)', () => {
    const ics = generateIcs(conf(), [sess('2099-03-02', '2099-03-03'), sess('2100-02-10')])
    expect(ics).toContain('DTSTART;VALUE=DATE:20990302')
    expect(ics).toContain('DTEND;VALUE=DATE:20990304')
    expect(ics).not.toContain('21000211')
  })
  it('falls back to the row dates for a course with no sessions and for non-courses', () => {
    expect(generateIcs(conf())).toContain('DTEND;VALUE=DATE:21000211')
    expect(generateIcs(conf({ event_type: 'conference' }), [sess('2099-03-02')])).toContain('DTEND;VALUE=DATE:21000211')
  })
})
