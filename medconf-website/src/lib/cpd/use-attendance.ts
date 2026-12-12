'use client'

// Shared client state for the "Did you attend?" prompts (/saved and the dashboard card): which events the user has
// logged or dismissed, plus add / dismiss actions that update the sets at once and report failures.

import { useCallback, useEffect, useMemo, useState } from 'react'
import { toast } from 'sonner'
import { createSupabaseClient } from '@/lib/supabase'
import { useAuth } from '@/hooks/useAuth'
import type { DirectoryEvent } from '@/lib/directory'
import { addAttended, dismissAttendPrompt, loggedAndDismissed, sourceFromDirectoryEvent } from './from-event'

export function useAttendance() {
  const { user } = useAuth()
  const supabase = useMemo(() => createSupabaseClient(), [])
  const [logged, setLogged] = useState<Set<number>>(new Set())
  const [dismissed, setDismissed] = useState<Set<number>>(new Set())
  const [ready, setReady] = useState(false)
  const [failed, setFailed] = useState(false)
  const [busy, setBusy] = useState<Set<number>>(new Set())

  useEffect(() => {
    if (!user) return
    let cancelled = false
    loggedAndDismissed(supabase)
      .then((r) => {
        if (cancelled) return
        setLogged(r.logged)
        setDismissed(r.dismissed)
        setFailed(false)
        setReady(true)
      })
      .catch(() => {
        if (cancelled) return
        setFailed(true)
        setReady(true)
      })
    return () => {
      cancelled = true
    }
  }, [user, supabase])

  const withBusy = useCallback(async (id: number, fn: () => Promise<void>) => {
    setBusy((b) => new Set(b).add(id))
    try {
      await fn()
    } finally {
      setBusy((b) => {
        const n = new Set(b)
        n.delete(id)
        return n
      })
    }
  }, [])

  const add = useCallback(
    (event: DirectoryEvent) =>
      withBusy(event.id, async () => {
        try {
          const src = sourceFromDirectoryEvent(event)
          const { created } = await addAttended(supabase, src, src.society)
          setLogged((s) => new Set(s).add(event.id))
          toast.success(created ? 'Added to your CPD log' : 'Already in your CPD log')
        } catch {
          toast.error('Could not add this event to your CPD log. Please try again.')
        }
      }),
    [supabase, withBusy]
  )

  const dismiss = useCallback(
    (event: DirectoryEvent) =>
      withBusy(event.id, async () => {
        try {
          await dismissAttendPrompt(supabase, event.id)
          setDismissed((s) => new Set(s).add(event.id))
        } catch {
          toast.error('Could not dismiss this prompt. Please try again.')
        }
      }),
    [supabase, withBusy]
  )

  return { logged, dismissed, ready, failed, busy, add, dismiss }
}
