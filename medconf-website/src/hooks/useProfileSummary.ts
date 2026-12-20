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

/**
 * Name and role for the header menu. Same read-own-row pattern as useIsAdmin
 * (one `user_profiles` row by id, RLS-owned); failures resolve to nulls so the
 * menu falls back to the email's first letter.
 */
export function useProfileSummary(): ProfileSummary {
  const { user, loading } = useAuth()
  const supabase = useMemo(() => createSupabaseClient(), [])
  const [state, setState] = useState<{ uid: string; value: ProfileSummary } | null>(null)

  useEffect(() => {
    if (loading || !user) return
    let cancelled = false
    ;(async () => {
      const { data, error } = await supabase.from('user_profiles').select('full_name, role').eq('id', user.id).maybeSingle()
      if (cancelled) return
      const row = error ? null : (data as { full_name?: string | null; role?: string | null } | null)
      setState({ uid: user.id, value: { fullName: row?.full_name?.trim() || null, role: row?.role?.trim() || null } })
    })()
    return () => {
      cancelled = true
    }
  }, [loading, user, supabase])

  if (!user || state?.uid !== user.id) return { fullName: null, role: null }
  return state.value
}
