// Ticket kinetic-S4: the signed-in pages use the homepage's language (bracketed mono chips, one ink accent on the
// dashboard, poster-sm section titles on the event page). Markup assertions only; behaviour is covered elsewhere.
import { describe, expect, it } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { NextUpCard } from '@/components/dashboard/NextUpCard'
import { SetupCard } from '@/components/dashboard/SetupCard'
import { DashSection, CountSuffix } from '@/components/dashboard/DashSection'
import { InkGate } from '@/components/auth/InkGate'
import { DeadlineBadge } from '@/components/domain/DeadlineBadge'
import { MayBeCancelledTag } from '@/components/domain/MayBeCancelledTag'
import { FormatBadge } from '@/components/domain/FormatBadge'
import { CpdLabel } from '@/components/domain/CpdLabel'
import { TotalsPanel } from '@/components/cpd/TotalsPanel'
import { PageHeading } from '@/components/account/PageHeading'
import { Badge, CHIP_TYPE } from '@/components/ui/badge'
import { setupSteps } from '@/lib/profile/dashboard-home'

describe('S4 signed-in style', () => {
  it('the Next-up card is the dashboard ink accent with a bracketed label', () => {
    const html = renderToStaticMarkup(
      <NextUpCard next={{ eventId: 7, name: 'BSH Annual 2027', kind: 'start', date: '2027-03-02', verb: 'Starts' }} />
    )
    expect(html).toContain('band-ink')
    expect(html).toContain('id="next-up" class="chip-bracket"')
  })

  it('the Set-up card stays on the surface tile (not ink) with a bracketed progress label', () => {
    const html = renderToStaticMarkup(<SetupCard steps={setupSteps({ specialtySlug: null, savedCount: 0, calendarSubscribed: null })} />)
    expect(html).not.toContain('band-ink')
    expect(html).toContain('chip-bracket')
    expect(html).toContain('bg-surface')
  })

  it('section and page suffixes use the one bracketed chip style', () => {
    const sec = renderToStaticMarkup(
      <DashSection title="Your next 30 days" suffix="3 events">
        <p>x</p>
      </DashSection>
    )
    expect(sec).toContain('chip-bracket')
    expect(sec).toContain('type-poster-sm')
    const page = renderToStaticMarkup(<PageHeading title="Saved events" suffix="12 events" />)
    expect(page).toContain('chip-bracket')
    expect(page).toContain('type-poster')
  })

  it('badges and button-shaped chips share the mono chip type; uppercase only for short tags', () => {
    const html = renderToStaticMarkup(<Badge variant="brand">Saved</Badge>)
    expect(html).toContain('font-mono')
    expect(html).toContain('uppercase')
    // Long status text keeps its sentence case in the same mono chip (F-SITE, S4-M3).
    const long = renderToStaticMarkup(<Badge variant="warning" caps={false}>Access ends in 12 days</Badge>)
    expect(long).toContain('font-mono')
    expect(long).toContain('normal-case')
    expect(long).not.toMatch(/\buppercase\b/)
    // Interactive chips: mono at 12-13 px, one voice for quick filters and sidebar toggles.
    expect(CHIP_TYPE).toContain('font-mono')
    expect(CHIP_TYPE).toMatch(/text-\[0\.75rem\]|text-\[0\.8125rem\]/)
    const sidebar = readFileSync(join(__dirname, '..', 'directory', 'FilterControls.tsx'), 'utf8')
    const items = sidebar.match(/<ToggleGroupItem [^>]*>/g) ?? []
    expect(items.length).toBeGreaterThan(0)
    for (const item of items) expect(item).toContain('CHIP_TYPE')
  })

  it('long status badges and chip-line labels: sentence case vs short tags, one mono voice', () => {
    const deadline = renderToStaticMarkup(<DeadlineBadge deadline={inDays(5)} />)
    expect(deadline).toContain('normal-case')
    expect(deadline).toContain('font-mono')
    const cancelled = renderToStaticMarkup(<MayBeCancelledTag show />)
    expect(cancelled).toContain('normal-case')
    expect(renderToStaticMarkup(<FormatBadge format="in_person" />)).toContain('font-mono')
    expect(renderToStaticMarkup(<CpdLabel accredited points={6} />)).toContain('font-mono')
  })

  it('event-page section titles are poster-xs; in-tile titles (Key dates, Reminders) are mono labels', () => {
    const sections = [
      'app/conferences/[id]/page.tsx',
      'components/event/AbstractsBlock.tsx',
      'components/event/OrganiserBlock.tsx',
      'components/event/RelatedEvents.tsx',
      'components/community/CommunityNotes.tsx',
      'components/event/EventTeaser.tsx',
    ]
    for (const f of sections) {
      const src = readFileSync(join(__dirname, '..', '..', f), 'utf8')
      expect(src, f).toContain('type-poster-xs')
      expect(src, f).not.toContain('type-poster-sm')
      expect(src, f).not.toMatch(/<(Reveal as="h2"|h2)[^>]*type-heading/)
    }
    for (const f of ['components/event/KeyDatesTimeline.tsx', 'components/conferences/ReminderPanel.tsx']) {
      const src = readFileSync(join(__dirname, '..', '..', f), 'utf8')
      expect(src, f).toMatch(/<(Reveal as="h2"|h2)[^>]*type-mono-label/)
      expect(src, f).not.toContain('type-poster')
    }
  })

  it('ink panels take the brand hairline in dark mode (Next-up card, its placeholder, InkGate)', () => {
    const html = renderToStaticMarkup(
      <NextUpCard next={{ eventId: 7, name: 'BSH Annual 2027', kind: 'start', date: '2027-03-02', verb: 'Starts' }} />
    )
    expect(html).toContain('dark:border-brand-border')
    const dash = readFileSync(join(__dirname, '..', '..', 'app', 'dashboard', 'page.tsx'), 'utf8')
    expect(dash).toMatch(/band-ink[^"`]*\$\{NEXT_UP_EDGE\}/)
    expect(dash).not.toContain('<Skeleton')
    expect(renderToStaticMarkup(<InkGate>x</InkGate>)).toContain('dark:border-brand-border')
  })

  it('bracketed counts keep their spaces: the label is one span inside chip-bracket', () => {
    const sec = renderToStaticMarkup(
      <DashSection title="Your next 30 days" suffix={<CountSuffix count={3} noun="events" />}>
        <p>x</p>
      </DashSection>
    )
    expect(sec).toMatch(/class="chip-bracket[^"]*"><span>/)
    const setup = renderToStaticMarkup(<SetupCard steps={setupSteps({ specialtySlug: null, savedCount: 0, calendarSubscribed: null })} />)
    expect(setup).toMatch(/class="chip-bracket"><span>/)
  })

  it('CPD totals: a short "CPD points" label and the period on a caption line', () => {
    const html = renderToStaticMarkup(
      <TotalsPanel
        totals={{ points: 12.5, events: 3, needingPoints: 0, bySpecialty: [], byType: [] }}
        periodLabel="Appraisal year 2026 to 2027"
      />
    )
    expect(html).toMatch(/type-mono-label[^"]*">CPD points<\/p>/)
    expect(html).toMatch(/type-caption[^"]*">Appraisal year 2026 to 2027<\/p>/)
  })
})

function inDays(n: number): string {
  const d = new Date()
  d.setUTCDate(d.getUTCDate() + n)
  return d.toISOString().slice(0, 10)
}
