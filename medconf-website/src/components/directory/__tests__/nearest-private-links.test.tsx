// F-ATLAS-P2 #1, #5–#7 (review R-P2 SEC-1, L1–L3, L9): on the Nearest list the ORDER says where the visitor is, so no
// link to an event page is prefetched (a prefetch would tell the server which events are near) and a full-page open
// carries no Referer (?sort=nearest). The Date list's links are unchanged. Expanding a row never prefetches. Also the
// summary line that takes focus after a place is chosen, the page reset and the header count.
import * as React from 'react'
import { readFileSync } from 'node:fs'
import path from 'node:path'
import { describe, expect, it, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'

// next/link as a plain anchor that shows the two props under test.
vi.mock('next/link', async () => {
  const R = await import('react')
  return {
    default: ({ href, prefetch, referrerPolicy, children, ...rest }: { href: string; prefetch?: boolean | null; referrerPolicy?: string; children?: React.ReactNode }) =>
      R.createElement('a', { href, 'data-prefetch': String(prefetch), ...(referrerPolicy ? { referrerPolicy } : {}), ...rest }, children),
  }
})

import { EventSummaryCard, PRIVATE_EVENT_LINK } from '@/components/directory/EventSummaryCard'
import { ResultsList } from '@/components/directory/ResultsList'
import { NearestSummaryLine } from '@/components/directory/NearestResults'
import { directoryHeaderTotal, pageAfterPlace } from '@/lib/atlas/nearest'
import type { DirectoryEvent } from '@/lib/directory'

const ev = (id: number): DirectoryEvent => ({
  id, name: `Event ${id}`, href: `/conferences/${id}`, specialty: 'Cardiology', eventType: 'conference', isFlagship: false,
  isOnDemand: false, isSoldOut: false, startDate: '2099-03-10', endDate: '2099-03-12', format: 'in_person', city: 'Leeds',
  region: null, society: 'ESC', priceMin: 120, priceMax: 300, currency: 'GBP', cpdAccredited: false, cpdPoints: null,
  abstractDeadline: null, abstractDeadlineNote: null, abstractOpen: false,
})
const eventLinks = (html: string) => [...html.matchAll(/<a [^>]*href="\/conferences\/\d+[^"]*"[^>]*>/g)].map((m) => m[0])
const noop = () => {}
const base = { loading: false, error: null, facets: null, savedIds: new Set<number>(), onClearAll: noop, onBroadenDate: noop, hasDateFilter: false, onRetry: noop }

describe('event-page links on the Nearest list', () => {
  it('the private link props are: never prefetched, no Referer', () => {
    expect(PRIVATE_EVENT_LINK).toEqual({ prefetch: false, referrerPolicy: 'no-referrer' })
  })

  it('an expanded Nearest row: "Open full page" and "See all prices" are never prefetched and send no Referer', () => {
    const html = renderToStaticMarkup(<EventSummaryCard event={ev(7)} privateLinks />)
    const links = eventLinks(html)
    expect(links.length).toBeGreaterThanOrEqual(2)
    for (const a of links) {
      expect(a).toContain('data-prefetch="false"')
      expect(a).toContain('referrerPolicy="no-referrer"')
    }
  })

  it('the same summary on the Date list is unchanged (default prefetch, no referrer policy)', () => {
    const links = eventLinks(renderToStaticMarkup(<EventSummaryCard event={ev(7)} />))
    expect(links.length).toBeGreaterThanOrEqual(2)
    for (const a of links) {
      expect(a).toContain('data-prefetch="undefined"')
      expect(a).not.toContain('referrerPolicy')
    }
  })

  it('ResultsList passes the flag to the open row\'s summary (Nearest), and not on the Date list', () => {
    const rows = [ev(1), ev(2)]
    const nearest = renderToStaticMarkup(<ResultsList {...base} rows={rows} openId={1} onOpenChange={noop} privateLinks />)
    // the summary's own links (row and compact-card twins): "Open full page" and "See all prices"
    const summaryLinks = [...nearest.matchAll(/(<a [^>]*href="\/conferences\/1[^"]*"[^>]*>)(?:(?!<\/a>).)*?(Open full page|See all)/g)].map((m) => m[1])
    expect(summaryLinks.length).toBeGreaterThanOrEqual(2)
    for (const a of summaryLinks) {
      expect(a).toContain('data-prefetch="false"')
      expect(a).toContain('referrerPolicy="no-referrer"')
    }
    const date = renderToStaticMarkup(<ResultsList {...base} rows={rows} openId={1} onOpenChange={noop} />)
    expect(date).not.toContain('referrerPolicy')
    expect(date).not.toContain('data-prefetch="false"')
  })

  it('nothing on the Nearest path calls the router\'s prefetch (expanding a row included)', () => {
    const root = path.resolve(__dirname, '../../..')
    const files = [
      'components/directory/NearestResults.tsx',
      'components/directory/NearestPlaceCard.tsx',
      'components/directory/ResultsList.tsx',
      'components/directory/EventSummaryCard.tsx',
      'components/domain/EventRow.tsx',
      'components/domain/EventCardCompact.tsx',
    ]
    for (const f of files) {
      const src = readFileSync(path.join(root, f), 'utf8')
      expect(src, f).not.toMatch(/\.prefetch\s*\(/)
      expect(src, f).not.toMatch(/\buseRouter\b/)
    }
  })
})

describe('Nearest page state', () => {
  it('the summary line can take focus (tabIndex -1) and is the live region', () => {
    const html = renderToStaticMarkup(<NearestSummaryLine count={42} placeName="Leeds" onChangePlace={noop} />)
    expect(html).toContain('tabindex="-1"')
    expect(html).toContain('aria-live="polite"')
    expect(html.replace(/<[^>]+>/g, '')).toContain('42 events by distance from Leeds')
  })

  it('choosing or changing the place goes back to page 1', () => {
    const leeds = { lat: 53.8, lon: -1.55, label: 'Leeds' }
    expect(pageAfterPlace(leeds, 3)).toBe(1)
    expect(pageAfterPlace(leeds, 1)).toBeNull()
    expect(pageAfterPlace(null, 3)).toBeNull() // "Change place" opens the picker; the page resets when one is chosen
  })

  it('while Nearest lists events the header counts them, otherwise the server total', () => {
    expect(directoryHeaderTotal(true, 37, 212)).toBe(37)
    expect(directoryHeaderTotal(true, null, 212)).toBe(212) // no place yet: nothing listed by distance
    expect(directoryHeaderTotal(false, 37, 212)).toBe(212)
  })
})
