// src/hooks/useIsAdmin.ts
'use client'

import { useEffect, useMemo, useState } from 'react'
import { createSupabaseClient } from '@/lib/supabase'
import { useAuth } from '@/hooks/useAuth'
import { readOwnProfile } from '@/hooks/useProfileSummary'

/**
 * True when the signed-in user has user_profiles.is_admin. `null` while the
 * session or lookup is loading, `false` for signed-out users and on any
 * lookup failure (UI-only gate; the server enforces admin via RLS/RPC).
 * Shares one read of the own profile row with useProfileSummary.
 */
export function useIsAdmin(): boolean | null {
  const { user, loading } = useAuth()
  const uid = user?.id ?? null
  const supabase = useMemo(() => createSupabaseClient(), [])
  const [state, setState] = useState<{ uid: string | null; value: boolean } | null>(null)

  useEffect(() => {
    if (loading || !uid) return
    let cancelled = false
    readOwnProfile(supabase, uid)
      .then((p) => {
        if (!cancelled) setState({ uid, value: p.ok && p.isAdmin })
      })
      .catch(() => {
        if (!cancelled) setState({ uid, value: false })
      })
    return () => {
      cancelled = true
    }
  }, [loading, uid, supabase])

  if (loading) return null
  if (!user) return false
  return state?.uid === user.id ? state.value : null
}
