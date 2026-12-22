// Ticket kinetic-T6b: settings save morph / switch, submit tick, auth in-button loading, onboarding step direction,
// societies A–Z + kind filter helpers, follow morph markup, public landing heading suffix.

import { describe, it, expect, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
vi.mock('@/hooks/useAuth', () => ({ useAuth: () => ({ user: null, loading: false }) }))

import { saveState, SaveButton } from '@/components/settings/SaveButton'
import { SettingsSwitch } from '@/components/settings/SettingsSwitch'
import { SectionTick } from '@/components/community/submit/SectionTick'
import { PendingLabel, AuthArt } from '@/components/auth/AuthCard'
import { stepDirection } from '@/app/onboarding/StepTransition'
import { FollowButtonView } from '@/components/societies/FollowButton'
import { ALPHABET, filterSocieties, groupByLetter, indexLetter, kindGroup, presentGroups, type BrowseSociety } from '@/components/societies/browse'
import { LandingView } from '@/components/landing/LandingView'
import type { LandingEvent } from '@/lib/landing'

const soc = (short: string, name: string, group: BrowseSociety['group']): BrowseSociety => ({ short, name, country: 'UK', group, count: 3, next: null })

describe('settings save button + switch', () => {
  it('saving wins over saved; otherwise saved, otherwise idle', () => {
    expect(saveState(false, false)).toBe('idle')
    expect(saveState(true, false)).toBe('saving')
    expect(saveState(false, true)).toBe('saved')
    expect(saveState(true, true)).toBe('saving')
  })
  it('renders all three labels in one cell so the button never changes size; only the active one is exposed', () => {
    const html = renderToStaticMarkup(<SaveButton onClick={() => {}} saving={false} saved={false} />)
    for (const label of ['Save changes', 'Saving…', 'Saved']) expect(html).toContain(label)
    expect(html).toContain('data-save-state="idle"')
    expect(html.match(/aria-hidden="true"/g)!.length).toBeGreaterThanOrEqual(2)
    const busy = renderToStaticMarkup(<SaveButton onClick={() => {}} saving saved={false} />)
    expect(busy).toContain('disabled=""')
    expect(busy).toContain('data-save-state="saving"')
  })
  it('the switch keeps role/aria and glides its thumb on --ease-out', () => {
    const html = renderToStaticMarkup(<SettingsSwitch checked onChange={() => {}} labelledBy="x" />)
    expect(html).toContain('role="switch"')
    expect(html).toContain('aria-checked="true"')
    expect(html).toContain('aria-labelledby="x"')
    expect(html).toContain('duration-[160ms]')
    expect(html).toContain('ease-[var(--ease-out)]')
    expect(html).toContain('translate-x-6')
  })
})

describe('submit tick', () => {
  it('is always mounted, so a false -> true change can draw; dashoffset is 1 until complete', () => {
    expect(renderToStaticMarkup(<SectionTick ring complete={false} />)).toContain('stroke-dashoffset="1"')
    const done = renderToStaticMarkup(<SectionTick ring complete />)
    expect(done).toContain('stroke-dashoffset="0"')
    expect(done).toContain('data-complete="true"')
  })
})

describe('auth pieces', () => {
  it('PendingLabel keeps both labels in the DOM (no width jump) and hides the inactive one', () => {
    const idle = renderToStaticMarkup(<PendingLabel pending={false} idle="Sign in" busy="Signing in…" />)
    expect(idle).toContain('Sign in')
    expect(idle).toContain('Signing in…')
    expect(idle).toContain('aria-hidden="true"')
    expect(renderToStaticMarkup(<PendingLabel pending idle="Sign in" busy="Signing in…" />)).toContain('opacity-0')
  })
  it('line art is decorative', () => {
    expect(renderToStaticMarkup(<AuthArt art="mail" />)).toContain('aria-hidden="true"')
  })
  it('onboarding direction: forward 1, back -1, same 0', () => {
    expect(stepDirection(1, 2)).toBe(1)
    expect(stepDirection(3, 2)).toBe(-1)
    expect(stepDirection(2, 2)).toBe(0)
  })
})

describe('societies browse helpers', () => {
  const items = [
    soc('RCP', 'Royal College of Physicians', 'royal-college'),
    soc('ESMO', 'European Society for Medical Oncology', 'international'),
    soc('ACPGBI', 'Association of Coloproctology', 'specialist'),
    soc('Ã', 'Épée Society', 'other'),
    soc('N1', '1st Society', 'other'),
  ]
  it('index letter folds accents and sends non-letters to #', () => {
    expect(indexLetter('Épée Society')).toBe('E')
    expect(indexLetter('1st Society')).toBe('#')
    expect(indexLetter('  royal')).toBe('R')
  })
  it('groups A–Z, only letters that exist, # last', () => {
    expect(groupByLetter(items).map((g) => g.letter)).toEqual(['A', 'E', 'R', '#'])
    expect(ALPHABET[ALPHABET.length - 1]).toBe('#')
  })
  it('filters by kind group and folds faculty into royal colleges', () => {
    expect(filterSocieties(items, 'all')).toHaveLength(5)
    expect(filterSocieties(items, 'international').map((s) => s.short)).toEqual(['ESMO'])
    expect(kindGroup('faculty')).toBe('royal-college')
    expect(kindGroup('royal-college')).toBe('royal-college')
  })
  it('chips: All plus each present group with counts; empty groups are left out', () => {
    const chips = presentGroups(items)
    expect(chips[0]).toEqual({ id: 'all', label: 'All', count: 5 })
    expect(chips.map((c) => c.id)).toEqual(['all', 'royal-college', 'specialist', 'international', 'other'])
    expect(chips.find((c) => c.id === 'other')!.count).toBe(2)
  })
})

describe('follow morph markup', () => {
  it('both labels are present in one cell; the button width cannot change; the inactive label is hidden from AT', () => {
    const off = renderToStaticMarkup(<FollowButtonView state="not_following" name="RCP" />)
    expect(off).toContain('>Follow<')
    expect(off).toContain('>Following<')
    expect(off).toContain('blur-[2px]')
    expect(off).toContain('press ')
    const on = renderToStaticMarkup(<FollowButtonView state="following" name="RCP" />)
    expect(on).toContain('aria-pressed="true"')
  })
})

describe('public landing heading', () => {
  const ev = { schedule_type: 'sessions', location_count: null, location_sample: null, id: 1, conference_name: 'Oncology Update', start_date: '2027-03-01', end_date: null, city: 'Leeds', country: 'United Kingdom', event_format: 'in_person', event_type: 'conference', society: 'ESMO', may_be_cancelled: false } as unknown as LandingEvent
  const base = {
    heading: 'Oncology conferences, courses and CPD events 2027',
    crumb: 'Oncology',
    intro: 'x',
    events: [ev],
    today: '2027-01-01',
    pagePath: '/specialties/oncology',
    directoryHref: '/conferences?specialty=oncology',
    emptyText: 'none',
    showSociety: true,
    jsonLd: null,
  }
  it('keeps the full h1 and adds the count as a mono suffix', () => {
    const html = renderToStaticMarkup(<LandingView {...base} total={127} />)
    expect(html).toContain('Oncology conferences, courses and CPD events 2027')
    expect(html).toContain('127')
    expect(html).toContain('events in 12 months')
    expect(html).toMatch(/<h1[^>]*>\s*Oncology conferences/)
  })
  it('no suffix without a total, and month labels are sticky', () => {
    const html = renderToStaticMarkup(<LandingView {...base} />)
    expect(html).not.toContain('in 12 months')
    expect(html).toContain('sticky top-16')
  })
})
