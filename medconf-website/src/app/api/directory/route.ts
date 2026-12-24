// src/app/api/directory/route.ts
// GET /api/directory?<DirectoryFilters as query string>[&facets=1][&view=foryou]
//
// view=foryou answers the signed-in user's "For you" tab (lib/for-you-query.ts) with an extra `forYou` summary;
// without it the response is the All directory exactly as before.
//
// Lets the client directory list paginate/filter without re-downloading the
// whole catalogue (see directory-query.ts's module doc comment for why).
// This is a plain Route Handler (not a server component) specifically so
// the EXISTING client-component directory page (app/conferences/page.tsx,
// still 'use client' per the code audit) can call it with fetch() the same
// way it'd call any other API, without the UI agent having to convert the
// page to a server component first.
//
// Auth: sign-in required. No session -> 401 { error: "sign_in_required" }
// (private, no-store). Session-gated responses are never shared-cached:
// signed-in payloads use `private, max-age=0, must-revalidate`. The client
// directory's same-origin fetch() sends cookies by default.
//
// sort=nearest (the directory's device-only distance sort) is treated exactly like sort=date here.

import { NextResponse } from 'next/server'
import { cookies } from 'next/headers'
import { createServerClient } from '@supabase/ssr'
import { logGetUserError } from '@/lib/auth/gate'
import { parseDirectoryUrl } from '@/lib/directory-url'
import { serverDirectoryFilters } from '@/lib/directory-query'
import { publicDirectoryError, resolveDirectory, wantsFixture } from '@/lib/directory-source'
import { parseDirectoryView } from '@/lib/for-you'
import { resolveForYou } from '@/lib/for-you-query'
import { fetchUserGrade } from '@/lib/user-grade'

export async function GET(request: Request) {
  const url = new URL(request.url)
  // sort=nearest is sorted on the visitor's device (ATLAS-P2-T2): this endpoint answers it exactly like sort=date and
  // never receives a location (no parameter for one exists).
  const filters = serverDirectoryFilters(parseDirectoryUrl(url.searchParams))
  const wantFacets = url.searchParams.get('facets') === '1'
  const fixture = wantsFixture(url.searchParams)
  // "For you" (UX Brief E §1) only on an explicit view=foryou; anything else is the All directory, unchanged.
  const view = parseDirectoryView(url.searchParams)

  const cookieStore = await cookies()
  // Refreshed session tokens from getUser() are buffered here and written onto
  // whichever response goes out, so a token refresh is never discarded.
  type CookieToSet = { name: string; value: string; options?: Parameters<NextResponse['cookies']['set']>[2] }
  let refreshed: CookieToSet[] = []
  const supabase = createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
    {
      cookies: {
        getAll: () => cookieStore.getAll(),
        setAll: (cookiesToSet: CookieToSet[]) => { refreshed = cookiesToSet },
      },
    }
  )
  const finish = (res: NextResponse) => {
    refreshed.forEach(({ name, value, options }) => res.cookies.set(name, value, options))
    return res
  }

  const { data: { user }, error: userError } = await supabase.auth.getUser()
  logGetUserError('api/directory', userError)
  if (!user) {
    return finish(NextResponse.json(
      { error: 'sign_in_required' },
      { status: 401, headers: { 'Cache-Control': 'private, no-store' } }
    ))
  }

  // UX Brief E §2: the user's grade for "from £X for <grade>", read in parallel with the directory query; never throws.
  const grade = fetchUserGrade(supabase, user.id)

  try {
    if (view === 'foryou') {
      const { page, facets, usedFixture, forYou } = await resolveForYou(supabase, user.id, filters, { fixture, wantFacets, withHeadlines: true, grade })
      return finish(NextResponse.json(
        { ...page, facets, usedFixture, forYou },
        { headers: { 'Cache-Control': 'private, max-age=0, must-revalidate' } }
      ))
    }

    const { page, facets, usedFixture } = await resolveDirectory(supabase, filters, { fixture, wantFacets, withHeadlines: true, grade })

    return finish(NextResponse.json(
      { ...page, facets, usedFixture },
      { headers: { 'Cache-Control': 'private, max-age=0, must-revalidate' } }
    ))
  } catch (err) {
    const { body, status } = publicDirectoryError(err)
    return finish(NextResponse.json(body, { status, headers: { 'Cache-Control': 'private, no-store' } }))
  }
}
