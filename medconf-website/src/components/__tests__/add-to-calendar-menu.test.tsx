// The Radix menu renders its content only in a browser portal; swap it for passthrough elements so the item markup
// (labels, link attributes, presence rules) can be asserted in the node test environment.
import { describe, expect, it, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import type { Conference } from '@/lib/types'

vi.mock('@/components/ui/dropdown-menu', async () => {
  const React = await import('react')
  const pass = ({ children }: { children?: React.ReactNode }) => React.createElement(React.Fragment, null, children)
  return {
    DropdownMenu: pass,
    DropdownMenuTrigger: pass,
    DropdownMenuContent: pass,
    DropdownMenuItem: ({ children, asChild }: { children?: React.ReactNode; asChild?: boolean }) =>
      asChild ? React.createElement(React.Fragment, null, children) : React.createElement('div', { role: 'menuitem' }, children),
  }
})

import { AddToCalendarMenu } from '@/components/event/AddToCalendarMenu'

const conf = (over: Partial<Conference> = {}): Conference =>
  ({ id: 7, conference_name: 'Test Congress', start_date: '2027-03-10', end_date: '2027-03-11', venue_name: null, city: 'Leeds', region: null, event_format: 'in_person', event_type: 'conference', abstract_deadline: null, ...over }) as unknown as Conference

describe('AddToCalendarMenu', () => {
  it('renders the trigger and the three items in order', () => {
    const html = renderToStaticMarkup(<AddToCalendarMenu conference={conf()} />)
    expect(html).toContain('Add to calendar')
    const i = ['Google Calendar', 'Apple Calendar', 'Download .ics'].map((l) => html.indexOf(l))
    expect(i.every((n) => n > -1)).toBe(true)
    expect(i).toEqual([...i].sort((a, b) => a - b))
    expect(html).not.toContain('Export .ics')
  })

  it('the Google item is an outbound link to Google Calendar in a new tab', () => {
    const html = renderToStaticMarkup(<AddToCalendarMenu conference={conf()} />)
    const a = html.match(/<a [^>]*>/)![0]
    expect(a).toContain('href="https://calendar.google.com/calendar/render?')
    expect(a).toContain('target="_blank"')
    expect(a).toContain('rel="noopener noreferrer"')
  })

  it('omits Google without a start date but keeps the .ics items for a deadline-only event', () => {
    const html = renderToStaticMarkup(<AddToCalendarMenu conference={conf({ start_date: null as unknown as string, abstract_deadline: '2027-01-01' })} />)
    expect(html).not.toContain('Google Calendar')
    expect(html).toContain('Apple Calendar')
    expect(html).toContain('Download .ics')
  })

  it('renders nothing with neither a start date nor a deadline', () => {
    expect(renderToStaticMarkup(<AddToCalendarMenu conference={conf({ start_date: null as unknown as string })} />)).toBe('')
  })
})
