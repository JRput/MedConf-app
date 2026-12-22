import { describe, expect, it } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { RestrictedSourceList } from '@/components/admin/RestrictedSourceList'
import { RESTRICTED_SOURCES, restrictionStatus } from '@/lib/admin/restricted-sources'
import { parseSourceHealth } from '@/lib/admin/source-health'

const live = (id: number, active: boolean) => parseSourceHealth([{ source_id: id, source_name: `S${id}`, society: 'S', is_active: active, run_date: null, rag: null, payload: null }])
const bySource = (id: number) => RESTRICTED_SOURCES.find((e) => e.sourceId === id)!

describe('restricted sources', () => {
  it('has one complete entry per site', () => {
    expect(new Set(RESTRICTED_SOURCES.map((e) => e.site)).size).toBe(RESTRICTED_SOURCES.length)
    for (const e of RESTRICTED_SOURCES) {
      expect(e.reason && e.action, e.name).toBeTruthy()
      expect(e.checkedOn).toMatch(/^\d{4}-\d{2}-\d{2}$/)
    }
  })

  it('status follows the live switch', () => {
    expect(restrictionStatus(bySource(105), live(105, true))).toEqual({ label: 'Still switched on', tone: 'warning' })
    expect(restrictionStatus(bySource(105), live(105, false)).label).toBe('Switched off')
    expect(restrictionStatus(bySource(60), live(60, true)).label).toBe('Partly read')
    expect(restrictionStatus(bySource(105), []).label).toBe('Status not loaded')
  })

  it('shows every entry with its reason, even with no health data', () => {
    const html = renderToStaticMarkup(<RestrictedSourceList rows={[]} />)
    for (const e of RESTRICTED_SOURCES) expect(html).toContain(e.site)
    expect(html).toContain('AUA content may not be used with bots or AI tools')
    expect(html).toContain('22 Dec 2026')
  })
})
