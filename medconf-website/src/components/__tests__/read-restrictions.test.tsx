import { beforeEach, describe, expect, it, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { parseReadRestrictions } from '@/lib/admin/read-restrictions'

const h = vi.hoisted(() => ({ store: {} as Record<string, unknown> }))
vi.mock('@/lib/admin/flag-store', () => ({
  flagStore: { subscribe: () => () => {}, getSnapshot: () => h.store, getServerSnapshot: () => h.store },
}))

import { NotScrapableIcon } from '@/components/admin/NotScrapableIcon'
import { RestrictedSourceList } from '@/components/admin/RestrictedSourceList'

const ROWS = [
  { source_id: 525, kind: 'copying', reason: 'Copying needs written permission.', decided: 'Added by your decision of 1 January 2027', checked_on: '2027-01-01', scraper_sources: { source_name: 'MSE NHS Events', base_url: 'https://www.mse.nhs.uk/x' } },
  { source_id: 50, kind: 'robots', reason: 'The terms ban robots.', decided: null, checked_on: '2027-01-01', scraper_sources: null },
  { source_id: 7, kind: 'unknown', reason: 'x' },
]
const icon = (sourceId: number | null) => renderToStaticMarkup(<NotScrapableIcon sourceId={sourceId} conferenceId={1} showLabel />)

beforeEach(() => {
  h.store = { isAdmin: true, flaggedEvents: new Set(), flaggedSocieties: new Set(), restricted: parseReadRestrictions(ROWS) }
})

describe('sources read although their rules restrict it', () => {
  it('reads the admin table and skips what it does not know', () => {
    const got = parseReadRestrictions(ROWS)
    expect([...got.keys()]).toEqual([525, 50])
    expect(got.get(525)).toMatchObject({ name: 'MSE NHS Events', site: 'mse.nhs.uk' })
    expect(got.get(50)).toMatchObject({ name: 'Source 50', site: '' })
    expect(parseReadRestrictions(null).size).toBe(0)
  })

  it('marks their events for the admin, with the reason', () => {
    expect(icon(525)).toContain('Not scrapable: Copying needs written permission.')
    expect(icon(1)).toBe('')
    expect(icon(null)).toBe('')
  })

  it('shows nothing to anyone else', () => {
    h.store = { ...h.store, isAdmin: false }
    expect(icon(525)).toBe('')
    h.store = { ...h.store, isAdmin: null }
    expect(icon(525)).toBe('')
  })

  it('keeps the entry of the fixed list first', () => {
    h.store = { ...h.store, restricted: parseReadRestrictions([{ ...ROWS[0], source_id: 105 }]) }
    expect(icon(105)).toContain('AUA content may not be used')
  })

  it('lists them with their reason on the sources page', () => {
    const html = renderToStaticMarkup(<RestrictedSourceList rows={[]} />)
    expect(html).toContain('MSE NHS Events')
    expect(html).toContain('Added by your decision of 1 January 2027')
    expect(html).toContain('the rules ban automated reading or AI')
  })
})
