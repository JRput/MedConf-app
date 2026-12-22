// Public homepage (mockup E, ticket K-HOME): the pieces keep the anonymous guarantee (relative deadlines only, no
// fee / CPD / exact date / venue of a real event), read well with JavaScript off (the server HTML carries the
// headline, CTAs, the four stops with their example frames and the globe caption), and every loop has a pause
// control with a fixed label and aria-pressed (WCAG 2.2.2).
import { describe, expect, it, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'

vi.mock('next/navigation', () => ({ useRouter: () => ({ push() {} }), usePathname: () => '/' }))
vi.mock('@/hooks/useAuth', () => ({ useAuth: () => ({ user: null, loading: false }) }))

import { InkBand } from '../home/InkBand'
import { HomeMarquee } from '../home/HomeMarquee'
import { HowItWorks } from '../home/HowItWorks'
import { HomeHero } from '../home/HomeHero'
import { FreeAccountBento } from '../home/FreeAccountBento'
import { StatsRow, statsNote } from '../home/StatsRow'
import { TeaserRows } from '../home/TeaserRows'
import { FinalCta } from '../home/HomeSections'
import { selectGlobePlaces } from '@/lib/home/globe'

const textOf = (html: string) =>
  html
    .replace(/<[^>]+>/g, ' ')
    .replace(/&#x27;|&apos;/g, "'")
    .replace(/&amp;/g, '&')
    .replace(/\s+/g, ' ')
    .trim()
const DASHES = /[—–]/

describe('HomeHero', () => {
  const html = renderToStaticMarkup(<HomeHero eventCount={1859} societyCount={148} globe={selectGlobePlaces([])} browseTargetId="specialties" />)

  it('renders the poster headline with "one click" accented, the real counts and both CTAs', () => {
    expect(textOf(html)).toContain('Every medical conference, just one click away.')
    expect(html).toMatch(/<span[^>]*>one click<\/span>/)
    expect(html).toContain('1,859 conferences, courses and CPD events from 148 societies.')
    expect(html).toContain('href="/auth/signup"')
    expect(html).toMatch(/href="#specialties"[^>]*>Browse by specialty</)
  })

  it('has no search box (searching needs an account)', () => {
    expect(html).not.toMatch(/<input|role="search"/)
  })

  it('shows the status chips and one pause control with a fixed label', () => {
    expect(html).toContain('Live · 1,859 events')
    expect(html).toContain('Re-checked every morning')
    expect(html).toContain('148 societies')
    expect(html).toMatch(/<button[^>]*aria-pressed="false"[^>]*>Pause motion<\/button>/)
  })

  it('without scripts the globe is a captioned figure that says its routes are examples', () => {
    expect(html).toMatch(/<figcaption[^>]*>Example routes from London to Salford, .* and Beijing\.<\/figcaption>/)
    expect(html).toContain('Example routes from London')
    expect(html).not.toContain('<canvas') // the globe chunk loads after first paint
  })

  it('uses no em or en dashes', () => {
    expect(textOf(html)).not.toMatch(DASHES)
  })
})

describe('HomeMarquee', () => {
  const html = renderToStaticMarkup(<HomeMarquee label="What MediCon lists" />)

  it('labels the band, lists the words once for assistive tech and hides the moving copies', () => {
    expect(html).toContain('aria-label="What MediCon lists"')
    expect(html).toMatch(/<ul class="sr-only"><li>Congresses<\/li>/)
    expect(html.match(/Abstract deadlines/g)).toHaveLength(3) // sr list + two moving runs
    expect(html).toMatch(/<div[^>]*aria-hidden="true"[^>]*>/)
  })

  it('has its own pause button with a fixed label and aria-pressed (WCAG 2.2.2)', () => {
    expect(html).toMatch(/<button[^>]*aria-pressed="false"[^>]*aria-label="Pause the moving words"/)
  })
})

describe('HowItWorks', () => {
  const html = renderToStaticMarkup(<HowItWorks eventCount={1859} />)

  it('shows the four stops as buttons, with MediConnect coming soon and its rules, without JavaScript', () => {
    for (const title of ['Find', 'Track', 'Log', 'Connect']) expect(html).toMatch(new RegExp(`<button[^>]*>.*${title}`))
    expect(textOf(html)).toContain('Search 1,859 events by specialty, place, date and price.')
    expect(textOf(html)).toContain('Coming soon')
    expect(textOf(html)).toContain('MediConnect. Mark Going or Interested')
    expect(textOf(html)).toContain('Counts show from 3 people. Members only. No chat yet.')
  })

  it('each stop has a still example frame, labelled Example, incl. the calendar options', () => {
    expect(html.match(/<figure/g)).toHaveLength(4)
    expect(html.match(/>Example</g)!.length).toBeGreaterThanOrEqual(3)
    for (const item of ['Google Calendar', 'Apple Calendar', 'Download .ics', 'Subscribe to calendar feed', 'Logged to your CPD record']) {
      expect(textOf(html)).toContain(item)
    }
  })

  it('uses no em or en dashes', () => {
    expect(textOf(html)).not.toMatch(DASHES)
  })
})

describe('FreeAccountBento', () => {
  const html = renderToStaticMarkup(<FreeAccountBento />)

  it('has exactly three cells, all labelled Example', () => {
    expect(html.match(/<article/g)).toHaveLength(3)
    expect(html.match(/>Example</g)!.length).toBeGreaterThanOrEqual(3)
    expect(textOf(html)).toContain('Follow societies and specialties')
    expect(textOf(html)).toContain('Your dates, in your calendar')
    expect(textOf(html)).toContain('A CPD log for appraisal')
  })

  it('follow chips are toggle buttons and the feed shows three example rows', () => {
    expect(html.match(/<button[^>]*aria-pressed="true"/g)).toHaveLength(3)
    expect(html.match(/<button[^>]*aria-pressed="false"/g)).toHaveLength(3)
    expect(html.match(/<li[^>]*class="[^"]*frow/g)).toHaveLength(3)
    expect(textOf(html)).toContain('5 new Oncology events this week')
  })

  it('names Google, Apple and .ics for the calendar and the ink CPD tile', () => {
    expect(textOf(html)).toContain('Google Calendar')
    expect(textOf(html)).toContain('Apple Calendar')
    expect(textOf(html)).toContain('.ics')
    expect(html).toMatch(/<article class="band-ink/)
  })
})

describe('StatsRow', () => {
  it('shows the four counts (final value for assistive tech) and an honest note', () => {
    const html = renderToStaticMarkup(<StatsRow stats={{ events: 1859, societies: 148, specialties: 30, closingSoon: 12 }} sourceCount={160} nonClinicalCount={217} />)
    for (const v of ['1,859', '148', '30', '12']) expect(html).toContain(`<span class="sr-only">${v}</span>`)
    expect(textOf(html)).toContain('abstract deadlines in the next 14 days')
    expect(textOf(html)).toContain('160 society feeds are re-checked every morning.')
    expect(statsNote(null, 0)).toBe('Counts show clinical events. Society feeds are re-checked every morning. MediCon takes no bookings: you register with the organiser.')
  })
})

describe('TeaserRows', () => {
  it('still renders plain rows with relative meta only', () => {
    const html = renderToStaticMarkup(<TeaserRows rows={[{ id: 7, name: 'Event 7', society: 'RCGP', meta: 'closes in 5 days' }]} />)
    expect(html).toContain('href="/conferences/7"')
    expect(html).toContain('closes in 5 days')
  })
})

describe('InkBand', () => {
  it('lists the rows with relative deadlines and links to the public event pages', () => {
    const html = renderToStaticMarkup(
      <InkBand
        title="Closing soon"
        note="2 deadlines in 14 days"
        rows={[
          { id: 1, name: 'First event', society: 'RCGP', meta: 'closes today', tone: 'urgent' },
          { id: 2, name: 'Second event', society: null, meta: 'closes in 5 days', tone: 'soon' },
        ]}
      />
    )
    expect(textOf(html)).toContain('Closing soon')
    expect(html).toContain('2 deadlines in 14 days')
    expect(html).toContain('href="/conferences/1"')
    expect(html).toContain('closes today')
    expect(html).toContain('band-ink')
    expect(html).not.toMatch(/\d{4}-\d{2}-\d{2}/)
  })

  it('renders nothing without rows', () => {
    expect(renderToStaticMarkup(<InkBand title="Closing soon" rows={[]} />)).toBe('')
  })
})

describe('FinalCta', () => {
  it('ends on the closing line and the sign-up link', () => {
    const html = renderToStaticMarkup(<FinalCta />)
    expect(textOf(html)).toContain('Your next congress is already here.')
    expect(html).toContain('href="/auth/signup"')
  })
})
