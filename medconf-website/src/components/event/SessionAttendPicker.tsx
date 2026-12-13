'use client'

// "I attended a session — add to CPD log" for a course hub: pick which past session you attended; the log entry
// snapshots THAT session's date and place. One entry per course (the log is unique per user and event).

import { useState } from 'react'
import { ClipboardCheck } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { sessionLabel, type AttendableSession } from '@/lib/cpd/from-event'

/**
 * One row per real session: an exact repeat (same date, time, venue and city) collapses, keeping the first row. Sessions at
 * the same date and time in different places stay separate (multi-centre hubs).
 */
export function dedupeSessions(sessions: AttendableSession[]): AttendableSession[] {
  const seen = new Set<string>()
  return sessions.filter((s) => {
    // D2-R2 review: venue + city are part of the key - two real sessions at the same date / time in different centres
    // (multi-centre hubs) must both stay pickable; only an exact repeat collapses (the database already dedupes captures).
    const k = [s.start_date, s.start_time?.trim() ?? '', (s.venue_name ?? '').trim().toLowerCase(), (s.city ?? '').trim().toLowerCase()].join('|')
    if (seen.has(k)) return false
    seen.add(k)
    return true
  })
}

export function SessionAttendPicker({
  sessions: all,
  adding,
  onAdd,
}: {
  sessions: AttendableSession[]
  adding?: boolean
  onAdd?: (s: AttendableSession) => void
}) {
  const sessions = dedupeSessions(all)
  // No default: the reader picks the session they attended (guessing the newest would log the wrong date).
  const [key, setKey] = useState('')
  const chosen = sessions.find((s) => s.session_key === key)
  return (
    <fieldset className="space-y-2 rounded-lg border border-border px-4 py-3" data-testid="session-picker">
      <legend className="px-1 type-small font-medium text-fg-strong">I attended a session — add to CPD log</legend>
      <p className="type-small text-fg-muted">Choose the session you attended. Your CPD log records that session&apos;s date and place.</p>
      <ul className="max-h-56 space-y-1 overflow-y-auto">
        {sessions.map((s) => (
          <li key={s.session_key}>
            <label className="flex min-h-11 cursor-pointer items-center gap-2 rounded px-1 type-small text-fg lg:min-h-0 lg:py-1">
              <input type="radio" name="attended-session" value={s.session_key} checked={chosen?.session_key === s.session_key} onChange={() => setKey(s.session_key)} />
              <span>{sessionLabel(s)}</span>
            </label>
          </li>
        ))}
      </ul>
      <Button type="button" variant="outline" disabled={adding || !chosen} aria-busy={!!adding} onClick={() => chosen && onAdd?.(chosen)} data-testid="attended-session-button">
        <ClipboardCheck className="size-4" aria-hidden />
        {adding ? 'Adding…' : 'Add this session to CPD log'}
      </Button>
    </fieldset>
  )
}
