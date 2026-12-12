'use client'

// "I attended — add to CPD log" on the event page (signed-in, event started). After adding: "In your CPD log" + link.

import { useEffect, useMemo, useState } from 'react'
import Link from 'next/link'
import { toast } from 'sonner'
import { ClipboardCheck, Check } from 'lucide-react'
import { createSupabaseClient } from '@/lib/supabase'
import { Button } from '@/components/ui/button'
import { addAttended, canLogAttendance, type AttendSource } from '@/lib/cpd/from-event'

export type AttendedState = 'loading' | 'idle' | 'adding' | 'logged'

/** The page renders the button only for a signed-in visitor once the event has started (D3). */
export function showAttendButton(conf: { start_date: string | null; is_on_demand?: boolean }, today: string, signedIn: boolean): boolean {
  return signedIn && canLogAttendance(conf, today)
}

export function AttendedButtonView({ state, onAdd }: { state: AttendedState; onAdd?: () => void }) {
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
  return (
    <Button type="button" variant="outline" onClick={onAdd} disabled={state !== 'idle'} aria-busy={state === 'adding'} data-testid="attended-button">
      <ClipboardCheck className="size-4" aria-hidden />
      {state === 'adding' ? 'Adding…' : 'I attended — add to CPD log'}
    </Button>
  )
}

export function AttendedButton({ conference, society }: { conference: AttendSource; society?: string | null }) {
  const supabase = useMemo(() => createSupabaseClient(), [])
  const [state, setState] = useState<AttendedState>('loading')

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

  const onAdd = async () => {
    setState('adding')
    try {
      const { created } = await addAttended(supabase, conference, society)
      setState('logged')
      toast.success(created ? 'Added to your CPD log' : 'Already in your CPD log')
    } catch {
      setState('idle')
      toast.error('Could not add this event to your CPD log. Please try again.')
    }
  }

  return <AttendedButtonView state={state} onAdd={onAdd} />
}
