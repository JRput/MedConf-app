// src/lib/auth/home-rewrite.ts
//
// Signed-in "/" is the personal home (owner decision 2026-12-20, KINETIC_PLAN §9): a signed-in visitor with a
// finished profile who opens "/" is served the dashboard at the SAME url (a rewrite, not a redirect). Everyone
// else (signed out, or profile not finished) gets the public homepage unchanged.
//
// The decision is a pure function; the one-line side effect (building the rewrite while keeping every cookie the
// Supabase client refreshed during this request) lives next to it so both are unit-tested.
import { NextResponse } from 'next/server'
import type { NextRequest } from 'next/server'

/** Where the personal home lives. The URL in the address bar stays "/". */
export const PERSONAL_HOME_PATH = '/dashboard'

export function shouldRewriteHomeToDashboard(input: {
  pathname: string
  signedIn: boolean
  /** user_profiles.profile_completed_at (any non-empty value = finished). */
  profileCompletedAt: string | null | undefined
}): boolean {
  return input.pathname === '/' && input.signedIn && !!input.profileCompletedAt
}

/**
 * Rewrite "/" to the dashboard, carrying over everything the in-flight `response` holds:
 *  - every cookie the Supabase client set on it (a dropped refreshed session cookie is a silent sign-out), and
 *  - the request headers (the Supabase client also writes the refreshed cookies onto `request.cookies`, so the
 *    rewritten request must see them).
 */
export function rewriteHomeToDashboard(request: NextRequest, response: NextResponse): NextResponse {
  const rewrite = NextResponse.rewrite(new URL(PERSONAL_HOME_PATH, request.url), {
    request: { headers: request.headers },
  })
  for (const cookie of response.cookies.getAll()) rewrite.cookies.set(cookie)
  return rewrite
}
