import { beforeEach, describe, expect, it, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { parseSourceHealth } from '@/lib/admin/source-health'
import { RESTRICTED_SOURCES } from '@/lib/admin/restricted-sources'

const h = vi.hoisted(() => ({
  isAdmin: null as boolean | null,
  health: { rows: [] as unknown[], loading: false, error: null as string | null, refresh: vi.fn() },
  useSourceHealth: vi.fn(),
}))

vi.mock('@/hooks/useIsAdmin', () => ({ useIsAdmin: () => h.isAdmin }))
vi.mock('@/hooks/useSourceHealth', () => ({
  useSourceHealth: (enabled?: boolean) => {
    h.useSourceHealth(enabled)
    return h.health
  },
}))

import SourceHealthPage from '@/app/admin/sources/page'

const row = (id: number, rag: string, over: Record<string, unknown> = {}) => ({
  source_id: id, source_name: `Source ${id}`, society: `SOC${id}`, is_active: true, run_date: '2026-12-08', rag,
  payload: { last_run: { status: 'success' }, live_events: 12, freshness: { median: 1, max: 4, oldest_id: 5 }, accuracy: { accuracy: 91, fields: {} }, contradictions: { open: 2 }, descriptions: { good_pct: 80 }, ai: { due: 3, done: 9, deferred: 0 } },
  ...over,
})

beforeEach(() => {
  h.isAdmin = true
  h.health = { rows: [], loading: false, error: null, refresh: vi.fn() }
  h.useSourceHealth.mockReset()
})

describe('/admin/sources page gate and states', () => {
  it('while the admin check loads: skeleton only, no data call', () => {
    h.isAdmin = null
    const html = renderToStaticMarkup(<SourceHealthPage />)
    expect(html).not.toContain('Source health')
    expect(h.useSourceHealth).not.toHaveBeenCalled()
  })

  it('non-admin: "Admins only" and the data is never requested', () => {
    h.isAdmin = false
    const html = renderToStaticMarkup(<SourceHealthPage />)
    expect(html).toContain('Admins only')
    expect(html).not.toContain('Source 1')
    expect(h.useSourceHealth).not.toHaveBeenCalled()
  })

  it('admin: loading skeleton', () => {
    h.health = { ...h.health, loading: true }
    const html = renderToStaticMarkup(<SourceHealthPage />)
    expect(html).toContain('aria-busy')
    expect(html).toContain('Source health')
  })

  it('admin: error state shows the message in an alert', () => {
    h.health = { ...h.health, error: 'The source health report is not available yet.' }
    const html = renderToStaticMarkup(<SourceHealthPage />)
    expect(html).toContain('role="alert"')
    expect(html).toContain('not available yet')
  })

  it('admin: offers the list of sites that do not allow automated readers', () => {
    expect(renderToStaticMarkup(<SourceHealthPage />)).toContain(`Not allowed (${RESTRICTED_SOURCES.length})`)
  })

  it('admin: empty state', () => {
    const html = renderToStaticMarkup(<SourceHealthPage />)
    expect(html).toContain('No health data yet')
  })

  it('admin: the table has a flagged-values column and highlights sources with values flagged 7+ days', () => {
    h.health = { ...h.health, rows: parseSourceHealth([row(1, 'amber', { payload: { live_events: 3, flags: { open: 2, over_7d: 1, examples: [], note: null } } }), row(2, 'green')]) }
    const html = renderToStaticMarkup(<SourceHealthPage />)
    expect(html).toContain('Flagged 7 d+ / open')
    expect(html).toContain('1 / 2')
    expect(html).toContain('text-warn-text')
  })

  it('admin: table with badges, worst first, and a directory link per source', () => {
    h.health = { ...h.health, rows: parseSourceHealth([row(1, 'green'), row(2, 'red'), row(3, 'amber'), row(4, null as unknown as string, { is_active: false })]) }
    const html = renderToStaticMarkup(<SourceHealthPage />)
    expect(html).toContain('data-rag="red"')
    expect(html).toContain('data-rag="amber"')
    expect(html).toContain('data-rag="green"')
    expect(html).toContain('data-rag="grey"')
    expect(html).toContain('href="/conferences?society=SOC2"')
    expect(html).toContain('Inactive')
    // Red source appears before the green one in the table (default sort = worst first).
    expect(html.indexOf('Source 2')).toBeLessThan(html.indexOf('Source 1'))
    // Sortable headers announce their state; the table scrolls only inside its own container.
    expect(html).toContain('aria-sort="ascending"')
    expect(html).toContain('overflow-x-auto')
  })
})
