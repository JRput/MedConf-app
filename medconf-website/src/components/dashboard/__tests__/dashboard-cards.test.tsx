import { describe, expect, it } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { SetupCard } from '../SetupCard'
import { NextUpCard, formatNextUpDate } from '../NextUpCard'
import { DashSection } from '../DashSection'
import { setupSteps } from '@/lib/profile/dashboard-home'

describe('SetupCard', () => {
  it('shows three steps, ticks done ones and offers the rest as links', () => {
    const html = renderToStaticMarkup(
      <SetupCard steps={setupSteps({ specialtySlug: 'oncology', savedCount: 0, calendarSubscribed: null })} />
    )
    expect(html).toContain('Get set up')
    expect(html).toContain('Choose your specialty')
    expect(html).toContain('Save your first event. Reminders set themselves.')
    expect(html).toContain('href="/conferences"')
    expect(html).toContain('href="/calendar#subscribe-heading"')
    // specialty is done, so it has no action button; two steps still do
    expect(html.match(/data-done="true"/g)).toHaveLength(1)
    expect(html.match(/data-done="false"/g)).toHaveLength(2)
    expect(html).not.toContain('href="/settings"')
    expect(html).toContain('aria-valuenow="1"')
    expect(html).toContain('aria-valuemax="3"')
  })

  it('never shows the calendar step as done on its own', () => {
    const html = renderToStaticMarkup(<SetupCard steps={setupSteps({ specialtySlug: 'x', savedCount: 3, calendarSubscribed: null })} />)
    expect(html.match(/data-done="true"/g)).toHaveLength(2)
    expect(html).toContain('href="/calendar#subscribe-heading"')
  })
})

describe('NextUpCard', () => {
  it('names the event, the kind of date and links to the event', () => {
    const html = renderToStaticMarkup(
      <NextUpCard next={{ eventId: 42, name: 'ESMO Breast 2027', kind: 'abstract', date: '2027-01-23', verb: 'Abstract submission closes' }} />
    )
    expect(html).toContain('Next up')
    expect(html).toContain('ESMO Breast 2027')
    expect(html).toContain('Abstract submission closes')
    expect(html).toContain('href="/conferences/42"')
    expect(html).toContain('Open event')
  })

  it('formats an ISO day as a calendar date in en-GB', () => {
    expect(formatNextUpDate('2027-01-23')).toBe('Sat 23 Jan')
  })
})

describe('DashSection', () => {
  it('renders the title, the mono suffix and the action', () => {
    const html = renderToStaticMarkup(
      <DashSection title="Your next 30 days" suffix="3 events" action={<a href="/saved">View all saved</a>}>
        <p>body</p>
      </DashSection>
    )
    expect(html).toContain('Your next 30 days')
    expect(html).toContain('3 events')
    expect(html).toContain('href="/saved"')
    expect(html).toContain('body')
  })
})
