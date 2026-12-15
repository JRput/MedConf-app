// src/hooks/useEventFlags.ts
'use client'

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { createSupabaseClient } from '@/lib/supabase'
import {
  flagInsertRow,
  flagStatusPatch,
  flagsErrorMessage,
  parseFlags,
  type EventFlag,
  type FlagDraft,
  type FlagStatus,
} from '@/lib/admin/flags'

/** Rows of the admin-only `admin_event_flags(p_status)` function. `enabled` stops the call for non-admins. */
export function useEventFlags(status: FlagStatus, enabled = true) {
  const supabase = useMemo(() => createSupabaseClient(), [])
  const [flags, setFlags] = useState<EventFlag[]>([])
  const [loading, setLoading] = useState(enabled)
  const [error, setError] = useState<string | null>(null)
  const requestId = useRef(0)

  const load = useCallback(async () => {
    const id = ++requestId.current
    setLoading(true)
    setError(null)
    try {
      const { data, error: rpcError } = await supabase.rpc('admin_event_flags', { p_status: status })
      if (id !== requestId.current) return
      if (rpcError) {
        setFlags([])
        setError(flagsErrorMessage(rpcError))
      } else {
        setFlags(parseFlags(data))
      }
    } catch {
      if (id !== requestId.current) return
      setFlags([])
      setError(flagsErrorMessage(null))
    } finally {
      if (id === requestId.current) setLoading(false)
    }
  }, [supabase, status])

  useEffect(() => {
    if (!enabled) return
    void load()
  }, [enabled, load])

  /** Move a flag to another status. Returns an error message, or null on success. */
  const setStatus = useCallback(
    async (flagId: number, next: FlagStatus, resolutionNote: string | null = null): Promise<string | null> => {
      try {
        const { error: e } = await supabase.from('event_flags').update(flagStatusPatch(next, resolutionNote)).eq('id', flagId)
        if (e) return flagsErrorMessage(e)
        setFlags((prev) => prev.filter((f) => f.id !== flagId))
        return null
      } catch {
        return flagsErrorMessage(null)
      }
    },
    [supabase]
  )

  return { flags, loading, error, refresh: load, setStatus }
}

/** Open-flag count for one event plus a way to add a flag (used by the event page's admin Flag button). */
export function useFlagEvent(conferenceId: number, enabled: boolean) {
  const supabase = useMemo(() => createSupabaseClient(), [])
  const [openCount, setOpenCount] = useState<number | null>(null)
  const [version, setVersion] = useState(0)

  useEffect(() => {
    if (!enabled) return
    let cancelled = false
    ;(async () => {
      try {
        const { count, error } = await supabase
          .from('event_flags')
          .select('id', { count: 'exact', head: true })
          .eq('conference_id', conferenceId)
          .eq('status', 'open')
        if (!cancelled) setOpenCount(error ? null : (count ?? 0))
      } catch {
        if (!cancelled) setOpenCount(null)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [enabled, supabase, conferenceId, version])

  /** Returns an error message, or null when saved. */
  const submit = useCallback(
    async (draft: FlagDraft): Promise<string | null> => {
      try {
        const { error } = await supabase.from('event_flags').insert(flagInsertRow(conferenceId, draft))
        if (error) return flagsErrorMessage(error)
        setVersion((v) => v + 1)
        return null
      } catch {
        return flagsErrorMessage(null)
      }
    },
    [supabase, conferenceId]
  )

  return { openCount, submit }
}
