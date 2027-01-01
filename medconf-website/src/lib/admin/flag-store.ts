// src/lib/admin/flag-store.ts
'use client'

// One shared, page-wide admin + open-flags state for the flag icons in lists (2026-12-16). A list can render
// hundreds of rows; each row's icon reads this store instead of running its own auth / admin / flag lookups,
// so a page makes at most one admin lookup, one open-flags query and one restrictions query (plus a refresh after a new flag).
// Non-admins: the store stays isAdmin=false and never queries event_flags. This is a UI gate only - the
// table's RLS and admin_event_flags() refuse non-admins on the server.

import { createSupabaseClient } from '@/lib/supabase'
import { parseReadRestrictions, type ReadRestriction } from './read-restrictions'
import { flagInsertRow, flagsErrorMessage, type FlagDraft, type FlagTarget } from './flags'

export interface FlagStoreState {
  /** null while unknown (also on the server), false for signed-out users and non-admins */
  isAdmin: boolean | null
  flaggedEvents: ReadonlySet<number>
  flaggedSocieties: ReadonlySet<string>
  /** sources we read although their site rules restrict it, by source id (admin-only table) */
  restricted: ReadonlyMap<number, ReadRestriction>
}

const EMPTY: FlagStoreState = { isAdmin: null, flaggedEvents: new Set(), flaggedSocieties: new Set(), restricted: new Map() }
let state: FlagStoreState = EMPTY
const listeners = new Set<() => void>()
let started = false
let generation = 0
let client: ReturnType<typeof createSupabaseClient> | null = null

function set(next: FlagStoreState) {
  state = next
  for (const l of listeners) l()
}

const supabase = () => (client ??= createSupabaseClient())

async function loadTargets(gen: number) {
  try {
    const { data, error } = await supabase().from('event_flags').select('conference_id, society').eq('status', 'open').limit(5000)
    if (gen !== generation || error || !Array.isArray(data)) return
    const events = new Set<number>()
    const societies = new Set<string>()
    for (const r of data as { conference_id: number | null; society: string | null }[]) {
      if (typeof r.conference_id === 'number') events.add(r.conference_id)
      if (typeof r.society === 'string') societies.add(r.society)
    }
    set({ ...state, flaggedEvents: events, flaggedSocieties: societies })
  } catch {
    /* icons still work; only the "already flagged" marks are missing */
  }
}

async function loadRestrictions(gen: number) {
  try {
    const { data, error } = await supabase()
      .from('source_restrictions')
      .select('source_id, kind, reason, decided, checked_on, scraper_sources(source_name, base_url)')
      .limit(1000)
    if (gen !== generation || error) return
    set({ ...state, restricted: parseReadRestrictions(data) })
  } catch {
    /* only the "not scrapable" marks are missing */
  }
}

async function resolve(userId: string | null) {
  const gen = ++generation
  if (!userId) {
    set({ ...EMPTY, isAdmin: false })
    return
  }
  try {
    const { data, error } = await supabase().from('user_profiles').select('is_admin').eq('id', userId).maybeSingle()
    if (gen !== generation) return
    const isAdmin = !error && data?.is_admin === true
    set({ ...EMPTY, isAdmin })
    if (isAdmin) await Promise.all([loadTargets(gen), loadRestrictions(gen)])
  } catch {
    if (gen === generation) set({ ...EMPTY, isAdmin: false })
  }
}

function start() {
  if (started || typeof window === 'undefined') return
  started = true
  const sb = supabase()
  void sb.auth.getSession().then(({ data }) => resolve(data.session?.user?.id ?? null))
  sb.auth.onAuthStateChange((event, session) => {
    if (event === 'SIGNED_IN' || event === 'SIGNED_OUT' || event === 'USER_UPDATED') void resolve(session?.user?.id ?? null)
  })
}

export const flagStore = {
  subscribe(l: () => void) {
    start()
    listeners.add(l)
    return () => {
      listeners.delete(l)
    }
  },
  getSnapshot: () => state,
  getServerSnapshot: () => EMPTY,
  /** Save a flag; returns an error message or null. Refreshes the "already flagged" marks on success. */
  async submit(target: FlagTarget, draft: FlagDraft): Promise<string | null> {
    try {
      const { error } = await supabase().from('event_flags').insert(flagInsertRow(target, draft))
      if (error) return flagsErrorMessage(error)
      if (target.kind === 'event') set({ ...state, flaggedEvents: new Set([...state.flaggedEvents, target.conferenceId]) })
      else set({ ...state, flaggedSocieties: new Set([...state.flaggedSocieties, target.society]) })
      void loadTargets(generation)
      return null
    } catch {
      return flagsErrorMessage(null)
    }
  },
}

/** Test hook: reset the module state. */
export function __resetFlagStore(next: Partial<FlagStoreState> = {}) {
  generation++
  started = true // tests drive the state directly; never start the real client
  set({ ...EMPTY, ...next })
}
