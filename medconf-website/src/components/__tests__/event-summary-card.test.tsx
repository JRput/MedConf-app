// Kinetic D2: directory rows expand in place into a summary built ONLY from the row's own data.
// Pins: each summary block renders only when its data exists; the fee summary never passes four lines; "See all N
// prices" links into the event page; one row open at a time; aria-expanded / aria-controls on the chevron; Escape
// closes; the whole-row click ignores links and controls; tierCount comes from the headline query's own rows.
import { afterEach, describe, expect, it, vi } from 'vitest'
import * as React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import {
  EventSummaryCard,
  feeLines,
  feesHref,
  summaryKeyDates,
  summaryPlace,
  MAX_FEE_LINES,
} from '@/components/directory/EventSummaryCard'
import { ResultsList, closePlan, nextOpenId } from '@/components/directory/ResultsList'
import { EventRow, isRowToggleClick, useRowExpand, type RowExpandable } from '@/components/domain/EventRow'
import { EventCardCompact } from '@/components/domain/EventCardCompact'
import { attachHeadlines } from '@/lib/directory-source'
import type { DirectoryEvent } from '@/lib/directory'
import type { DirectoryPage } from '@/lib/directory-query'
import type { HeadlinePrice } from '@/lib/headline-prices'
import type { GradePrice } from '@/lib/grade-pricing'

const ev = (over: Partial<DirectoryEvent> = {}): DirectoryEvent => ({
  id: 1, name: 'Palliative Care Congress 2099', href: '/conferences/1', specialty: 'Palliative Medicine', eventType: 'conference',
  isFlagship: false, isOnDemand: false, isSoldOut: false, startDate: '2099-03-11', endDate: '2099-03-12', format: 'in_person',
  city: 'Salford', venueName: 'MediaCityUK', region: null, society: 'APM', priceMin: 120, priceMax: 120, currency: 'GBP',
  cpdAccredited: true, cpdPoints: 6, abstractDeadline: null, abstractDeadlineNote: null, abstractOpen: false,
  organiserUrl: 'https://example.org/congress', ...over,
})
const hp = (key: HeadlinePrice['key'], label: string, amount: number, note: string | null = null): HeadlinePrice => ({
  key, label, amount, currency: 'GBP', text: amount === 0 ? 'Free' : `£${amount}`, phase: note ? 'early' : null, note,
})
const HEADLINE = [hp('standard', 'Standard', 450, 'Early bird until 14 Jan'), hp('trainee', 'Trainee', 300), hp('student', 'Student', 150)]
const GRADE: GradePrice = { grade: 'Registrar', min: 150, max: 250, currency: 'GBP', count: 2, memberMin: 150, nonMemberMin: 250 }
const text = (html: string) => html.replace(/<[^>]+>/g, ' ').replace(/&#x27;|&#39;/g, "'").replace(/\s+/g, ' ')
const render = (e: DirectoryEvent) => renderToStaticMarkup(<EventSummaryCard event={e} />)
const addDays = (n: number) => {
  const d = new Date()
  d.setHours(12, 0, 0, 0)
  d.setDate(d.getDate() + n)
  return d.toISOString().slice(0, 10)
}

describe('EventSummaryCard fee summary', () => {
  it('grade price + headline: grade line first, three headline lines, never more than four lines', () => {
    const e = ev({ gradePrice: GRADE, headline: HEADLINE, tierCount: 14 })
    const lines = feeLines(e)
    expect(lines.map((l) => l.kind)).toEqual(['grade', 'headline', 'headline', 'headline'])
    expect(lines).toHaveLength(MAX_FEE_LINES)
    const t = text(render(e))
    expect(t).toContain('Registrar (your grade)')
    expect(t).toContain('from £150')
    expect(t).toContain('Member £150 · non-member £250')
    expect(t).toContain('Standard £450 Early bird until 14 Jan')
    expect(t).toContain('See all 14 prices')
    expect(t).not.toContain('Lowest price') // no room for the overall line
  })

  it('headline only: up to three headline prices, then the overall price when there is room', () => {
    const e = ev({ headline: HEADLINE.slice(0, 2), priceMin: 120, priceMax: 120, tierCount: 6 })
    expect(feeLines(e).map((l) => `${l.label} ${l.value}`)).toEqual(['Standard £450', 'Trainee £300', 'Lowest price £120'])
  })

  it('no headline (unusual categories): only the overall price and "See all" — nothing guessed', () => {
    const e = ev({ headline: [], priceMin: 95, priceMax: 95, tierCount: 3 })
    const html = render(e)
    expect(feeLines(e)).toEqual([expect.objectContaining({ kind: 'overall', label: 'Lowest price', value: '£95' })])
    expect(html).toContain('href="/conferences/1#ev-fees"')
    expect(text(html)).toContain('See all 3 prices')
    expect(html).not.toContain('data-fee-line="headline"')
  })

  it('a real range shows min–max; a single stored tier says "Price"; non-GBP gets the approx. £ hint', () => {
    expect(feeLines(ev({ priceMin: 120, priceMax: 254 }))[0]).toMatchObject({ label: 'All prices', value: '£120–£254' })
    expect(feeLines(ev({ tierCount: 1 }))[0]).toMatchObject({ label: 'Price', value: '£120' })
    expect(feeLines(ev({ currency: 'EUR', priceMin: 300, priceMax: 300, priceFromGbp: 252 }))[0]).toMatchObject({ value: '€300', note: 'approx. £252' })
    expect(feeLines(ev({ priceMin: 0, priceMax: 0 }))[0]).toMatchObject({ value: 'Free', free: true })
  })

  it('no price at all: "No published price" with the organiser link, no fee lines, no See all', () => {
    const html = render(ev({ priceMin: null, priceMax: null, tierCount: 0 }))
    expect(text(html)).toContain('No published price')
    expect(html).toContain('href="https://example.org/congress"')
    expect(html).not.toContain('#ev-fees')
    // and without an organiser URL: just the words
    const bare = render(ev({ priceMin: null, priceMax: null, organiserUrl: null }))
    expect(text(bare)).toContain('No published price')
    expect(bare).not.toContain('check the organiser site')
  })

  it('"See all" wording: N when known, none when the count is unknown, singular for one', () => {
    expect(text(render(ev({ tierCount: 9 })))).toContain('See all 9 prices')
    expect(text(render(ev()))).toContain('See all prices')
    expect(text(render(ev({ tierCount: 1 })))).toContain('See the price details')
  })

  it('"See all" lands on the fee table when the page is sure to have it; a course gets the plain page', () => {
    // non-course events: the event page always renders #ev-fees
    expect(feesHref(ev())).toBe('/conferences/1#ev-fees')
    expect(feesHref(ev({ eventType: 'workshop' }))).toBe('/conferences/1#ev-fees')
    expect(feesHref(ev({ eventType: null as never }))).toBe('/conferences/1#ev-fees')
    expect(feesHref(ev({ href: '/conferences/1?region=London' }))).toBe('/conferences/1?region=London#ev-fees')
    // course-like: #ev-sessions or #ev-fees depending on stored sessions the row cannot see, so no anchor at all
    for (const scheduleType of ['sessions', 'local_centres', 'none_published', null] as const) {
      expect(feesHref(ev({ eventType: 'course', scheduleType }))).toBe('/conferences/1')
    }
    expect(feesHref(ev({ eventType: 'degree' }))).toBe('/conferences/1')
    expect(render(ev({ eventType: 'course', scheduleType: 'sessions', tierCount: 4 }))).toContain('href="/conferences/1"')
    expect(render(ev({ eventType: 'course', scheduleType: 'sessions', tierCount: 4 }))).not.toContain('#ev-sessions')
  })

  it('only http(s) organiser links are rendered', () => {
    const html = render(ev({ organiserUrl: 'javascript:alert(1)', priceMin: null, priceMax: null }))
    expect(html).not.toContain('javascript:')
    expect(text(html)).not.toContain('Organiser site')
  })
})

describe('EventSummaryCard dates, place, CPD and actions', () => {
  it('key dates: only the dates that exist, with the countdown while abstracts are open', () => {
    const today = addDays(0)
    expect(summaryKeyDates(ev(), today).map((d) => d.key)).toEqual(['event'])
    const all = summaryKeyDates(ev({ abstractDeadline: addDays(10), abstractOpen: true, nextEarlyBirdDeadline: addDays(20) }), today)
    expect(all.map((d) => d.label)).toEqual(['Event', 'Abstracts close', 'Early bird ends'])
    expect(all[1].sub).toBe('10 days left')
    expect(all[1].tone).toBe('text-warn-text')
    expect(all[2].sub).toBe('20 days left')
    expect(summaryKeyDates(ev({ startDate: null, endDate: null }), today)).toEqual([])
    expect(summaryKeyDates(ev({ abstractDeadline: addDays(-2) }), today)[1]).toMatchObject({ label: 'Abstracts closed', sub: null })
    expect(summaryKeyDates(ev({ abstractOpen: true, abstractDeadlineNote: 'Rolling submissions' }), today)[1]).toMatchObject({ value: 'Open', sub: 'Rolling submissions' })
    // a past early-bird date is never shown
    expect(summaryKeyDates(ev({ nextEarlyBirdDeadline: addDays(-1) }), today).map((d) => d.key)).toEqual(['event'])
  })

  it('course hubs: next session, local centres and multi-location lines', () => {
    const today = addDays(0)
    const hub = ev({ eventType: 'course', scheduleType: 'sessions', locationCount: 5, locationSample: ['Leeds', 'York'], city: null, venueName: null })
    expect(summaryKeyDates(hub, today)[0]).toMatchObject({ label: 'Next session' })
    expect(summaryPlace(hub)).toBe('5 locations · e.g. Leeds, York +3 more')
    const local = ev({ eventType: 'course', scheduleType: 'local_centres', locationCount: 119, startDate: null, endDate: null })
    expect(summaryKeyDates(local, today)[0]).toMatchObject({ label: 'Dates', value: 'Local centres' })
    expect(summaryPlace(local)).toBe('Run at 119 local centres')
    const t = text(render(local))
    expect(t).toContain('Local centres')
    expect(t).toContain('Run at 119 local centres')
    // no calendar export for an undated hub, even if the row carries a placeholder start date
    expect(text(render({ ...local, startDate: '2099-01-07' }))).not.toContain('Add to calendar')
  })

  it('venue + city, CPD md, may-be-cancelled tag, and the four actions', () => {
    const html = render(ev({ mayBeCancelled: true, abstractDeadline: addDays(40), abstractOpen: true }))
    const t = text(html)
    expect(t).toContain('MediaCityUK, Salford')
    expect(t).toContain('6 CPD')
    expect(html).toContain('data-testid="may-be-cancelled"')
    expect(t).toContain('Open full page')
    expect(html).toContain('href="/conferences/1"')
    expect(t).toContain('Organiser site')
    expect(html).toContain('target="_blank"')
    expect(t).toContain('Add to calendar')
    expect(html).toContain('aria-label="Save Palliative Care Congress 2099"')
    // 44 px targets on every action
    expect(html.match(/h-11/g)?.length).toBeGreaterThanOrEqual(3)
    expect(html).toContain('size-11')
  })

  it('nothing optional renders when the data is absent; no em dashes in the card copy', () => {
    const bare = ev({ cpdAccredited: false, cpdPoints: null, organiserUrl: null, startDate: null, endDate: null, city: null, venueName: null, format: null, priceMin: null, priceMax: null })
    const html = render(bare)
    const t = text(html)
    expect(t).not.toContain('CPD')
    expect(t).not.toContain('Where')
    expect(t).not.toContain('Organiser site')
    expect(t).not.toContain('Add to calendar') // nothing to put in a calendar
    expect(html).not.toContain('aria-label="Key dates"')
    expect(render(ev({ gradePrice: GRADE, headline: HEADLINE, abstractDeadline: addDays(5), abstractOpen: true }))).not.toContain('\u2014')
  })
})

describe('expanding rows', () => {
  const exp = (open: boolean, over: Partial<RowExpandable> = {}): RowExpandable => ({ open, onToggle: () => {}, summary: <p>SUMMARY</p>, ...over })

  it('chevron carries aria-expanded / aria-controls / its label; the panel is a region only while open', () => {
    for (const C of [EventRow, EventCardCompact]) {
      const closed = renderToStaticMarkup(<C event={ev()} expandable={exp(false)} />)
      expect(closed).toContain('aria-expanded="false" aria-controls="ev-')
      expect(closed).toContain('aria-label="Show summary of Palliative Care Congress 2099"')
      expect(closed).not.toContain('SUMMARY')
      expect(closed).not.toContain('role="region"')
      expect(closed).toContain('inert=""')
      const open = renderToStaticMarkup(<C event={ev()} expandable={exp(true)} />)
      expect(open).toContain('aria-expanded="true" aria-controls="ev-')
      expect(open).toContain('SUMMARY')
      expect(open).toContain('role="region"')
      const controls = open.match(/aria-controls="(ev-[^"]+)"/)![1]
      expect(open).toContain(`id="${controls}"`)
      const labelledBy = open.match(/aria-labelledby="([^"]+)"/)![1]
      expect(open).toMatch(new RegExp(`<h3[^>]*id="${labelledBy}"`))
    }
  })

  it('expandable: the title is the real link to the event page; no stretched whole-row link', () => {
    const html = renderToStaticMarkup(<EventRow event={ev()} expandable={exp(false)} />)
    expect(html).toMatch(/<h3[^>]*><a[^>]*href="\/conferences\/1"[^>]*>Palliative Care Congress 2099<\/a><\/h3>/)
    expect(html).not.toContain('absolute inset-0')
    // the open-height motion: grid rows 0fr → 1fr with the strong ease-out, reduced motion = none
    expect(html).toContain('grid-rows-[0fr]')
    expect(html).toContain('ease-(--ease-out)')
    expect(html).toContain('motion-reduce:transition-none')
    expect(html).not.toContain('transition-all')
    // without the prop the row is unchanged: the whole surface is one link (dashboard, /saved, calendar)
    expect(renderToStaticMarkup(<EventRow event={ev()} />)).toContain('absolute inset-0')
    expect(renderToStaticMarkup(<EventRow event={ev()} />)).not.toContain('aria-controls="ev-')
  })

  it('a keyboard toggle is instant (no transition) and an open panel animates in with a short fade delay', () => {
    const instantOpen = renderToStaticMarkup(<EventRow event={ev()} expandable={exp(true, { instant: true })} />)
    expect(instantOpen).toContain('transition-none')
    const open = renderToStaticMarkup(<EventRow event={ev()} expandable={exp(true)} />)
    expect(open).toContain('duration-[220ms]')
    expect(open).toContain('delay-[60ms]')
    expect(renderToStaticMarkup(<EventRow event={ev()} expandable={exp(false)} />)).toContain('duration-[160ms]')
  })

  it('one row open at a time: nextOpenId and the rendered list', () => {
    expect(nextOpenId(null, 3, true)).toBe(3)
    expect(nextOpenId(3, 5, true)).toBe(5) // opening another closes the first
    expect(nextOpenId(5, 5, false)).toBeNull()
    expect(nextOpenId(5, 3, false)).toBe(5) // a stale close never closes the new one
    const rows = [ev({ id: 1 }), ev({ id: 2, name: 'Second event' }), ev({ id: 3, name: 'Third event' })]
    const html = renderToStaticMarkup(
      <ResultsList rows={rows} loading={false} error={null} facets={null} savedIds={new Set()} onClearAll={() => {}}
        onBroadenDate={() => {}} hasDateFilter={false} onRetry={() => {}} openId={2} onOpenChange={() => {}} />
    )
    // two layouts (row + compact card) are rendered for the container query: one open of each, for the same event
    // (the society chip is a popover button with its own aria-expanded: count the summary chevrons only)
    expect(html.match(/aria-expanded="true" aria-controls="ev-/g)).toHaveLength(2)
    expect(html.match(/aria-expanded="false" aria-controls="ev-/g)).toHaveLength(4)
    expect(html.match(/data-testid="event-summary"/g)).toHaveLength(2)
    expect(html).toContain('id="ev-row-summary-2"')
    expect(html).toContain('id="ev-card-summary-2"')
    // both mounted copies of the summary carry ids scoped by their panel: every id on the page is unique
    const ids = [...html.matchAll(/\sid="([^"]+)"/g)].map((m) => m[1])
    expect(new Set(ids).size).toBe(ids.length)
    expect(html).toContain('id="ev-row-summary-2-fees"')
    expect(html).toContain('id="ev-card-summary-2-fees"')
    expect(html).toContain('aria-labelledby="ev-row-summary-2-fees"')
    // outside a panel the summary still has a usable id
    expect(render(ev())).toContain('id="ev-sum-1-fees"')
    // without onOpenChange (every other list) nothing is expandable
    const plain = renderToStaticMarkup(
      <ResultsList rows={rows} loading={false} error={null} facets={null} savedIds={new Set()} onClearAll={() => {}}
        onBroadenDate={() => {}} hasDateFilter={false} onRetry={() => {}} />
    )
    expect(plain).not.toContain('aria-controls="ev-')
  })
})

describe('closePlan: the clicked row keeps its place when the open row above it closes', () => {
  it('old row above and the page can scroll back its height: close instantly and compensate', () => {
    expect(closePlan({ top: 300, height: 181 }, { top: 700 }, 400)).toBe('keep-place')
    expect(closePlan({ top: -500, height: 181 }, { top: 120 }, 181)).toBe('keep-place')
  })
  it('old row below, too near the top of the page, or nothing measurable: the animated close', () => {
    expect(closePlan({ top: 700, height: 181 }, { top: 300 }, 400)).toBe('animate')
    expect(closePlan({ top: 300, height: 181 }, { top: 700 }, 100)).toBe('animate')
    expect(closePlan(null, { top: 700 }, 400)).toBe('animate')
    expect(closePlan({ top: 300, height: 181 }, null, 400)).toBe('animate')
    expect(closePlan({ top: 300, height: 0 }, { top: 700 }, 400)).toBe('animate')
  })
})

describe('row interaction handlers', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  // Runs the hook inside a server render and hands its handlers back (effects do not run on the server).
  function handlers(expandable: RowExpandable, href = '/conferences/1') {
    const seen: ReturnType<typeof useRowExpand>[] = []
    const focus = vi.fn()
    function Probe({ capture }: { capture: (h: ReturnType<typeof useRowExpand>) => void }) {
      const root = React.useRef<HTMLElement | null>(null)
      const chevron = React.useRef<HTMLButtonElement | null>({ focus } as unknown as HTMLButtonElement)
      capture(useRowExpand(expandable, href, root, chevron))
      return null
    }
    renderToStaticMarkup(<Probe capture={(h) => seen.push(h)} />)
    return { h: seen[0]!, focus }
  }
  const key = (k: string) => ({ key: k, preventDefault: vi.fn(), stopPropagation: vi.fn() }) as unknown as React.KeyboardEvent
  const fakeEl = (interactive: boolean) => ({ closest: () => (interactive ? { tag: 'a' } : null) })
  const row = { contains: () => true }

  it('Escape closes an open row instantly and returns focus to the chevron; ignored when closed or for other keys', () => {
    const onToggle = vi.fn()
    const { h, focus } = handlers({ open: true, onToggle, summary: null })
    h.onKeyDown(key('Enter'))
    expect(onToggle).not.toHaveBeenCalled()
    h.onKeyDown(key('Escape'))
    expect(onToggle).toHaveBeenCalledWith(false, { instant: true })
    expect(focus).toHaveBeenCalled()
    const closed = vi.fn()
    handlers({ open: false, onToggle: closed, summary: null }).h.onKeyDown(key('Escape'))
    expect(closed).not.toHaveBeenCalled()
  })

  it('chevron toggles aria state both ways; keyboard activation (detail 0) is instant, a pointer click animates', () => {
    const onToggle = vi.fn()
    handlers({ open: false, onToggle, summary: null }).h.onChevronClick({ detail: 0, stopPropagation: vi.fn() } as unknown as React.MouseEvent)
    expect(onToggle).toHaveBeenLastCalledWith(true, { instant: true })
    handlers({ open: true, onToggle, summary: null }).h.onChevronClick({ detail: 1, stopPropagation: vi.fn() } as unknown as React.MouseEvent)
    expect(onToggle).toHaveBeenLastCalledWith(false, { instant: false })
  })

  it('whole-row click toggles, except on links / controls, after a text selection, or with Cmd/Ctrl (new tab)', () => {
    const open = vi.fn()
    vi.stubGlobal('window', { getSelection: () => ({ toString: () => '' }), open, setTimeout, clearTimeout })
    const onToggle = vi.fn()
    const { h } = handlers({ open: false, onToggle, summary: null }, '/conferences/9')
    const click = (target: unknown, mods: Partial<React.MouseEvent> = {}) =>
      h.onSurfaceClick({ target, currentTarget: row, metaKey: false, ctrlKey: false, ...mods } as unknown as React.MouseEvent<HTMLElement>)
    click(fakeEl(true))
    expect(onToggle).not.toHaveBeenCalled()
    click(fakeEl(false))
    expect(onToggle).toHaveBeenCalledWith(true, { instant: false })
    click(fakeEl(false), { metaKey: true })
    expect(open).toHaveBeenCalledWith('/conferences/9', '_blank', 'noopener')
    expect(onToggle).toHaveBeenCalledTimes(1)
    vi.stubGlobal('window', { getSelection: () => ({ toString: () => 'selected words' }), open, setTimeout, clearTimeout })
    click(fakeEl(false))
    expect(onToggle).toHaveBeenCalledTimes(1)
  })

  it('isRowToggleClick: a control outside the row does not count; no target never toggles', () => {
    expect(isRowToggleClick(fakeEl(false), row)).toBe(true)
    expect(isRowToggleClick(fakeEl(true), row)).toBe(false)
    expect(isRowToggleClick(fakeEl(true), { contains: () => false })).toBe(true)
    expect(isRowToggleClick(null, row)).toBe(false)
  })
})

describe('tierCount from the headline query (no new query)', () => {
  const page = (rows: DirectoryEvent[]): DirectoryPage => ({ rows, total: rows.length, page: 1, pageSize: 30 })
  const fake = (data: unknown[]) => {
    const q: Record<string, unknown> = {}
    q.select = () => q
    q.in = () => q
    q.order = () => q
    q.range = () => Promise.resolve({ data, error: null })
    return { from: vi.fn(() => q) }
  }
  const t = (conference_id: number, tier_label = 'Delegate') => ({ conference_id, tier_label, price_gbp: 100, currency: 'GBP', session_id: null })

  it('counts every fetched tier row per event, 0 for none, in the same single query', async () => {
    const sb = fake([t(1), t(1), t(1, 'Dinner'), t(2)])
    const out = await attachHeadlines(sb as never, page([ev({ id: 1 }), ev({ id: 2 }), ev({ id: 3 })]))
    expect(out.rows.map((r) => r.tierCount)).toEqual([3, 1, 0])
    expect(sb.from).toHaveBeenCalledTimes(1)
  })

  it('unknown when the cap was hit for that event, when the query fails, and for local-centre courses', async () => {
    const capped = Array.from({ length: 1000 }, (_, i) => t(i < 600 ? 1 : 2))
    const out = await attachHeadlines(fake(capped) as never, page([ev({ id: 1 }), ev({ id: 2 })]))
    expect(out.rows[0].tierCount).toBe(600)
    expect(out.rows[1].tierCount).toBeUndefined()
    // Ordered by conference_id: an id AFTER the truncated one got no rows because of the cap, not because it has no
    // tiers, so it must stay unknown (never a false 0); an id before it is complete. Page order does not matter.
    const three = await attachHeadlines(fake(capped) as never, page([ev({ id: 3 }), ev({ id: 1 }), ev({ id: 2 })]))
    expect(three.rows.map((r) => [r.id, r.tierCount])).toEqual([[3, undefined], [1, 600], [2, undefined]])
    const local = await attachHeadlines(fake([]) as never, page([ev({ id: 5, scheduleType: 'local_centres' })]))
    expect(local.rows[0].tierCount).toBeUndefined()
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    const broken = { from: () => { throw new Error('network') } }
    expect((await attachHeadlines(broken as never, page([ev({ id: 1 })]))).rows[0].tierCount).toBeUndefined()
    warn.mockRestore()
  })
})
