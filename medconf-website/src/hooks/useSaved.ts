// src/hooks/useSaved.ts
'use client'

import { useState, useEffect, useCallback, useRef } from 'react'
import { createSupabaseClient } from '@/lib/supabase'
import { useAuth } from '@/hooks/useAuth'
import { toast } from 'sonner'
import { UNSAVE_TOAST } from '@/lib/reminders/prefs'
import { SAVE_TOAST, SAVE_TOAST_DESCRIPTION } from '@/lib/directory-display'
import { announceSavedChange } from '@/lib/reminders/saved-event'
import { saveAction } from '@/lib/save-target'

// Stable reference for the logged-out case, so callers relying on identity
// (e.g. a useMemo/useEffect keyed on `savedIds`) don't re-run every render.
const EMPTY_SET: Set<number> = new Set()

export function useSaved() {
  const [fetchedIds, setFetchedIds] = useState<Set<number>>(EMPTY_SET)
  // Which user's first saved_conferences fetch has settled (success or failure).
  const [loadedUid, setLoadedUid] = useState<string | null>(null)
  const { user, loading: authLoading } = useAuth()
  const supabase = createSupabaseClient()

  useEffect(() => {
    // Resetting to the empty set on sign-out is handled by the `user ?`
    // fallback below rather than a setState call here — an effect whose
    // only job in a branch is "set state back to its default" is better
    // expressed as derived state than as a synchronous setState-in-effect.
    if (!user) return

    let cancelled = false

    async function fetchSaved() {
      const { data } = await supabase
        .from('saved_conferences')
        .select('conference_id')
        .eq('user_id', user!.id)

      if (cancelled) return
      if (data) setFetchedIds(new Set(data.map(r => r.conference_id)))
      setLoadedUid(user!.id)
    }

    fetchSaved()
    return () => {
      cancelled = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user])

  const savedIds = user ? fetchedIds : EMPTY_SET
  // True once the saved set is the real one: signed out (nothing to fetch) or the first fetch has settled.
  // Lets a caller tell "no saves" from "not fetched yet" (the empty set is the same in both).
  const loaded = !authLoading && (!user || loadedUid === user.id)

  // A ref that always mirrors the CURRENT set, so toggleSave can decide which
  // way to flip without reading the `savedIds` captured in its own closure.
  // Without this, any caller that holds onto a toggleSave from an earlier
  // render flips the wrong way: the calendar's undo toast captures the
  // function at the moment of unsaving, so on click it still believed the
  // event was saved and issued a second DELETE instead of re-inserting it.
  // The same staleness would bite a fast double-tap on any save button.
  const savedRef = useRef<Set<number>>(savedIds)
  savedRef.current = savedIds

  const isSaved = useCallback((conferenceId: number) => savedIds.has(conferenceId), [savedIds])

  // One-shot Undo: it asks for a target state (not a flip) and can run once, so a double-click on the toast's
  // Undo, or an Undo that arrives after the user already changed their mind, never undoes itself.
  const undoTo = (conferenceId: number, desired: boolean) => {
    let used = false
    return () => {
      if (used) return
      used = true
      void setSaved(conferenceId, desired)
    }
  }

  // Move an event to a TARGET state. The ref says where we are right now, so a stale caller is harmless.
  const setSaved = async (conferenceId: number, desired: boolean) => {
    if (!user) return
    const action = saveAction(savedRef.current.has(conferenceId), desired)
    if (action === 'none') return

    if (action === 'unsave') {
      // Remove from saved. Optimistic: flip local state first (and the ref
      // with it) so a rapid second call sees the new truth rather than
      // repeating this branch.
      savedRef.current = new Set([...savedRef.current].filter((id) => id !== conferenceId))
      setFetchedIds(prev => {
        const next = new Set(prev)
        next.delete(conferenceId)
        return next
      })

      const { error } = await supabase.from('saved_conferences').delete()
        .eq('user_id', user.id).eq('conference_id', conferenceId)
      // The database trigger cancels the automatic reminders; say so, and that manual ones stay.
      // Undo re-saves to the "saved" target state, once.
      if (!error) {
        toast.dismiss('save-reminders')
        toast(UNSAVE_TOAST, { id: 'unsave-reminders', action: { label: 'Undo', onClick: undoTo(conferenceId, true) } })
      }
      announceSavedChange(conferenceId, !!error)
    } else {
      // Add to saved
      savedRef.current = new Set([...savedRef.current, conferenceId])
      setFetchedIds(prev => new Set([...prev, conferenceId]))

      const { error } = await supabase.from('saved_conferences').insert({
        user_id: user.id, conference_id: conferenceId
      })
      // One stable id, so saving several events in a row replaces the toast instead of stacking them.
      if (!error) {
        toast.dismiss('unsave-reminders')
        toast(SAVE_TOAST, { id: 'save-reminders', description: SAVE_TOAST_DESCRIPTION, action: { label: 'Undo', onClick: undoTo(conferenceId, false) } })
      }
      announceSavedChange(conferenceId, !error)
    }
  }

  const toggleSave = async (conferenceId: number) => setSaved(conferenceId, !savedRef.current.has(conferenceId))

  return { savedIds, isSaved, toggleSave, loaded }
}


