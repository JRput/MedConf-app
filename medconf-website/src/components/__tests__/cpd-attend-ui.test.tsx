import { describe, it, expect } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { AttendedButtonView, showAttendButton } from '@/components/event/AttendedButton'
import { AttendPromptList } from '@/components/saved/AttendPrompts'
import { LogYourCpd } from '@/components/dashboard/LogYourCpd'
import type { DirectoryEvent } from '@/lib/directory'

const ev = (id: number) => ({ id, name: `Event ${id}`, href: `/conferences/${id}`, startDate: '2026-11-01', endDate: null }) as DirectoryEvent

describe('event page attendance button', () => {
  it('shown only signed in and once the event has started', () => {
    expect(showAttendButton({ start_date: '2026-11-01' }, '2026-12-12', true)).toBe(true)
    expect(showAttendButton({ start_date: '2026-11-01' }, '2026-12-12', false)).toBe(false)
    expect(showAttendButton({ start_date: '2027-01-01' }, '2026-12-12', true)).toBe(false)
  })
  it('idle shows the button; logged shows "In your CPD log" with a /cpd link', () => {
    expect(renderToStaticMarkup(<AttendedButtonView state="idle" />)).toContain('I attended')
    const logged = renderToStaticMarkup(<AttendedButtonView state="logged" />)
    expect(logged).toContain('In your CPD log')
    expect(logged).toContain('href="/cpd"')
    expect(logged).not.toContain('I attended')
  })
})

describe('/saved prompts and dashboard card rendering', () => {
  it('pending rows offer Add and Dismiss; logged rows say "In your CPD log"; empty renders nothing', () => {
    const html = renderToStaticMarkup(<AttendPromptList rows={[{ event: ev(1), status: 'pending' }, { event: ev(2), status: 'logged' }]} />)
    expect(html).toContain('Did you attend?')
    expect(html).toContain('Dismiss')
    expect(html).toContain('In your CPD log')
    expect(renderToStaticMarkup(<AttendPromptList rows={[]} />)).toBe('')
  })
  it('dashboard card lists events with a /cpd link and is hidden when empty', () => {
    const html = renderToStaticMarkup(<LogYourCpd events={[ev(1)]} />)
    expect(html).toContain('Log your CPD')
    expect(html).toContain('href="/cpd"')
    expect(renderToStaticMarkup(<LogYourCpd events={[]} />)).toBe('')
  })
})
