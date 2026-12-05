// FV1 M2: JSON-LD endDate of a course is its next session's end.
import { describe, expect, it } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { EventJsonLd } from '@/components/event/EventJsonLd'
import type { CourseSession } from '../types'

const base = {
  conference_name: 'ALS Provider',
  description: null,
  start_date: '2099-03-02',
  end_date: '2100-02-10',
  event_format: 'in_person' as const,
  is_sold_out: false,
  city: null,
  region: null,
}
const ld = (html: string) => JSON.parse(html.replace(/^<script[^>]*>/, '').replace(/<\/script>$/, '').replace(/&quot;/g, '"'))
const sessions = [
  { start_date: '2099-03-02', end_date: '2099-03-03' },
  { start_date: '2100-02-10', end_date: null },
] as CourseSession[]

describe('EventJsonLd course endDate', () => {
  it('uses the next session end for a course (old code: 2100-02-10)', () => {
    const j = ld(renderToStaticMarkup(<EventJsonLd conference={{ ...base, event_type: 'course' }} sessions={sessions} />))
    expect(j.endDate).toBe('2099-03-03')
  })
  it('keeps the row end date for a non-course', () => {
    const j = ld(renderToStaticMarkup(<EventJsonLd conference={{ ...base, event_type: 'conference' }} sessions={sessions} />))
    expect(j.endDate).toBe('2100-02-10')
  })
})
