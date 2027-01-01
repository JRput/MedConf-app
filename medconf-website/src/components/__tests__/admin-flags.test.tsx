import { beforeEach, describe, expect, it, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { parseFlags } from '@/lib/admin/flags'

const h = vi.hoisted(() => ({
  isAdmin: null as boolean | null,
  flags: { flags: [] as unknown[], loading: false, error: null as string | null, refresh: vi.fn(), setStatus: vi.fn() },
  useEventFlags: vi.fn(),
  store: { isAdmin: null as boolean | null, flaggedEvents: new Set<number>(), flaggedSocieties: new Set<string>(), restricted: new Map() },
}))

vi.mock('@/hooks/useIsAdmin', () => ({ useIsAdmin: () => h.isAdmin }))
vi.mock('@/hooks/useEventFlags', () => ({
  useEventFlags: (status: string) => {
    h.useEventFlags(status)
    return h.flags
  },
}))
// The list icons read one shared store; static rendering uses its server snapshot, so the test drives that.
vi.mock('@/lib/admin/flag-store', () => ({
  flagStore: { subscribe: () => () => {}, getSnapshot: () => h.store, getServerSnapshot: () => h.store, submit: vi.fn() },
}))

import FlagsPage from '@/app/admin/flags/page'
import { FlagEventButton, FlagSocietyButton } from '@/components/admin/FlagEventButton'
import { FlagIcon } from '@/components/admin/FlagIcon'
import { EventRow } from '@/components/domain/EventRow'
import type { DirectoryEvent } from '@/lib/directory'

const EVENT = {
  id: 42, name: 'Test Congress', href: '/conferences/42', startDate: '2027-03-01', endDate: null, society: 'RCEM', specialty: null,
} as unknown as DirectoryEvent

const row = (id: number, source: number, fields: string[], extra: Record<string, unknown> = {}) => ({
  id, conference_id: 100 + id, fields, note: null, status: 'open', resolution_note: null,
  created_at: `2026-12-15T1${id}:00:00Z`, resolved_at: null, conference_name: `Event ${id}`, start_date: '2027-03-01',
  archived: false, source_url: 'https://example.org/e', source_id: source, source_name: `Source ${source}`, society: `S${source}`, ...extra,
})

beforeEach(() => {
  h.isAdmin = true
  h.store = { isAdmin: true, flaggedEvents: new Set(), flaggedSocieties: new Set(), restricted: new Map() }
  h.flags = { flags: [], loading: false, error: null, refresh: vi.fn(), setStatus: vi.fn() }
  h.useEventFlags.mockReset()
})

describe('flag controls are admin-only', () => {
  it('render nothing for signed-out users, normal users, or while the check loads', () => {
    for (const v of [false, null]) {
      h.store = { isAdmin: v, flaggedEvents: new Set([1]), flaggedSocieties: new Set(['RCEM']), restricted: new Map() }
      expect(renderToStaticMarkup(<FlagEventButton conferenceId={1} conferenceName="X" />)).toBe('')
      expect(renderToStaticMarkup(<FlagSocietyButton society="RCEM" name="RCEM" />)).toBe('')
      expect(renderToStaticMarkup(<FlagIcon kind="event" conferenceId={1} name="X" />)).toBe('')
      expect(renderToStaticMarkup(<FlagIcon kind="society" society="RCEM" name="RCEM" />)).toBe('')
    }
  })

  it('an event row has no flag control for a normal user', () => {
    h.store = { isAdmin: false, flaggedEvents: new Set(), flaggedSocieties: new Set(), restricted: new Map() }
    const html = renderToStaticMarkup(<EventRow event={EVENT} />)
    expect(html).not.toMatch(/Flag/i)
  })

  it('an event row shows the flag icon to admins, filled when already flagged', () => {
    h.store = { isAdmin: true, flaggedEvents: new Set([42]), flaggedSocieties: new Set(), restricted: new Map() }
    const html = renderToStaticMarkup(<EventRow event={EVENT} />)
    expect(html).toContain('aria-label="Flagged. Flag again: Test Congress"')
    h.store = { isAdmin: true, flaggedEvents: new Set(), flaggedSocieties: new Set(), restricted: new Map() }
    expect(renderToStaticMarkup(<EventRow event={EVENT} />)).toContain('aria-label="Flag: Test Congress"')
  })

  it('not-scrapable icon: admins only, only on affected events', () => {
    const aua = { ...EVENT, sourceId: 105 } as DirectoryEvent
    expect(renderToStaticMarkup(<EventRow event={aua} />)).toContain('aria-label="Not scrapable:')
    expect(renderToStaticMarkup(<EventRow event={{ ...EVENT, sourceId: 60 } as DirectoryEvent} />)).not.toContain('scrapable')
    expect(renderToStaticMarkup(<EventRow event={{ ...EVENT, id: 3617, sourceId: 60 } as DirectoryEvent} />)).toContain('Partly not scrapable:')
    for (const v of [false, null]) {
      h.store = { isAdmin: v, flaggedEvents: new Set(), flaggedSocieties: new Set(), restricted: new Map() }
      expect(renderToStaticMarkup(<EventRow event={aua} />)).not.toContain('scrapable')
    }
  })

  it('society icon for admins, never on the Community group', () => {
    expect(renderToStaticMarkup(<FlagIcon kind="society" society="RCEM" name="Royal College of Emergency Medicine" />)).toContain(
      'Flag: whole society Royal College of Emergency Medicine'
    )
    expect(renderToStaticMarkup(<FlagIcon kind="society" society="Community" name="Community" />)).toBe('')
    expect(renderToStaticMarkup(<FlagSocietyButton society="Community" name="Community" />)).toBe('')
  })

  it('event page button shows to admins with an open-flag link', () => {
    h.store = { isAdmin: true, flaggedEvents: new Set([1]), flaggedSocieties: new Set(), restricted: new Map() }
    const html = renderToStaticMarkup(<FlagEventButton conferenceId={1} conferenceName="X" />)
    expect(html).toContain('Flag for review')
    expect(html).toContain('Has an open flag')
    expect(renderToStaticMarkup(<FlagSocietyButton society="RCEM" name="RCEM" />)).toContain('Flag whole society')
  })
})

describe('/admin/flags page', () => {
  it('is admins only', () => {
    h.isAdmin = false
    const html = renderToStaticMarkup(<FlagsPage />)
    expect(html).toContain('Admins only')
    expect(h.useEventFlags).not.toHaveBeenCalled()
  })

  it('groups open flags by source with field counts and notes', () => {
    h.flags.flags = parseFlags([
      row(1, 17, ['pricing'], { note: 'Standard fee is £450' }),
      row(2, 17, ['pricing', 'venue']),
      row(3, 30, ['description']),
    ])
    const html = renderToStaticMarkup(<FlagsPage />)
    expect(h.useEventFlags).toHaveBeenCalledWith('open')
    expect(html).toContain('3 flags across 2 societies')
    expect(html.indexOf('S17')).toBeLessThan(html.indexOf('S30'))
    expect(html).toContain('Pricing 2, Venue / location 1')
    expect(html).toContain('Standard fee is £450')
    expect(html).toContain('href="/conferences/101"')
    expect(html).toContain('Mark fixed')
  })

  it('shows a whole-society flag at the top of its group with its sources', () => {
    h.flags.flags = parseFlags([
      row(1, 6, ['pricing'], { society: 'RCEM', source_name: 'RCEM events' }),
      row(2, 0, ['pricing'], { kind: 'society', conference_id: null, flag_society: 'RCEM', society: 'RCEM', source_id: null, source_name: null, society_sources: ['6 RCEM events', '8 RCEM courses'], note: 'most prices missing' }),
    ])
    const html = renderToStaticMarkup(<FlagsPage />)
    expect(html).toContain('Whole society')
    expect(html.indexOf('Whole society')).toBeLessThan(html.indexOf('Event 1'))
    expect(html).toContain('Sources: #6 RCEM events · #8 RCEM courses')
    expect(html).toContain('most prices missing')
  })

  it('shows a plain error', () => {
    h.flags.error = 'Flags are not set up in the database yet.'
    expect(renderToStaticMarkup(<FlagsPage />)).toContain('not set up')
  })
})
