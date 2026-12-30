import { describe, it, expect } from 'vitest'
import { eventMetadata, eventTitle, type EventMetaFields } from '@/lib/event-metadata'
import { SITE_NAME, SITE_URL } from '@/lib/site'

const base: EventMetaFields = {
  id: 1755, conference_name: 'Scottish Orthodontic Conference', description: null, start_date: '2027-03-05', end_date: '2027-03-05',
  event_format: 'in_person', city: 'Glasgow', region: 'Scotland', is_on_demand: false, schedule_type: null,
}

describe('eventTitle', () => {
  it('adds the date and the city', () => expect(eventTitle(base)).toBe('Scottish Orthodontic Conference, 5 Mar 2027, Glasgow'))
  it('says Online for an online event', () => expect(eventTitle({ ...base, event_format: 'online' })).toBe('Scottish Orthodontic Conference, 5 Mar 2027, Online'))
  it('does not repeat a city that is in the name', () =>
    expect(eventTitle({ ...base, conference_name: 'Update in medicine - Glasgow 2027' })).toBe('Update in medicine - Glasgow 2027, 5 Mar 2027'))
  it('leaves out what is unknown', () => {
    expect(eventTitle({ ...base, start_date: null, end_date: null })).toBe('Scottish Orthodontic Conference, Glasgow')
    expect(eventTitle({ ...base, city: null })).toBe('Scottish Orthodontic Conference, 5 Mar 2027')
  })
  it('gives no date where one would mislead: on demand, several dates or places, a long run', () => {
    expect(eventTitle({ ...base, is_on_demand: true })).toBe(base.conference_name)
    for (const schedule_type of ['sessions', 'local_centres', 'none_published'] as const) expect(eventTitle({ ...base, schedule_type })).toBe(base.conference_name)
    expect(eventTitle({ ...base, end_date: '2027-12-01' })).toBe('Scottish Orthodontic Conference, Glasgow')
  })
})

describe('eventMetadata', () => {
  it('says abstract deadline while one is ahead, and not once it has passed', () => {
    const title = (abstract_deadline: string) => eventMetadata({ ...base, abstract_deadline }, '2026-12-30').title
    expect(title('2026-12-30')).toBe(`Scottish Orthodontic Conference, 5 Mar 2027, Glasgow: abstract deadline — ${SITE_NAME}`)
    expect(title('2026-12-29')).not.toContain('abstract')
  })
  it('asks search engines to skip a page with nothing on it yet, and only that', () => {
    const robots = (over: Partial<EventMetaFields>) => eventMetadata({ ...base, ...over }).robots
    expect(robots({ city: null })).toEqual({ index: false, follow: true })
    expect(robots({ start_date: null })).toEqual({ index: false, follow: true })
    expect(robots({})).toBeUndefined()
    expect(robots({ city: null, event_format: 'online' })).toBeUndefined()
    expect(robots({ city: null, description: 'About' })).toBeUndefined()
    expect(robots({ city: null, abstract_opens_text: 'soon' })).toBeUndefined()
  })
  it('names the main address, whichever address served the page', () => {
    const m = eventMetadata(base)
    expect(m.alternates?.canonical).toBe(`${SITE_URL}/conferences/1755`)
    expect(m.title).toBe(`Scottish Orthodontic Conference, 5 Mar 2027, Glasgow — ${SITE_NAME}`)
    expect(m.description).toBe('Scottish Orthodontic Conference · 5 Mar 2027 · Glasgow, Scotland')
  })
})
