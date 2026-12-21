// Fix wave F-SITE (S3 review): the anonymous event teaser and the event breadcrumb on working pages.
//   - the last crumb is the event's own name: Inter, in the case it is written in (never a mono uppercase label)
//   - the teaser's society and specialty links are 44 px tap targets
//   - "About this event" is the quieter section poster (type-poster-xs); the poster-sm stays on the ink locked panel only
import { describe, expect, it } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { Breadcrumb } from '@/components/event/Breadcrumb'
import { EventTeaser } from '@/components/event/EventTeaser'
import { publicEventFields } from '@/lib/event-public'
import { specialtyPageForRaw, societyPageFor } from '@/lib/landing'
import type { Conference } from '@/lib/types'

const conf = (over: Partial<Conference> = {}): Conference => ({
  id: 9, source_id: 1, source_url: 'https://x.example/e', conference_name: 'Update in medicine: a day for GPs', specialty: 'Oncology',
  event_type: 'conference', start_date: '2027-03-01', end_date: null, start_time: null, venue_name: null, city: 'Leeds', region: null,
  event_format: 'in_person', is_sold_out: false, cpd_accredited: false, cpd_points: null, abstract_open: false, abstract_deadline: null,
  abstract_deadline_note: null, organiser_url: null, booking_url: null, description: 'A one-day update.', is_on_demand: false,
  on_demand_original_date: null, is_flagship: false, archived: false, created_at: '2026-01-01', updated_at: '2026-01-01', ...over,
})

describe('Breadcrumb', () => {
  it('the event name crumb is sentence case Inter; crumb links stay mono labels', () => {
    const html = renderToStaticMarkup(<Breadcrumb specialty="Oncology" title="Update in medicine: a day for GPs" anonymous specialtyHref="/specialties/oncology" />)
    const last = html.match(/<span aria-current="page" class="([^"]*)"[^>]*>Update in medicine: a day for GPs<\/span>/)
    expect(last).not.toBeNull()
    expect(last![1]).toContain('normal-case')
    expect(last![1]).toContain('font-sans')
    expect(last![1]).toContain('type-small')
    expect(last![1]).not.toContain('type-mono-label')
    expect(html).toMatch(/<a [^>]*class="[^"]*type-mono-label[^"]*"[^>]*>Home<\/a>/)
    // The nav itself no longer forces the mono label on every child.
    expect(html).not.toMatch(/<nav [^>]*type-mono-label/)
  })
})

describe('EventTeaser', () => {
  const society = 'RCP'
  const event = publicEventFields(conf(), society)

  it('society and specialty links are 44 px tap targets', () => {
    const html = renderToStaticMarkup(<EventTeaser event={event} />)
    const specialtyHref = specialtyPageForRaw('Oncology')
    expect(specialtyHref).not.toBeNull()
    expect(html).toMatch(new RegExp(`<a class="[^"]*inline-flex min-h-11 items-center[^"]*" href="${specialtyHref}"`))
    const societyHref = societyPageFor(society)
    expect(societyHref).not.toBeNull()
    expect(html).toMatch(new RegExp(`<a class="[^"]*inline-flex min-h-11 items-center[^"]*" href="${societyHref}"`))
  })

  it('"About this event" is type-poster-xs; poster-sm appears only inside the ink locked panel', () => {
    const html = renderToStaticMarkup(<EventTeaser event={event} />)
    expect(html).toMatch(/<h2 class="type-poster-xs[^"]*">About this event<\/h2>/)
    const before = html.slice(0, html.indexOf('band-ink'))
    expect(before).not.toContain('type-poster-sm')
  })
})
