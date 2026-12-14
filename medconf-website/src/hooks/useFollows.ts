// src/hooks/useFollows.ts
'use client'

// One shared store for the societies the signed-in user follows (UX Brief E §3). Every FollowButton on a page
// (the /societies list renders ~150) reads the same store, so the session is read once and user_follows is
// queried once per user, not once per button.

import { useEffect, useSyncExternalStore } from 'react'
import { createSupabaseClient } from '@/lib/supabase'
import { FOLLOW_GENERIC_ERROR, followSociety, listFollows, unfollowSociety } from '@/lib/follows'

export type FollowStatus = 'unknown' | 'signed_out' | 'loading' | 'ready' | 'error'

interface FollowState {
  status: FollowStatus
  userId: string | null
  codes: ReadonlySet<string>
  pending: ReadonlySet<string>
  error: string | null
}

const INITIAL: FollowState = { status: 'unknown', userId: null, codes: new Set(), pending: new Set(), error: null }
let state: FollowState = INITIAL
const listeners = new Set<() => void>()
let started = false
let client: ReturnType<typeof createSupabaseClient> | null = null

function set(patch: Partial<FollowState>) {
  state = { ...state, ...patch }
  for (const l of listeners) l()
}

function supabase() {
  if (!client) client = createSupabaseClient()
  return client
}

function onUser(id: string | null) {
  if (!id) {
    if (state.status !== 'signed_out') set({ status: 'signed_out', userId: null, codes: new Set(), pending: new Set(), error: null })
    return
  }
  if (id === state.userId && (state.status === 'ready' || state.status === 'loading')) return
  set({ status: 'loading', userId: id, codes: new Set(), pending: new Set(), error: null })
  void listFollows(supabase(), id).then((r) => {
    if (state.userId !== id) return
    if (r.error !== null) set({ status: 'error', error: r.error })
    else set({ status: 'ready', codes: new Set(r.data), error: null })
  })
}

function start() {
  if (started || typeof window === 'undefined') return
  started = true
  const sb = supabase()
  void sb.auth.getSession().then(({ data: { session } }) => onUser(session?.user?.id ?? null))
  sb.auth.onAuthStateChange((_event, session) => onUser(session?.user?.id ?? null))
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

/** Follow or unfollow; optimistic, reverted on failure. Returns an error message or null. */
export async function setFollowing(code: string, follow: boolean): Promise<string | null> {
  const id = state.userId
  if (!id || state.status !== 'ready' || state.pending.has(code)) return state.status === 'ready' ? null : FOLLOW_GENERIC_ERROR
  const before = state.codes
  const next = new Set(before)
  if (follow) next.add(code)
  else next.delete(code)
  set({ codes: next, pending: new Set([...state.pending, code]) })
  const r = follow ? await followSociety(supabase(), id, code) : await unfollowSociety(supabase(), id, code)
  const pending = new Set(state.pending)
  pending.delete(code)
  if (state.userId !== id) return null
  if (r.error !== null) {
    const reverted = new Set(state.codes)
    if (follow) reverted.delete(code)
    else reverted.add(code)
    set({ codes: reverted, pending })
    return r.error
  }
  set({ pending })
  return null
}

/** Retry loading after an error (the button offers it). */
export function retryFollows() {
  const id = state.userId
  if (!id || state.status !== 'error') return
  state = { ...state, userId: null }
  onUser(id)
}

export function useFollows() {
  const snapshot = useSyncExternalStore(subscribe, () => state, () => INITIAL)
  useEffect(() => {
    start()
  }, [])
  return snapshot
}
