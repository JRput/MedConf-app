// Ticket kinetic-S4: the signed-in pages use the homepage's language (bracketed mono chips, one ink accent on the
// dashboard, poster-sm section titles on the event page). Markup assertions only; behaviour is covered elsewhere.
import { describe, expect, it } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { NextUpCard } from '@/components/dashboard/NextUpCard'
import { SetupCard } from '@/components/dashboard/SetupCard'
import { DashSection } from '@/components/dashboard/DashSection'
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

  it('badges and button-shaped chips share the mono uppercase chip type', () => {
    const html = renderToStaticMarkup(<Badge variant="brand">Saved</Badge>)
    expect(html).toContain('font-mono')
    expect(html).toContain('uppercase')
    expect(CHIP_TYPE).toContain('font-mono')
    expect(CHIP_TYPE).toContain('uppercase')
  })

  it('every event-page section title uses one rule: type-poster-sm', () => {
    const files = [
      'app/conferences/[id]/page.tsx',
      'components/event/AbstractsBlock.tsx',
      'components/event/OrganiserBlock.tsx',
      'components/event/RelatedEvents.tsx',
      'components/event/KeyDatesTimeline.tsx',
      'components/community/CommunityNotes.tsx',
      'components/conferences/ReminderPanel.tsx',
    ]
    for (const f of files) {
      const src = readFileSync(join(__dirname, '..', '..', f), 'utf8')
      expect(src, f).toContain('type-poster-sm')
      expect(src, f).not.toMatch(/<(Reveal as="h2"|h2)[^>]*type-heading/)
    }
  })
})
