'use client'

// "I attended — add to CPD log" on the event page (signed-in, event started). After adding: "In your CPD log" + link.

import { useEffect, useMemo, useState } from 'react'
import Link from 'next/link'
import { toast } from 'sonner'
import { ClipboardCheck, Check } from 'lucide-react'
import { createSupabaseClient } from '@/lib/supabase'
import { Button } from '@/components/ui/button'
import { SessionAttendPicker } from './SessionAttendPicker'
import { addAttended, canLogAttendance, fetchAttendableSessions, showSessionPicker, type AttendableSession, type AttendSource } from '@/lib/cpd/from-event'
import { CPD_DATE_RANGE_MESSAGE } from '@/lib/cpd/entries'

export type AttendedState = 'loading' | 'idle' | 'adding' | 'logged'

/** The page renders the button only for a signed-in visitor once the event has started (D3). */
export function showAttendButton(conf: { start_date: string | null; is_on_demand?: boolean }, today: string, signedIn: boolean): boolean {
  return signedIn && canLogAttendance(conf, today)
}

/**
 * Whether the event page renders the attend control at all. A course hub stores start_date = its NEXT session, so a
 * course is offered the control whenever the visitor is signed in (the control itself then looks for past sessions
 * and renders nothing when there are none and the course has not started).
 */
export function showAttendControl(conf: { start_date: string | null; is_on_demand?: boolean; event_type?: string | null }, today: string, signedIn: boolean): boolean {
  return signedIn && (canLogAttendance(conf, today) || (conf.event_type === 'course' && !conf.is_on_demand))
}

export function AttendedButtonView({ state, onAdd, sessions, onAddSession }: { state: AttendedState; onAdd?: () => void; sessions?: AttendableSession[]; onAddSession?: (s: AttendableSession) => void }) {
  if (state === 'logged') {
    return (
      <p className="flex flex-wrap items-center gap-x-3 gap-y-1 type-small text-fg" data-testid="in-cpd-log">
        <span className="inline-flex items-center gap-1.5 font-medium text-ok-text">
          <Check className="size-4" aria-hidden /> In your CPD log
        </span>
        <Link href="/cpd" className="inline-flex min-h-11 items-center text-brand-text hover:underline lg:min-h-0">
          View your CPD log
        </Link>
      </p>
    )
  }
  if (sessions && sessions.length > 0 && state !== 'loading') {
    return <SessionAttendPicker sessions={sessions} adding={state === 'adding'} onAdd={onAddSession} />
  }
  return (
    <Button type="button" variant="outline" onClick={onAdd} disabled={state !== 'idle'} aria-busy={state === 'adding'} data-testid="attended-button">
      <ClipboardCheck className="size-4" aria-hidden />
      {state === 'adding' ? 'Adding…' : 'I attended — add to CPD log'}
    </Button>
  )
}

export function AttendedButton({ conference, society, today }: { conference: AttendSource; society?: string | null; today?: string }) {
  const supabase = useMemo(() => createSupabaseClient(), [])
  const [state, setState] = useState<AttendedState>('loading')
  const [sessions, setSessions] = useState<AttendableSession[]>([])
  const isCourse = conference.event_type === 'course'
  const startedPlain = canLogAttendance({ start_date: conference.start_date, is_on_demand: conference.is_on_demand }, today ?? new Date().toISOString().slice(0, 10))

  useEffect(() => {
    if (!isCourse) return
    let cancelled = false
    fetchAttendableSessions(supabase, conference.id)
      .then((list) => {
        if (!cancelled) setSessions(showSessionPicker(true, conference.event_type, list) ? list : [])
      })
      .catch(() => {
        if (!cancelled) setSessions([])
      })
    return () => {
      cancelled = true
    }
  }, [supabase, conference.id, conference.event_type, isCourse])

  useEffect(() => {
    let cancelled = false
    supabase
      .from('cpd_entries')
      .select('id')
      .eq('conference_id', conference.id)
      .maybeSingle()
      .then(({ data }) => {
        if (!cancelled) setState(data ? 'logged' : 'idle')
      })
    return () => {
      cancelled = true
    }
  }, [supabase, conference.id])

  const onAdd = async (session?: AttendableSession) => {
    setState('adding')
    try {
      const { created } = await addAttended(supabase, conference, society, session ?? null)
      setState('logged')
      toast.success(created ? 'Added to your CPD log' : 'Already in your CPD log')
    } catch (e) {
      setState('idle')
      toast.error(e instanceof Error && e.message === CPD_DATE_RANGE_MESSAGE ? e.message : 'Could not add this event to your CPD log. Please try again.')
    }
  }

  // A course with no attendable session that has not started yet: nothing to log.
  if (isCourse && state === 'idle' && sessions.length === 0 && !startedPlain) return null
  return <AttendedButtonView state={state} onAdd={() => onAdd()} sessions={sessions} onAddSession={(s) => onAdd(s)} />
}
