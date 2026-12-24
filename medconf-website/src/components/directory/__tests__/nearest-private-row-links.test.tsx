// F-ATLAS-P2 #1 (with the domain patch): the Nearest rows' own links (title link of an expandable row / card, and the
// whole-row overlay link of a plain one) are never prefetched and carry no Referer; the Date list's are unchanged.
import * as React from 'react'
import { describe, expect, it, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'

vi.mock('next/link', async () => {
  const R = await import('react')
  return {
    default: ({ href, prefetch, referrerPolicy, children, ...rest }: { href: string; prefetch?: boolean | null; referrerPolicy?: string; children?: React.ReactNode }) =>
      R.createElement('a', { href, 'data-prefetch': String(prefetch), ...(referrerPolicy ? { referrerPolicy } : {}), ...rest }, children),
  }
})

import { ResultsList } from '@/components/directory/ResultsList'
import { EventRow } from '@/components/domain/EventRow'
import { EventCardCompact } from '@/components/domain/EventCardCompact'
import type { DirectoryEvent } from '@/lib/directory'

const ev = (id: number): DirectoryEvent => ({
  id, name: `Event ${id}`, href: `/conferences/${id}`, specialty: 'Cardiology', eventType: 'conference', isFlagship: false,
  isOnDemand: false, isSoldOut: false, startDate: '2099-03-10', endDate: '2099-03-12', format: 'in_person', city: 'Leeds',
  region: null, society: null, priceMin: 120, priceMax: 300, currency: 'GBP', cpdAccredited: false, cpdPoints: null,
  abstractDeadline: null, abstractDeadlineNote: null, abstractOpen: false,
})
const eventLinks = (html: string) => [...html.matchAll(/<a [^>]*href="\/conferences\/\d+[^"]*"[^>]*>/g)].map((m) => m[0])
const noop = () => {}
const base = { loading: false, error: null, facets: null, savedIds: new Set<number>(), onClearAll: noop, onBroadenDate: noop, hasDateFilter: false, onRetry: noop }

describe('Nearest rows: every event-page link is private', () => {
  it('expandable rows and cards (title links + the open summary)', () => {
    const html = renderToStaticMarkup(<ResultsList {...base} rows={[ev(1), ev(2)]} openId={1} onOpenChange={noop} privateLinks />)
    const links = eventLinks(html)
    expect(links.length).toBeGreaterThanOrEqual(6) // 2 rows + 2 cards title links, + the open summary's links
    for (const a of links) {
      expect(a).toContain('data-prefetch="false"')
      expect(a).toContain('referrerPolicy="no-referrer"')
    }
  })

  it('plain rows and cards (the whole-row overlay link)', () => {
    for (const html of [renderToStaticMarkup(<EventRow event={ev(3)} privateLink />), renderToStaticMarkup(<EventCardCompact event={ev(3)} privateLink />)]) {
      const links = eventLinks(html)
      expect(links).toHaveLength(1)
      expect(links[0]).toContain('data-prefetch="false"')
      expect(links[0]).toContain('referrerPolicy="no-referrer"')
    }
  })

  it('the Date list is unchanged', () => {
    const html = renderToStaticMarkup(<ResultsList {...base} rows={[ev(1), ev(2)]} openId={1} onOpenChange={noop} />)
    for (const a of eventLinks(html)) {
      expect(a).toContain('data-prefetch="undefined"')
      expect(a).not.toContain('referrerPolicy')
    }
  })
})
