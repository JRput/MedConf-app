// Kinetic T4: one dense row + one compact card. Pins the three-line structure, that every fact the row showed
// before is still rendered, the "New" chip rule, and the Save toggle / tab indicator hooks.
import { describe, expect, it } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { EventRow } from '@/components/domain/EventRow'
import { EventCardCompact } from '@/components/domain/EventCardCompact'
import { SaveToggle } from '@/components/domain/SaveToggle'
import { DirectoryTabs } from '@/components/directory/DirectoryTabs'
import type { DirectoryEvent } from '@/lib/directory'

const ev = (over: Partial<DirectoryEvent> = {}): DirectoryEvent => ({
  id: 1, name: 'Palliative Care Congress 2027', href: '/conferences/1', specialty: 'Palliative Medicine', eventType: 'conference',
  isFlagship: false, isOnDemand: false, isSoldOut: false, startDate: '2099-03-11', endDate: '2099-03-12', format: 'in_person',
  city: 'Salford', region: null, society: 'Association for Palliative Medicine', priceMin: 120, priceMax: 254, currency: 'GBP',
  cpdAccredited: true, cpdPoints: 6, abstractDeadline: null, abstractDeadlineNote: null, abstractOpen: false, ...over,
})
const iso = (daysAgo: number) => new Date(Date.now() - daysAgo * 86_400_000).toISOString()
const text = (html: string) => html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ')

describe('EventRow', () => {
  it('renders ONE title (a single layout, not two hidden ones) and keeps every fact', () => {
    const html = renderToStaticMarkup(<EventRow event={ev()} />)
    expect(html.match(/<h3/g)).toHaveLength(1)
    const t = text(html)
    for (const fact of ['Palliative Care Congress 2027', 'Palliative Medicine', 'Salford', '6', 'CPD', 'Conference', 'In person']) {
      expect(t).toContain(fact)
    }
    expect(t).toContain('£120')
  })

  it('title clamps at two lines; society line wraps instead of truncating', () => {
    const html = renderToStaticMarkup(<EventRow event={ev()} />)
    expect(html).toContain('line-clamp-2')
    expect(html).toContain('flex-wrap')
    expect(html).not.toMatch(/class="[^"]*\btruncate\b[^"]*"/)
  })

  it('hover bar is mouse-only and transform-based; the row link has a focus ring', () => {
    const html = renderToStaticMarkup(<EventRow event={ev()} />)
    expect(html).toContain('hover-fine:group-hover:scale-y-100')
    expect(html).toContain('scale-y-0')
    expect(html).toContain('focus-visible:ring-2')
    expect(html).not.toContain('transition-all')
  })

  it('shows a clay "New" chip only when createdAt is within 7 days', () => {
    expect(renderToStaticMarkup(<EventRow event={{ ...ev(), createdAt: iso(2) }} />)).toContain('>New<')
    expect(renderToStaticMarkup(<EventRow event={{ ...ev(), createdAt: iso(20) }} />)).not.toContain('>New<')
    expect(renderToStaticMarkup(<EventRow event={ev()} />)).not.toContain('>New<')
  })
})

describe('EventCardCompact', () => {
  it('carries the same facts and the same New rule as the row', () => {
    const html = renderToStaticMarkup(<EventCardCompact event={{ ...ev(), createdAt: iso(1) }} />)
    const t = text(html)
    for (const fact of ['Palliative Care Congress 2027', 'Association for Palliative Medicine', 'Palliative Medicine', 'Salford', 'CPD', 'New', '£120']) {
      expect(t).toContain(fact)
    }
    expect(renderToStaticMarkup(<EventCardCompact event={ev()} />)).not.toContain('>New<')
  })
})

describe('SaveToggle', () => {
  it('has press feedback and animates the fill with a class, not an attribute', () => {
    const off = renderToStaticMarkup(<SaveToggle saved={false} label="X" />)
    const on = renderToStaticMarkup(<SaveToggle saved label="X" />)
    expect(off).toContain('press')
    expect(off).toContain('fill-transparent')
    expect(on).toContain('fill-current')
    expect(on).toContain('aria-pressed="true"')
  })
})

describe('DirectoryTabs', () => {
  it('server HTML keeps a visible active state before the indicator is placed', () => {
    const html = renderToStaticMarkup(<DirectoryTabs value="all" onChange={() => {}} />)
    expect(html).toContain('All events')
    expect(html).toContain('For you')
    expect(html).toContain('data-state="active"')
    expect(html).toContain('data-tab-indicator')
    expect(html).toContain('opacity-0') // hidden until measured
  })
})
