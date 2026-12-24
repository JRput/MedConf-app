// ATLAS-P2-T2: the directory's Nearest card says the owner's Near me wording (without the Atlas's map sentence: no map
// loads here) and never asks for a location while rendering; the rows get a distance line in the row's meta style;
// the sort menu offers Nearest.
import * as React from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'

vi.mock('@/components/ui/dropdown-menu', async () => {
  const R = await import('react')
  const pass = ({ children }: { children?: React.ReactNode }) => R.createElement(R.Fragment, null, children)
  return {
    DropdownMenu: pass,
    DropdownMenuTrigger: pass,
    DropdownMenuContent: pass,
    DropdownMenuItem: ({ children }: { children?: React.ReactNode }) => R.createElement('div', { role: 'menuitem' }, children),
  }
})

import { NearestPlaceCard } from '@/components/directory/NearestPlaceCard'
import { NearestResults } from '@/components/directory/NearestResults'
import { ResultsList } from '@/components/directory/ResultsList'
import { SortMenu } from '@/components/directory/SortMenu'
import { NEAR_ME_CONSENT, NEAR_ME_TILES } from '@/components/atlas/AtlasNearMe'
import { DEFAULT_FILTERS } from '@/lib/directory-query'
import type { DirectoryEvent } from '@/lib/directory'

const noop = () => {}
const decode = (html: string) => html.replace(/&#x27;/g, "'").replace(/&quot;/g, '"').replace(/&amp;/g, '&')

afterEach(() => vi.unstubAllGlobals())

describe('Nearest place card', () => {
  it('shows the owner\'s wording, without the map-service sentence, and the two choices', () => {
    const html = decode(renderToStaticMarkup(<NearestPlaceCard data={null} dataFailed={false} onChoose={noop} onCancel={noop} />))
    expect(html).toContain(NEAR_ME_CONSENT)
    expect(html).toContain("Use your location to sort events by distance. It's used on this device only and never stored or sent to MediCon.")
    expect(html).not.toContain(NEAR_ME_TILES)
    expect(html).toContain('Use my location')
    expect(html).toContain('Choose a town')
    expect(html).toContain('aria-label="Cancel and sort by date"')
  })

  it('rendering (with or without a place yet) never asks the browser for a location', () => {
    const getCurrentPosition = vi.fn()
    vi.stubGlobal('navigator', { geolocation: { getCurrentPosition } })
    const fetchSpy = vi.fn(() => new Promise(() => {}))
    vi.stubGlobal('fetch', fetchSpy)
    renderToStaticMarkup(<NearestPlaceCard data={null} dataFailed={false} focusOnMount onChoose={noop} onCancel={noop} />)
    const html = renderToStaticMarkup(
      <NearestResults
        filters={{ ...DEFAULT_FILTERS, sort: 'nearest' }}
        place={null}
        units="mi"
        focusCard={false}
        savedIds={new Set()}
        facets={null}
        onToggleSave={noop}
        onPlace={noop}
        onUnits={noop}
        onBackToDate={noop}
        onPage={noop}
        onClearAll={noop}
        onBroadenDate={noop}
        onSignedOut={noop}
      />
    )
    expect(html).toContain('Events near you')
    expect(getCurrentPosition).not.toHaveBeenCalled()
  })
})

const event = (id: number, name: string): DirectoryEvent => ({
  id, name, href: `/conferences/${id}`, specialty: 'Cardiology', eventType: 'conference', isFlagship: false, isOnDemand: false,
  isSoldOut: false, startDate: '2027-03-10', endDate: '2027-03-12', format: 'in_person', city: 'Leeds', region: null, society: 'ESC',
  priceMin: null, priceMax: null, currency: 'GBP', cpdAccredited: false, cpdPoints: null, abstractDeadline: null,
  abstractDeadlineNote: null, abstractOpen: false,
})

describe('distance line on the rows', () => {
  const base = { loading: false, error: null, facets: null, savedIds: new Set<number>(), onClearAll: noop, onBroadenDate: noop, hasDateFilter: false, onRetry: noop }

  it('adds the note above each row and card, in the row\'s meta style', () => {
    const rows = [event(1, 'Leeds Heart Day'), event(2, 'York Update')]
    const html = renderToStaticMarkup(<ResultsList {...base} rows={rows} rowNote={(e) => (e.id === 1 ? 'Under 5 miles away' : 'About 25 miles away')} />)
    expect(html.match(/Under 5 miles away/g)).toHaveLength(2) // row + compact card
    expect(html.match(/About 25 miles away/g)).toHaveLength(2)
    expect(html).toContain('text-[0.8125rem] text-fg-muted">Under 5 miles away')
    expect(html.indexOf('Under 5 miles away')).toBeLessThan(html.indexOf('Leeds Heart Day'))
  })

  it('without a note the list is exactly as before (no wrapper)', () => {
    const rows = [event(1, 'Leeds Heart Day')]
    const html = renderToStaticMarkup(<ResultsList {...base} rows={rows} />)
    expect(html).not.toContain('miles away')
    expect(html).not.toContain('pl-20')
  })
})

describe('sort menu', () => {
  it('offers Nearest', () => {
    const html = renderToStaticMarkup(<SortMenu value="date" hasQuery={false} onChange={noop} />)
    expect(html).toContain('Nearest')
    expect(renderToStaticMarkup(<SortMenu value="nearest" hasQuery={false} onChange={noop} />)).toContain('Sort: Nearest')
  })
})
