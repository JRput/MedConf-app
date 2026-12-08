import { describe, expect, it, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { HeadlineLine } from '@/components/domain/HeadlineLine'
import { HeadlineSummary } from '@/components/event/HeadlineSummary'
import { CheckedLine, FieldCheckedNote } from '@/components/event/CheckedLine'
import { OrganiserBlock } from '@/components/event/OrganiserBlock'
import { AbstractsBlock } from '@/components/event/AbstractsBlock'
import { EventRow } from '@/components/domain/EventRow'
import { EventCardCompact } from '@/components/domain/EventCardCompact'
import { headlinePrices } from '@/lib/headline-prices'
import type { Conference } from '@/lib/types'
import type { DirectoryEvent } from '@/lib/directory'
import { attachHeadlines } from '@/lib/directory-source'
import type { DirectoryPage } from '@/lib/directory-query'

const items = headlinePrices([
  { tier_label: 'Early bird · Consultant', price_gbp: 400, currency: 'GBP', is_early_bird: true, early_bird_deadline: '2027-01-14' },
  { tier_label: 'Standard · Consultant', price_gbp: 500, currency: 'GBP' },
  { tier_label: 'Trainee', price_gbp: 250, currency: 'GBP' },
], { today: '2026-12-08' })

describe('HeadlineSummary / HeadlineLine', () => {
  it('summary shows the prices and the early-bird note; nothing when empty', () => {
    const html = renderToStaticMarkup(<HeadlineSummary items={items} />)
    expect(html).toContain('£400')
    expect(html).toContain('Early bird until 14 Jan')
    expect(html).toContain('Trainee')
    expect(renderToStaticMarkup(<HeadlineSummary items={[]} />)).toBe('')
  })
  it('line is one compact paragraph, empty when no items', () => {
    const html = renderToStaticMarkup(<HeadlineLine items={items} />)
    expect(html).toContain('Standard')
    expect(html).toContain('£400')
    expect(html.match(/<p /g)).toHaveLength(1)
    expect(renderToStaticMarkup(<HeadlineLine items={null} />)).toBe('')
    expect(renderToStaticMarkup(<HeadlineLine items={[]} />)).toBe('')
  })
})

describe('CheckedLine', () => {
  it('shows the date; hidden on failed / blocked / error_page / no date', () => {
    expect(renderToStaticMarkup(<CheckedLine conference={{ last_detail_at: '2026-12-07T01:41:00Z', last_detail_outcome: 'ok' }} />)).toContain('Checked against the organiser&#x27;s site on 7 Dec 2026')
    for (const o of ['failed', 'blocked', 'error_page']) {
      expect(renderToStaticMarkup(<CheckedLine conference={{ last_detail_at: '2026-12-07T01:41:00Z', last_detail_outcome: o }} />)).toBe('')
    }
    expect(renderToStaticMarkup(<CheckedLine conference={{ last_detail_at: null, last_detail_outcome: 'ok' }} />)).toBe('')
    expect(renderToStaticMarkup(<CheckedLine conference={{}} />)).toBe('')
    expect(renderToStaticMarkup(<FieldCheckedNote label="Fees" date={null} />)).toBe('')
    expect(renderToStaticMarkup(<FieldCheckedNote label="Fees" date="5 Dec 2026" />)).toContain('Fees checked 5 Dec 2026')
  })
})

const conf = (over: Partial<Conference> = {}) => ({
  id: 1, conference_name: 'X', organiser_url: 'https://org.example', abstract_deadline: '2027-03-01', abstract_open: true, abstract_deadline_note: null,
  last_detail_at: '2026-12-07T01:00:00Z', last_detail_outcome: 'ok', ...over,
}) as unknown as Conference

describe('OrganiserBlock', () => {
  it('shows organiser_name when present, with the listing society as the source', () => {
    const html = renderToStaticMarkup(<OrganiserBlock conference={conf({ organiser_name: 'Royal College of Obstetricians and Gynaecologists' })} society="BSGE" />)
    expect(html).toContain('Royal College of Obstetricians and Gynaecologists')
    expect(html).toContain('Listed via')
  })
  it('does not say "listed via" when the page organiser is the listing society', () => {
    const html = renderToStaticMarkup(<OrganiserBlock conference={conf({ organiser_name: 'RCGP' })} society="RCGP" />)
    expect(html).toContain('RCGP')
    expect(html).not.toContain('Listed via')
  })
  it('falls back to the society display when organiser_name is absent or blank', () => {
    for (const organiser_name of [undefined, null, '  ']) {
      const html = renderToStaticMarkup(<OrganiserBlock conference={conf({ organiser_name })} society="RCGP" />)
      expect(html).not.toContain('organiser-name')
      expect(html).not.toContain('Listed via')
      expect(html).toContain('<button')
    }
    expect(renderToStaticMarkup(<OrganiserBlock conference={conf({ organiser_url: null })} society={null} />)).toBe('')
  })
})

describe('AbstractsBlock per-field date', () => {
  it('shows the abstract-deadline evidence date; hidden after a failed read or when absent', () => {
    const fe = { abstract_deadline: { at: '2026-12-06T04:00:00Z' } }
    expect(renderToStaticMarkup(<AbstractsBlock conference={conf({ field_evidence: fe })} />)).toContain('Abstract deadline checked 6 Dec 2026')
    expect(renderToStaticMarkup(<AbstractsBlock conference={conf({ field_evidence: fe, last_detail_outcome: 'blocked' })} />)).not.toContain('checked')
    expect(renderToStaticMarkup(<AbstractsBlock conference={conf()} />)).not.toContain('Abstract deadline checked')
  })
})

const ev = (over: Partial<DirectoryEvent> = {}): DirectoryEvent => ({
  id: 1, name: 'Event', href: '/conferences/1', specialty: 'Oncology', eventType: 'conference', isFlagship: false, isOnDemand: false, isSoldOut: false,
  startDate: '2027-03-01', endDate: '2027-03-02', format: 'in_person', city: 'London', region: null, society: null, priceMin: 250, priceMax: 400,
  currency: 'GBP', cpdAccredited: false, cpdPoints: null, abstractDeadline: null, abstractDeadlineNote: null, abstractOpen: false, ...over,
})

describe('directory card headline', () => {
  it('row and compact card render the headline line only when present', () => {
    for (const C of [EventRow, EventCardCompact]) {
      const withH = renderToStaticMarkup(<C event={ev({ headline: items })} />)
      expect(withH).toContain('Trainee')
      const without = renderToStaticMarkup(<C event={ev()} />)
      expect(without).not.toContain('Trainee')
    }
  })
})

describe('attachHeadlines (one extra tiers query)', () => {
  const page = (ids: number[]): DirectoryPage => ({ rows: ids.map((id) => ev({ id })), total: ids.length, page: 1, pageSize: 30 })
  const fake = (result: { data: unknown; error: unknown } | Error) => {
    const calls: string[][] = []
    const q: Record<string, unknown> = {}
    q.select = () => q
    q.in = (_c: string, ids: number[]) => { calls.push(ids.map(String)); return q }
    q.order = () => q
    q.range = () => (result instanceof Error ? Promise.reject(result) : Promise.resolve(result))
    return { sb: { from: vi.fn(() => q) } as never, calls }
  }
  it('adds headline to rows whose tiers map, asks once for the page ids', async () => {
    const { sb, calls } = fake({ data: [
      { conference_id: 1, tier_label: 'Consultant', price_gbp: 300, currency: 'GBP', session_id: null, is_early_bird: false, early_bird_deadline: null },
      { conference_id: 2, tier_label: 'Bronze pass', price_gbp: 300, currency: 'GBP', session_id: null, is_early_bird: false, early_bird_deadline: null },
    ], error: null })
    const out = await attachHeadlines(sb, page([1, 2, 3]))
    expect(calls).toEqual([['1', '2', '3']])
    expect(out.rows.map((r) => r.headline?.length ?? 0)).toEqual([1, 0, 0])
  })
  it('never breaks the directory: an error leaves the rows untouched', async () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    const p = page([1])
    expect((await attachHeadlines(fake({ data: null, error: { message: 'column does not exist' } }).sb, p)).rows[0].headline).toBeUndefined()
    expect((await attachHeadlines(fake(new Error('network')).sb, p)).rows[0].headline).toBeUndefined()
    warn.mockRestore()
  })
  it('a full page of rows (row cap hit) drops the possibly truncated last event', async () => {
    const data = Array.from({ length: 1000 }, (_, i) => ({ conference_id: i < 999 ? 1 : 2, tier_label: 'Consultant', price_gbp: 300, currency: 'GBP', session_id: null }))
    // 999 identical rows for event 1 would be ambiguous noise; the point is event 2 (the cut one) is excluded.
    const out = await attachHeadlines(fake({ data, error: null }).sb, page([1, 2]))
    expect(out.rows[1].headline).toBeUndefined()
  })
  it('local-centre courses are not queried', async () => {
    const { sb, calls } = fake({ data: [], error: null })
    await attachHeadlines(sb, { ...page([5]), rows: [ev({ id: 5, scheduleType: 'local_centres' })] })
    expect(calls).toEqual([])
  })
})
