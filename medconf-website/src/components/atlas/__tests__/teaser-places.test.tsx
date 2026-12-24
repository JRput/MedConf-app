// F-ATLAS-P2 #3, #7, #9, #10 (review R-P2 M2, L5–L7): the teaser's Places list (the keyboard / screen-reader route to
// every place), its "List places" button in the teaser's map controls only, the pin hint that says what a click does,
// the Atlas top bar's single way back to the directory, and the teaser header that fits down to 320 px.
import * as React from 'react'
import { describe, expect, it, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'

vi.mock('next/link', async () => {
  const R = await import('react')
  return {
    default: ({ href, children, prefetch, ...rest }: { href: string; prefetch?: boolean; children?: React.ReactNode }) =>
      R.createElement('a', { href, 'data-prefetch': String(prefetch), ...rest }, children),
  }
})

import { AtlasTeaserPlaces } from '@/components/atlas/AtlasTeaserPlaces'
import { AtlasControls } from '@/components/atlas/AtlasControls'
import { AtlasTopBar } from '@/components/atlas/AtlasTopBar'
import { AtlasTeaserTopBar } from '@/components/atlas/AtlasTeaserParts'
import { parseAtlasPreview, teaserPlaceList, teaserPlacements, teaserTipHint, upcomingEvents } from '@/lib/atlas/teaser'
import { directoryHref } from '@/lib/atlas/url'
import { DEFAULT_FILTERS } from '@/lib/directory-query'

const preview = parseAtlasPreview({
  places: [
    { city: 'Paris', country: 'France', lat: 48.86, lon: 2.35, n: 1 },
    { city: 'London', country: 'United Kingdom', lat: 51.51, lon: -0.13, n: 297 },
    { city: 'Leeds', country: 'United Kingdom', lat: 53.8, lon: -1.55, n: 12 },
    { city: 'Bath', country: 'United Kingdom', lat: 51.38, lon: -2.36, n: 12 },
    { city: 'East Malling', country: null, lat: 51.29, lon: 0.44, n: 2 },
  ],
  placed: 320,
  online: 5,
  unplaced: 0,
})!
const placements = teaserPlacements(preview)
const noop = () => {}

describe('teaser Places list (pure)', () => {
  it('every place, most events first; equal counts by city name', () => {
    const list = teaserPlaceList(placements)
    expect(list.map((p) => p.city)).toEqual(['London', 'Bath', 'Leeds', 'East Malling', 'Paris'])
    expect(list.reduce((s, p) => s + p.n, 0)).toBe(placements.pinTotal)
  })

  it('names each place "<City>, <Country>, <n> upcoming events" (singular for one, city alone without a country)', () => {
    const byCity = new Map(teaserPlaceList(placements).map((p) => [p.city, p.label]))
    expect(byCity.get('London')).toBe('London, United Kingdom, 297 upcoming events')
    expect(byCity.get('Paris')).toBe('Paris, France, 1 upcoming event')
    expect(byCity.get('East Malling')).toBe('East Malling, 2 upcoming events')
    expect(upcomingEvents(1234)).toBe('1,234 upcoming events')
  })

  it('the pin hint says what a click leads to', () => {
    expect(teaserTipHint(1)).toBe('Sign in to see it')
    expect(teaserTipHint(297)).toBe('Sign in to see them')
  })
})

describe('teaser Places list (rendered)', () => {
  const render = (open: boolean, activeKey: string | null = null) =>
    renderToStaticMarkup(
      <AtlasTeaserPlaces id="places" open={open} instant={false} items={teaserPlaceList(placements)} activeKey={activeKey} titleRef={{ current: null }} onPick={noop} onClose={noop} />
    )

  it('a button per place with its full name, largest first, and a focusable title', () => {
    const html = render(true)
    const labels = [...html.matchAll(/<button[^>]*aria-label="([^"]+)"/g)].map((m) => m[1])
    expect(labels[0]).toBe('Close the list of places')
    expect(labels.slice(1)).toEqual([
      'London, United Kingdom, 297 upcoming events',
      'Bath, United Kingdom, 12 upcoming events',
      'Leeds, United Kingdom, 12 upcoming events',
      'East Malling, 2 upcoming events',
      'Paris, France, 1 upcoming event',
    ])
    expect(html).toMatch(/<h2[^>]*tabindex="-1"[^>]*>Places<\/h2>/)
    expect(html).toContain('5 places, most events first')
    expect(html).toContain('data-state="open"')
    // places and counts only
    expect(html).not.toMatch(/[Aa]bstract|£|CPD|href=/)
  })

  it('closed: inert and hidden from the tab order; the open card\'s place is marked', () => {
    expect(render(false)).toMatch(/<section[^>]*inert=""[^>]*data-state="closed"/)
    expect(render(true, 'p1')).toMatch(/aria-current="true"[^>]*>(?:(?!<\/button>).)*London/)
  })
})

describe('map controls', () => {
  const props = { dark: false, onZoomIn: noop, onZoomOut: noop, onReset: noop, onTheme: noop }

  it('the teaser has "List places" in the list button\'s slot, controlling the list', () => {
    const html = renderToStaticMarkup(<AtlasControls teaser {...props} placesOpen={false} placesId="places" onPlaces={noop} />)
    expect(html).toMatch(/aria-label="List places"[^>]*aria-expanded="false"[^>]*aria-controls="places"/)
    expect(html).not.toContain('List the events in view')
    expect(html).not.toContain('Near me')
  })

  it('signed in: unchanged (events-in-view list, no Places button)', () => {
    const html = renderToStaticMarkup(<AtlasControls {...props} onList={noop} onNearMe={noop} />)
    expect(html).toContain('List the events in view')
    expect(html).toContain('Near me')
    expect(html).not.toContain('List places')
  })
})

describe('Atlas top bar: one way back to the directory, with the filters', () => {
  it('"← Directory" carries the current filters and there is no second "List" link', () => {
    const filters = { ...DEFAULT_FILTERS, specialty: ['oncology'], abstractsOpen: true }
    const href = directoryHref(filters)
    const html = renderToStaticMarkup(
      <AtlasTopBar filters={filters} facets={null} directoryHref={href} search={null} onPatch={noop} onCountriesChanged={noop} onOpenDrawer={noop} drawerCount={0} />
    )
    const toDirectory = [...html.matchAll(/<a [^>]*href="([^"]*)"/g)].map((m) => m[1]).filter((h) => h.startsWith('/conferences'))
    expect(toDirectory).toEqual([href.replace(/&/g, '&amp;')])
    expect(href).toContain('specialty=oncology')
    expect(html.replace(/<[^>]+>/g, ' ')).not.toMatch(/\bList\b/)
  })
})

describe('teaser header at 320 px', () => {
  it('below 360 px the wordmark gives way so Sign in and Create account both fit', () => {
    const html = renderToStaticMarkup(<AtlasTeaserTopBar signInHref="/auth/login?next=%2Fatlas" signUpHref="/auth/signup?next=%2Fatlas" />)
    expect(html).toContain('max-[359px]:[&amp;_.logo-word]:hidden')
    expect(html).toContain('>Sign in<')
    expect(html).toContain('Create account')
  })
})
