// src/lib/user-grade.ts
// UX Brief E §2: the signed-in user's grade (user_profiles.role, owner-only RLS) for the "Your grade" fee badge and
// the directory's "from £X for <grade>". Server-safe (no 'use client'). Never throws: any error = no grade, so the
// page renders exactly as before.

import type { SupabaseClient } from '@supabase/supabase-js'
import { toGrade, type Grade } from './grade-pricing'

export async function fetchUserGrade(supabase: SupabaseClient, userId: string | null | undefined): Promise<Grade | null> {
  if (!userId) return null
  try {
    const { data, error } = await supabase.from('user_profiles').select('role').eq('id', userId).maybeSingle()
    if (error) return null
    return toGrade((data as { role?: unknown } | null)?.role)
  } catch {
    return null
  }
}
