import { describe, it, expect, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { EntryCard, NEEDS_POINTS_MESSAGE, NeedsPointsPrompt } from '@/components/cpd/EntryCard'
import { ReflectionBox, saveStateLabel } from '@/components/cpd/ReflectionBox'
import { TotalsPanel } from '@/components/cpd/TotalsPanel'
import { computeTotals } from '@/lib/cpd/totals'
import type { CpdEntry } from '@/lib/cpd/types'
import { SITE_NAME } from '@/lib/site'

function entry(over: Partial<CpdEntry> = {}): CpdEntry {
  return {
    id: 'e1', user_id: 'u1', conference_id: null, title: 'Teaching day', organiser: null, start_date: '2027-03-02', end_date: null,
    location: null, format: null, event_type: null, specialty: null, cpd_points: null, points_source: null, points_status: 'needs_input',
    cpd_category: null, reflection: null, certificate_note: null, created_at: '', updated_at: '', ...over,
  }
}

describe('needs-points prompt (D2)', () => {
  it('shows the prompt, a points input with step 0.5 and the badge on a needs_input entry', () => {
    const html = renderToStaticMarkup(<ul><EntryCard entry={entry()} onPatch={vi.fn()} onDelete={vi.fn()} /></ul>)
    expect(html).toContain(NEEDS_POINTS_MESSAGE)
    expect(html).toContain('step="0.5"')
    expect(html).toContain('Points needed')
  })
  it('does not show it once points are confirmed', () => {
    const html = renderToStaticMarkup(<ul><EntryCard entry={entry({ cpd_points: 2, points_status: 'confirmed', points_source: 'user' })} onPatch={vi.fn()} onDelete={vi.fn()} /></ul>)
    expect(html).not.toContain(NEEDS_POINTS_MESSAGE)
    expect(html).toContain('Points entered by you')
  })
  it('renders standalone', () => {
    expect(renderToStaticMarkup(<NeedsPointsPrompt id="x" onSubmit={vi.fn()} />)).toContain('Save points')
  })
})

describe('snapshot without a link (D11)', () => {
  it('shows the stored title and the not-on-site badge without a link', () => {
    const html = renderToStaticMarkup(<ul><EntryCard entry={entry()} onPatch={vi.fn()} onDelete={vi.fn()} /></ul>)
    expect(html).toContain('Teaching day')
    expect(html).toContain(`Not on ${SITE_NAME}`)
    expect(html).not.toContain('href="/conferences/')
  })
})

describe('reflection box (D6)', () => {
  it('shows the three prompts as placeholder guidance and loads the stored text', () => {
    const html = renderToStaticMarkup(<ReflectionBox id="e1" initial="Stored text" onSave={vi.fn()} />)
    expect(html).toContain('What did you learn?')
    expect(html).toContain('How will it change your practice?')
    expect(html).toContain('Any further learning needed?')
    expect(html).toContain('Stored text')
  })
  it('has a visible state label for each save state', () => {
    expect(saveStateLabel('saving')).toBe('Saving…')
    expect(saveStateLabel('saved')).toBe('Saved')
    expect(saveStateLabel('error')).toMatch(/Could not save/)
  })
})

describe('totals panel', () => {
  it('shows points, events and entries needing points', () => {
    const html = renderToStaticMarkup(<TotalsPanel periodLabel="2026/27" totals={computeTotals([entry(), entry({ id: '2', cpd_points: 3, points_status: 'confirmed', specialty: 'Cardiology' })])} />)
    expect(html).toContain('2026/27')
    expect(html).toContain('Needing points')
    expect(html).toContain('Cardiology')
    expect(html).toContain('Other')
  })
})
