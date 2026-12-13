'use client'

// Loads and mutates the signed-in user's CPD log. RLS scopes every call to their own rows.
import { useCallback, useEffect, useMemo, useState } from 'react'
import { createSupabaseClient } from '@/lib/supabase'
import { useAuth } from '@/hooks/useAuth'
import type { CpdEntry, CpdEntryInput } from '@/lib/cpd/types'
import { DEFAULT_YEAR_START_MONTH, normaliseStartMonth } from '@/lib/cpd/period'
import { toSaveResult, type CpdSaveResult } from '@/lib/cpd/entries'
import { deleteEntry, fetchCpdProfile, fetchEntries, insertEntry, saveYearStartMonth, updateEntry } from '@/lib/cpd/entries'

export type CpdLoadState = 'loading' | 'ready' | 'error'

export function useCpdLog() {
  const { user, loading: authLoading } = useAuth()
  const db = useMemo(() => createSupabaseClient(), [])
  const [entries, setEntries] = useState<CpdEntry[]>([])
  const [state, setState] = useState<CpdLoadState>('loading')
  const [startMonth, setStartMonthState] = useState(DEFAULT_YEAR_START_MONTH)
  const [fullName, setFullName] = useState<string | null>(null)
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    if (authLoading || !user) return
    let cancelled = false
    ;(async () => {
      const [list, profile] = await Promise.all([fetchEntries(db), fetchCpdProfile(db, user.id)])
      if (cancelled) return
      if (!list.ok) {
        setState('error')
        return
      }
      setEntries(list.data ?? [])
      if (profile.ok && profile.data) {
        setStartMonthState(normaliseStartMonth(profile.data.startMonth))
        setFullName(profile.data.fullName)
      }
      setState('ready')
    })()
    return () => {
      cancelled = true
    }
  }, [authLoading, user, db, reloadKey])

  const reload = useCallback(() => {
    setState('loading')
    setReloadKey(k => k + 1)
  }, [])

  const add = useCallback(async (input: CpdEntryInput): Promise<CpdSaveResult> => {
    const r = await insertEntry(db, input)
    const res = toSaveResult(r)
    if (res === true) setEntries(prev => [r.data as CpdEntry, ...prev])
    return res
  }, [db])

  const patch = useCallback(async (id: string, p: Partial<CpdEntryInput>): Promise<CpdSaveResult> => {
    const r = await updateEntry(db, id, p)
    const res = toSaveResult(r)
    if (res === true) setEntries(prev => prev.map(e => (e.id === id ? (r.data as CpdEntry) : e)))
    return res
  }, [db])

  const remove = useCallback(async (id: string): Promise<boolean> => {
    const r = await deleteEntry(db, id)
    if (r.ok) setEntries(prev => prev.filter(e => e.id !== id))
    return r.ok
  }, [db])

  const setStartMonth = useCallback(async (month: number): Promise<boolean> => {
    if (!user) return false
    const previous = startMonth
    setStartMonthState(month)
    const r = await saveYearStartMonth(db, user.id, month)
    if (!r.ok) setStartMonthState(previous)
    return r.ok
  }, [db, user, startMonth])

  return { entries, state, startMonth, fullName, add, patch, remove, setStartMonth, reload, signedIn: !!user, authLoading }
}
