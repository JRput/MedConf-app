import { describe, expect, it } from 'vitest'
import { googleCalendarUrl, googleCalendarUrlForEvent } from '@/lib/calendar-links'
import { icsEventTitle } from '@/lib/ics'
import type { DirectoryEvent } from '@/lib/directory'
import type { Conference, CourseSession } from '@/lib/types'

const conf = (over: Partial<Conference> = {}): Conference =>
  ({
    id: 42,
    conference_name: 'Spring Cardiology Update',
    start_date: '2027-03-10',
    end_date: '2027-03-12',
    venue_name: 'ExCeL',
    city: 'London',
    region: null,
    event_format: 'in_person',
    event_type: 'conference',
    abstract_deadline: null,
    ...over,
  }) as unknown as Conference

const parse = (u: string | null) => new URL(u as string)

describe('googleCalendarUrl', () => {
  it('builds the Google template with an exclusive all-day end', () => {
    const u = parse(googleCalendarUrl(conf(), undefined, 'https://x.test'))
    expect(u.origin + u.pathname).toBe('https://calendar.google.com/calendar/render')
    expect(u.searchParams.get('action')).toBe('TEMPLATE')
    expect(u.searchParams.get('text')).toBe('Spring Cardiology Update')
    expect(u.searchParams.get('dates')).toBe('20270310/20270313')
    expect(u.searchParams.get('location')).toBe('ExCeL, London')
    expect(u.searchParams.get('details')).toBe('Event page: https://x.test/conferences/42')
  })

  it('single-day event (no end date, or end = start) ends the next day', () => {
    expect(parse(googleCalendarUrl(conf({ end_date: null }))).searchParams.get('dates')).toBe('20270310/20270311')
    expect(parse(googleCalendarUrl(conf({ end_date: '2027-03-10' }))).searchParams.get('dates')).toBe('20270310/20270311')
  })

  it('rolls the exclusive end over a month and a year', () => {
    expect(parse(googleCalendarUrl(conf({ start_date: '2027-01-30', end_date: '2027-01-31' }))).searchParams.get('dates')).toBe('20270130/20270201')
    expect(parse(googleCalendarUrl(conf({ start_date: '2027-12-30', end_date: '2027-12-31' }))).searchParams.get('dates')).toBe('20271230/20280101')
    expect(parse(googleCalendarUrl(conf({ start_date: '2028-02-28', end_date: '2028-02-29' }))).searchParams.get('dates')).toBe('20280228/20280301')
  })

  it('a course hub uses its next session, like the .ics', () => {
    const future = (d: string, e: string) => ({ start_date: d, end_date: e }) as unknown as CourseSession
    const sessions = [future('2099-05-01', '2099-05-02'), future('2099-03-01', '2099-03-03'), future('2001-01-01', '2001-01-02')]
    const u = parse(googleCalendarUrl(conf({ event_type: 'course', start_date: '2001-01-01', end_date: '2099-12-31' }), sessions))
    expect(u.searchParams.get('dates')).toBe('20990301/20990304')
  })

  it('encodes &, #, accents and spaces so the query stays intact', () => {
    const raw = googleCalendarUrl(conf({ conference_name: 'Ear, Nose & Throat #1 – Café', city: 'Zürich', venue_name: null }))!
    expect(raw).not.toContain('#')
    expect(raw.split('?')[1].split('&').filter((p) => p.startsWith('text=')).length).toBe(1)
    const u = parse(raw)
    expect(u.searchParams.get('text')).toBe('Ear, Nose & Throat #1 – Café')
    expect(u.searchParams.get('location')).toBe('Zürich')
  })

  it('is null without a start date (abstract-deadline-only events stay .ics only)', () => {
    expect(googleCalendarUrl(conf({ start_date: null as unknown as string, abstract_deadline: '2027-01-01' }))).toBeNull()
  })

  it('carries only event facts and the page URL: no user data, no tracking params', () => {
    const u = parse(googleCalendarUrl(conf()))
    expect([...u.searchParams.keys()].sort()).toEqual(['action', 'dates', 'details', 'location', 'text'])
  })
})

describe('googleCalendarUrlForEvent (directory / calendar rows)', () => {
  const ev = (over: Partial<DirectoryEvent> = {}) =>
    ({ id: 9, name: 'R&D # Café Day', href: '/conferences/9', startDate: '2027-12-30', endDate: '2027-12-31', city: 'Leeds', region: null, format: 'in_person', mayBeCancelled: false, ...over }) as unknown as DirectoryEvent

  it('exclusive end across a year rollover, place and event page, no user data', () => {
    const u = new URL(googleCalendarUrlForEvent(ev(), 'https://x.test') as string)
    expect(u.searchParams.get('dates')).toBe('20271230/20280101')
    expect(u.searchParams.get('text')).toBe('R&D # Café Day')
    expect(u.searchParams.get('location')).toBe('Leeds')
    expect(u.searchParams.get('details')).toBe('Event page: https://x.test/conferences/9')
    expect([...u.searchParams.keys()].sort()).toEqual(['action', 'dates', 'details', 'location', 'text'])
  })

  it('single day, online and no start date', () => {
    expect(new URL(googleCalendarUrlForEvent(ev({ endDate: null as unknown as string }), 'https://x.test') as string).searchParams.get('dates')).toBe('20271230/20271231')
    expect(new URL(googleCalendarUrlForEvent(ev({ city: null as unknown as string, format: 'online' }), 'https://x.test') as string).searchParams.get('location')).toBe('Online')
    expect(googleCalendarUrlForEvent(ev({ startDate: null as unknown as string }))).toBeNull()
  })
})

describe('shared title helper', () => {
  it('the Google link and the .ics carry the same title, with the cancel suffix', () => {
    expect(icsEventTitle('Day', false)).toBe('Day')
    expect(icsEventTitle('Day', true)).toBe('Day (may be cancelled)')
    const c = conf({ cancel_notice: 'Cancelled by the organiser' } as Partial<Conference>)
    expect(parse(googleCalendarUrl(c, undefined, 'https://x.test')).searchParams.get('text')).toBe(icsEventTitle(c.conference_name, true))
    expect(parse(googleCalendarUrl(conf(), undefined, 'https://x.test')).searchParams.get('text')).toBe('Spring Cardiology Update')
    expect(parse(googleCalendarUrlForEvent({ ...({} as DirectoryEvent), id: 1, name: 'Day', href: '/conferences/1', startDate: '2027-01-01', endDate: null, mayBeCancelled: true } as unknown as DirectoryEvent, 'https://x.test')).searchParams.get('text')).toBe('Day (may be cancelled)')
  })
})
