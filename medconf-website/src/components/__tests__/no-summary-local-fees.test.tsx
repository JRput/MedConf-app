import { describe, it, expect } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { NoSummary, isBlankDescription, summaryLinkUrl } from '@/components/event/NoSummary'
import { PricingTable } from '@/components/conferences/PricingTable'

const URL_ = 'https://organiser.example/register'
const COURSE = 'https://www.resus.org.uk/courses/als'

describe('missing description', () => {
  it('treats null, empty and whitespace-only as blank', () => {
    expect(isBlankDescription(null)).toBe(true)
    expect(isBlankDescription('')).toBe(true)
    expect(isBlankDescription(' \n\t ')).toBe(true)
    expect(isBlankDescription('A real summary')).toBe(false)
  })
  it('link prefers organiser, then booking, then source', () => {
    expect(summaryLinkUrl({ organiser_url: 'o', booking_url: 'b', source_url: 's' })).toBe('o')
    expect(summaryLinkUrl({ organiser_url: null, booking_url: 'b', source_url: 's' })).toBe('b')
    expect(summaryLinkUrl({ organiser_url: null, booking_url: '', source_url: 's' })).toBe('s')
    expect(summaryLinkUrl({})).toBeNull()
  })
  it('renders the sentence with a link, or without one', () => {
    const withLink = renderToStaticMarkup(<NoSummary href={URL_} />)
    expect(withLink).toContain('The organiser hasn&#x27;t published a summary')
    expect(withLink).toContain(`href="${URL_}"`)
    expect(withLink).not.toContain('About this event')
    const bare = renderToStaticMarkup(<NoSummary />)
    expect(bare).toContain('published a summary')
    expect(bare).not.toContain('<a')
  })
})

describe('local-centres fees box', () => {
  it('uses the owner wording and the course-page link', () => {
    const html = renderToStaticMarkup(<PricingTable tiers={[]} organiserUrl={URL_} localCentresHref={COURSE} />)
    expect(html).toContain('Fees are set by each course centre — contact a centre for the price.')
    expect(html).toContain(`href="${COURSE}"`)
    expect(html).not.toContain('Registration fees are listed')
    expect(html).not.toContain(URL_)
  })
  it('shows no link when the course page is unknown', () => {
    const html = renderToStaticMarkup(<PricingTable tiers={[]} localCentresHref={null} />)
    expect(html).toContain('Fees are set by each course centre')
    expect(html).not.toContain('<a')
  })
  it('leaves every other event unchanged', () => {
    const html = renderToStaticMarkup(<PricingTable tiers={[]} organiserUrl={URL_} />)
    expect(html).toContain('Registration fees are listed on the organiser')
    expect(html).toContain(`href="${URL_}"`)
    expect(html).not.toContain('Fees are set by each course centre')
  })
})
