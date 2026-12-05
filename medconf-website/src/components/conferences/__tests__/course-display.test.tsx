import { describe, expect, it } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { ScheduleNoticeBlock } from '../ScheduleNoticeBlock'
import { SessionsTable } from '../SessionsTable'
import { DateBlock } from '@/components/domain/DateBlock'
import { scheduleNotice } from '@/lib/courses/schedule'
import type { CourseSession } from '@/lib/types'

const future = (n: number) => new Date(Date.now() + n * 864e5).toISOString().slice(0, 10)
const sess = (i: number, city: string, region: string): CourseSession => ({
  id: `s${i}`, course_id: 1, start_date: future(10 + i), end_date: null, start_time: null, duration_text: null,
  availability_status: 'available', spots_left: null, booking_url: null, venue_name: null, city, region, notes: null,
  created_at: '', updated_at: '',
})

describe('course display markup', () => {
  it('local centres: headline, region line and one button, no list', () => {
    const n = scheduleNotice(
      { conference_name: 'ILS', source_id: 29, source_url: 'https://r/ils', booking_url: null, start_date: null, event_format: 'in_person',
        schedule_type: 'local_centres', location_count: 115, location_region_counts: { 'North East': 6 } },
      false, ['North East']
    )!
    const html = renderToStaticMarkup(<ScheduleNoticeBlock notice={n} />)
    expect(html).toContain('In person · Dates set by local course centres · Run at 115 centres across the UK')
    expect(html).toContain('6 centres in North East')
    expect(html).toContain('Find a centre near you on the Resus Council site')
    expect(html).toContain('href="https://r/ils"')
    expect(html).not.toContain('<li')
  })
  it('directory date slot says Local centres / No dates listed', () => {
    expect(renderToStaticMarkup(<DateBlock startDate={null} scheduleType="local_centres" />)).toContain('aria-label="Local centres"')
    expect(renderToStaticMarkup(<DateBlock startDate={null} scheduleType="none_published" />)).toContain('aria-label="No dates listed"')
    expect(renderToStaticMarkup(<DateBlock startDate={null} />)).toContain('Date to be confirmed')
  })
  it('a long session list shows the controls, 20 rows, a link to the organiser, and pre-selects a valid region', () => {
    const sessions = Array.from({ length: 30 }, (_, i) => sess(i, i % 2 ? 'Leeds' : 'Glasgow', i % 2 ? 'Yorkshire and the Humber' : 'Scotland'))
    const html = renderToStaticMarkup(<SessionsTable sessions={sessions} pricingTiers={[]} parentBookingUrl={null} courseUrl="https://r/als" />)
    expect(html).toContain('All regions')
    expect(html).toContain('Show more (10 more)')
    expect(html).toContain('See every date on the organiser&#x27;s site')
    expect((html.match(/>Book</g) ?? []).length).toBe(0) // no booking url on these fixtures
    const pre = renderToStaticMarkup(<SessionsTable sessions={sessions} pricingTiers={[]} parentBookingUrl={null} courseUrl="https://r/als" initialRegion="Scotland" />)
    expect(pre).toContain('Next session in Scotland:')
    expect(pre).not.toContain('Show more')
  })
  it('a short list shows no controls', () => {
    const html = renderToStaticMarkup(<SessionsTable sessions={[sess(1, 'Leeds', 'Yorkshire and the Humber')]} pricingTiers={[]} parentBookingUrl={null} courseUrl="https://r/als" />)
    expect(html).not.toContain('All regions')
    expect(html).not.toContain('See every date')
  })
})
