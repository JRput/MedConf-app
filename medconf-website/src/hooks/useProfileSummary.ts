// src/hooks/useProfileSummary.ts
'use client'

import { useEffect, useMemo, useState } from 'react'
import { createSupabaseClient } from '@/lib/supabase'
import { useAuth } from '@/hooks/useAuth'

export interface ProfileSummary {
  fullName: string | null
  /** user_profiles.role (the grade the user chose in onboarding), shown under the name. */
  role: string | null
}

/** What one read of the own `user_profiles` row yields; shared by useProfileSummary and useIsAdmin. */
export interface OwnProfileRead {
  fullName: string | null
  role: string | null
  /** `ok` is false when the read failed (or the is_admin column is missing): the admin gate then says no. */
  isAdmin: boolean
  ok: boolean
}

type ProfileClient = ReturnType<typeof createSupabaseClient>

// One in-flight / settled read per signed-in user, so a page load that mounts both hooks reads the row once.
// Only the latest user is kept (sign-out / account switch drops the old entry); a throw or a failed read (ok:false)
// is not cached, so the next mount retries.
let cache: { uid: string; read: Promise<OwnProfileRead> } | null = null

/**
 * The signed-in user's own profile row: `full_name, role, is_admin` in ONE select. If that select fails
 * (for example a database without the is_admin column) it falls back to `full_name, role` and reports
 * isAdmin false, so the menu keeps its name and the admin gate stays closed, as before.
 */
export function readOwnProfile(supabase: ProfileClient, uid: string): Promise<OwnProfileRead> {
  if (cache?.uid === uid) return cache.read
  const read = (async (): Promise<OwnProfileRead> => {
    const full = await supabase.from('user_profiles').select('full_name, role, is_admin').eq('id', uid).maybeSingle()
    if (!full.error) {
      const row = full.data as { full_name?: string | null; role?: string | null; is_admin?: boolean | null } | null
      return { fullName: row?.full_name?.trim() || null, role: row?.role?.trim() || null, isAdmin: row?.is_admin === true, ok: true }
    }
    const basic = await supabase.from('user_profiles').select('full_name, role').eq('id', uid).maybeSingle()
    const row = basic.error ? null : (basic.data as { full_name?: string | null; role?: string | null } | null)
    return { fullName: row?.full_name?.trim() || null, role: row?.role?.trim() || null, isAdmin: false, ok: false }
  })()
  cache = { uid, read }
  const forget = () => {
    if (cache?.read === read) cache = null
  }
  read.then((r) => {
    if (!r.ok) forget()
  }, forget)
  return read
}

/** Test helper: forget the cached read. */
export function resetOwnProfileCache(): void {
  cache = null
}

/**
 * Name and role for the header menu. Same read-own-row pattern as useIsAdmin
 * (one `user_profiles` row by id, RLS-owned, shared read); failures resolve to nulls so the
 * menu falls back to the email's first letter.
 */
export function useProfileSummary(): ProfileSummary {
  const { user, loading } = useAuth()
  const uid = user?.id ?? null
  const supabase = useMemo(() => createSupabaseClient(), [])
  const [state, setState] = useState<{ uid: string; value: ProfileSummary } | null>(null)

  useEffect(() => {
    if (loading || !uid) return
    let cancelled = false
    readOwnProfile(supabase, uid)
      .then((p) => {
        if (!cancelled) setState({ uid, value: { fullName: p.fullName, role: p.role } })
      })
      .catch(() => {
        if (!cancelled) setState({ uid, value: { fullName: null, role: null } })
      })
    return () => {
      cancelled = true
    }
  }, [loading, uid, supabase])

  if (!uid || state?.uid !== uid) return { fullName: null, role: null }
  return state.value
}
