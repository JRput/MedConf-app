import { beforeEach, describe, expect, it, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { parseFlags } from '@/lib/admin/flags'

const h = vi.hoisted(() => ({
  isAdmin: null as boolean | null,
  flags: { flags: [] as unknown[], loading: false, error: null as string | null, refresh: vi.fn(), setStatus: vi.fn() },
  useEventFlags: vi.fn(),
  useFlagEvent: vi.fn(),
  openCount: 0 as number | null,
}))

vi.mock('@/hooks/useIsAdmin', () => ({ useIsAdmin: () => h.isAdmin }))
vi.mock('@/hooks/useEventFlags', () => ({
  useEventFlags: (status: string) => {
    h.useEventFlags(status)
    return h.flags
  },
  useFlagEvent: (id: number) => {
    h.useFlagEvent(id)
    return { openCount: h.openCount, submit: vi.fn() }
  },
}))

import FlagsPage from '@/app/admin/flags/page'
import { FlagEventButton } from '@/components/admin/FlagEventButton'

const row = (id: number, source: number, fields: string[], extra: Record<string, unknown> = {}) => ({
  id, conference_id: 100 + id, fields, note: null, status: 'open', resolution_note: null,
  created_at: `2026-12-15T1${id}:00:00Z`, resolved_at: null, conference_name: `Event ${id}`, start_date: '2027-03-01',
  archived: false, source_url: 'https://example.org/e', source_id: source, source_name: `Source ${source}`, society: null, ...extra,
})

beforeEach(() => {
  h.isAdmin = true
  h.openCount = 0
  h.flags = { flags: [], loading: false, error: null, refresh: vi.fn(), setStatus: vi.fn() }
  h.useEventFlags.mockReset()
  h.useFlagEvent.mockReset()
})

describe('FlagEventButton', () => {
  it('renders nothing and reads nothing for non-admins or while loading', () => {
    for (const v of [false, null]) {
      h.isAdmin = v
      expect(renderToStaticMarkup(<FlagEventButton conferenceId={1} conferenceName="X" />)).toBe('')
    }
    expect(h.useFlagEvent).not.toHaveBeenCalled()
  })

  it('shows the button and the open-flag count to admins', () => {
    h.openCount = 2
    const html = renderToStaticMarkup(<FlagEventButton conferenceId={1} conferenceName="X" />)
    expect(html).toContain('Flag for review')
    expect(html).toContain('2 open flags')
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
    expect(html).toContain('3 flags across 2 sources')
    expect(html.indexOf('Source 17')).toBeLessThan(html.indexOf('Source 30'))
    expect(html).toContain('Pricing 2, Venue / location 1')
    expect(html).toContain('Standard fee is £450')
    expect(html).toContain('href="/conferences/101"')
    expect(html).toContain('Mark fixed')
  })

  it('shows a plain error', () => {
    h.flags.error = 'Flags are not set up in the database yet.'
    expect(renderToStaticMarkup(<FlagsPage />)).toContain('not set up')
  })
})
