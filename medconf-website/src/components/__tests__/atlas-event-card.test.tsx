// ATLAS-B2: the Atlas event card's actions are the site's real ones. Save goes through the page's single useSaved
// toggle, Add to calendar is the shared CalendarMenu fed by googleCalendarUrlForEvent / downloadIcsFeed (as the
// directory card), Open is the event page. Node environment: the Radix menu is swapped for passthrough elements
// (as in add-to-calendar-menu.test.tsx) and the hook-free card view is walked as an element tree to fire handlers.
import * as React from 'react'
import { describe, expect, it, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'

vi.mock('@/components/ui/dropdown-menu', async () => {
  const R = await import('react')
  const pass = ({ children }: { children?: React.ReactNode }) => R.createElement(R.Fragment, null, children)
  return {
    DropdownMenu: pass,
    DropdownMenuTrigger: pass,
    DropdownMenuContent: pass,
    DropdownMenuItem: ({ children, asChild }: { children?: React.ReactNode; asChild?: boolean }) =>
      asChild ? R.createElement(R.Fragment, null, children) : R.createElement('div', { role: 'menuitem' }, children),
  }
})

const downloads: { events: { id: number; name: string }[]; filename: string }[] = []
vi.mock('@/lib/ics', async (orig) => {
  const real = await orig<typeof import('@/lib/ics')>()
  return {
    ...real,
    downloadIcsFeed: (events: { id: number; name: string }[], filename: string) => {
      downloads.push({ events, filename })
    },
  }
})

import Link from 'next/link'
import { AtlasCardContext, AtlasEventCard, AtlasEventCardView, type AtlasCardContextValue } from '@/components/atlas/AtlasEventCard'
import { CalendarMenu } from '@/components/event/AddToCalendarMenu'
import { compactAtlas, decodeAtlas } from '@/lib/atlas/data'
import { GENERATED, ev, raw, session } from '@/lib/atlas/__tests__/fixture'

const conf = ev({ name: 'European Heart Congress 2027', at: 'paris', start: '2027-01-20', end: '2027-01-22', abstractOpen: true, abstractDeadline: '2026-12-30', format: 'hybrid' })
const course = ev({ name: 'Airway Skills', at: 'leeds', type: 'course', start: '2027-02-01', end: '2027-06-30', abstractOpen: false })
const data = decodeAtlas(compactAtlas(raw([conf, course], [session(course.id, 'london', '2027-03-05')])), GENERATED)

function ctx(over: Partial<AtlasCardContextValue> = {}): AtlasCardContextValue {
  return { data, today: GENERATED, units: 'mi', isSaved: () => false, toggleSave: vi.fn(), ...over }
}

type El = React.ReactElement<Record<string, unknown>>
function walk(node: React.ReactNode, out: El[] = []): El[] {
  if (Array.isArray(node)) node.forEach((n) => walk(n, out))
  else if (React.isValidElement(node)) {
    out.push(node as El)
    walk((node as El).props.children as React.ReactNode, out)
  }
  return out
}

describe('Atlas event card actions', () => {
  it('Save calls the page\'s single save toggle with the event id, and says Saved when saved', () => {
    const toggleSave = vi.fn()
    const tree = walk(AtlasEventCardView({ ...ctx({ toggleSave }), eventIdx: 0 }))
    const save = tree.find((e) => e.type === 'button' && 'aria-pressed' in e.props)!
    expect(save.props['aria-pressed']).toBe(false)
    ;(save.props.onClick as () => void)()
    expect(toggleSave).toHaveBeenCalledWith(conf.id)

    const savedTree = walk(AtlasEventCardView({ ...ctx({ isSaved: (id) => id === conf.id }), eventIdx: 0 }))
    const saved = savedTree.find((e) => e.type === 'button' && 'aria-pressed' in e.props)!
    expect(saved.props['aria-pressed']).toBe(true)
    expect(renderToStaticMarkup(AtlasEventCardView({ ...ctx({ isSaved: () => true }), eventIdx: 0 }))).toContain('Saved')
  })

  it('Add to calendar is the shared CalendarMenu: Google link for the event, .ics download of this event', () => {
    downloads.length = 0
    const tree = walk(AtlasEventCardView({ ...ctx(), eventIdx: 0 }))
    const menu = tree.find((e) => e.type === CalendarMenu)!
    expect(menu).toBeTruthy()
    const google = String(menu.props.google)
    expect(google).toMatch(/^https:\/\/calendar\.google\.com\/calendar\/render\?/)
    expect(decodeURIComponent(google)).toContain(`/conferences/${conf.id}`)
    ;(menu.props.onDownload as () => void)()
    expect(downloads).toHaveLength(1)
    expect(downloads[0].events.map((e) => e.id)).toEqual([conf.id])
    expect(downloads[0].filename).toBe('european-heart-congress-2027.ics')
  })

  it('Open goes to the event page', () => {
    const tree = walk(AtlasEventCardView({ ...ctx(), eventIdx: 0 }))
    const open = tree.find((e) => e.type === Link)!
    expect(open.props.href).toBe(`/conferences/${conf.id}?from=atlas`)
  })

  it('Open is never prefetched and sends no Referer, in every list (F-A8 H1: Near me lists the nearest events)', () => {
    for (const miles of [null, 3]) {
      const tree = walk(AtlasEventCardView({ ...ctx(), eventIdx: 0, miles }))
      const links = tree.filter((e) => e.type === Link)
      expect(links).toHaveLength(1)
      expect(links[0].props.prefetch).toBe(false)
      expect(links[0].props.referrerPolicy).toBe('no-referrer')
    }
    const html = renderToStaticMarkup(
      <AtlasCardContext.Provider value={ctx()}>
        <AtlasEventCard eventIdx={0} miles={3} compact />
      </AtlasCardContext.Provider>
    )
    expect(html).toMatch(new RegExp(`<a [^>]*href="/conferences/${conf.id}\\?from=atlas"[^>]*referrerPolicy="no-referrer"|<a [^>]*referrerPolicy="no-referrer"[^>]*href="/conferences/${conf.id}`, 'i'))
  })

  it('renders the approved content: dates, type, abstract status in words, format, actions', () => {
    const html = renderToStaticMarkup(
      <AtlasCardContext.Provider value={ctx()}>
        <AtlasEventCard eventIdx={0} placeKey={data.places[data.events[0].place!].key} compact />
      </AtlasCardContext.Provider>
    )
    expect(html).toContain('European Heart Congress 2027')
    expect(html).toContain('Abstracts close in 7 days')
    expect(html).toContain('Hybrid')
    expect(html).toMatch(/Conference/i)
    for (const t of ['Save', 'Add to calendar', 'Google Calendar', 'Apple Calendar', 'Download .ics', 'Open']) expect(html).toContain(t)
  })

  it('a course listed in a session town shows its next session there, and distance when Near me is on', () => {
    const london = data.sessions[0].place
    const html = renderToStaticMarkup(
      <AtlasCardContext.Provider value={ctx()}>
        <AtlasEventCard eventIdx={1} placeKey={data.places[london].key} miles={3} />
      </AtlasCardContext.Provider>
    )
    expect(html).toContain('Next session here 5 Mar 2027')
    expect(html).toContain('under 5 miles')
    expect(html).toContain('No abstract information')
  })

  it('makes no request of its own (no fetch, no data hook in the card)', async () => {
    const { readFileSync } = await import('node:fs')
    const { join } = await import('node:path')
    const src = readFileSync(join(__dirname, '..', 'atlas', 'AtlasEventCard.tsx'), 'utf8')
    expect(src).not.toMatch(/fetch\(|useSaved\(|createSupabaseClient/)
  })
})
