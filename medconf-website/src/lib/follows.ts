// src/lib/follows.ts
//
// Followed societies (UX Brief E §3): public.user_follows (user_id, society_code). Pure helpers + thin data
// functions over a structural Supabase client. Server-safe (no 'use client'). New events from a followed society
// join the user's daily in-app alert (medconf-scraper/fire_specialty_alerts.py).

export const FOLLOW_LIMIT = 200
export const FOLLOW_GENERIC_ERROR = 'Could not update the society you follow. Please try again.'
export const FOLLOW_LIMIT_MESSAGE = `You can follow up to ${FOLLOW_LIMIT} societies — unfollow one to follow another.`
export const FOLLOW_UNAVAILABLE_MESSAGE = 'Following societies is not available right now. Please try again later.'

/** Society codes that can be followed: a real society code (not the community-submissions chip), 1..64 characters. */
export function isFollowableSociety(code: string | null | undefined): code is string {
  if (!code) return false
  if (code === 'Community') return false
  return code.length >= 1 && code.length <= 64 && code === code.trim()
}

type PgError = { code?: string; message?: string } | null | undefined

export function followErrorMessage(error: PgError): string {
  const code = error?.code ?? ''
  if (code === 'MC011' || (error?.message ?? '').includes('follow_limit')) return FOLLOW_LIMIT_MESSAGE
  if (code === '42P01' || code === 'PGRST205' || code === 'PGRST204') return FOLLOW_UNAVAILABLE_MESSAGE
  return FOLLOW_GENERIC_ERROR
}

type Result<T> = { data: T; error: null } | { data: null; error: string }

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Client = { from: (table: string) => any }

export async function listFollows(supabase: Client, userId: string): Promise<Result<string[]>> {
  try {
    const { data, error } = await supabase
      .from('user_follows')
      .select('society_code')
      .eq('user_id', userId)
      .order('society_code', { ascending: true })
    if (error) return { data: null, error: followErrorMessage(error) }
    return { data: ((data ?? []) as Array<{ society_code: string }>).map((r) => r.society_code), error: null }
  } catch {
    return { data: null, error: FOLLOW_GENERIC_ERROR }
  }
}

export async function followSociety(supabase: Client, userId: string, code: string): Promise<Result<true>> {
  if (!isFollowableSociety(code)) return { data: null, error: FOLLOW_GENERIC_ERROR }
  try {
    const { error } = await supabase.from('user_follows').insert({ user_id: userId, society_code: code })
    // Already following (a second tab, a double click): the state the user asked for.
    if (error && error.code !== '23505') return { data: null, error: followErrorMessage(error) }
    return { data: true, error: null }
  } catch {
    return { data: null, error: FOLLOW_GENERIC_ERROR }
  }
}

export async function unfollowSociety(supabase: Client, userId: string, code: string): Promise<Result<true>> {
  try {
    const { error } = await supabase.from('user_follows').delete().eq('user_id', userId).eq('society_code', code)
    if (error) return { data: null, error: followErrorMessage(error) }
    return { data: true, error: null }
  } catch {
    return { data: null, error: FOLLOW_GENERIC_ERROR }
  }
}
