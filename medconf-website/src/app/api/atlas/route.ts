// src/app/api/atlas/route.ts
// GET /api/atlas — every upcoming event's map fields for the Atlas, in the compact wire format (lib/atlas/data.ts).
//
// Auth: sign-in required, exactly like /api/directory. No session -> 401 { error: "sign_in_required" } with
// `private, no-store`, and the database is never asked. The database function atlas_data() is not granted to anon
// either, so a signed-out request is refused twice. Since migration 20261224000001 it is SECURITY DEFINER and returns
// a shared 10-minute copy built as the owner, so row-level security does NOT apply inside it: today every signed-in
// account may read exactly the same rows (directory_events filters archived itself), but a future per-user rule on
// those tables would have to be added to atlas_data_live() by hand.
//
// Caching: `private, max-age=300` (the browser may reuse it for five minutes; no shared cache ever stores it) and
// `Vary: Cookie`, so a cached copy is not reused once the session cookie changes (sign-out, another account).

import { NextResponse } from 'next/server'
import { cookies } from 'next/headers'
import { createServerClient } from '@supabase/ssr'
import { logGetUserError } from '@/lib/auth/gate'
import { compactAtlas, type AtlasRaw } from '@/lib/atlas/data'

export async function GET() {
  const cookieStore = await cookies()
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
  logGetUserError('api/atlas', userError)
  if (!user) {
    return finish(NextResponse.json(
      { error: 'sign_in_required' },
      { status: 401, headers: { 'Cache-Control': 'private, no-store' } }
    ))
  }

  try {
    const { data, error } = await supabase.rpc('atlas_data')
    if (error || !data) throw new Error(error?.message ?? 'atlas_data returned nothing')
    const payload = compactAtlas(data as AtlasRaw)
    return finish(NextResponse.json(payload, {
      headers: { 'Cache-Control': 'private, max-age=300', Vary: 'Cookie' },
    }))
  } catch (err) {
    console.warn('[api/atlas] atlas_data failed', err instanceof Error ? err.message : err)
    return finish(NextResponse.json(
      { error: 'atlas_unavailable' },
      { status: 500, headers: { 'Cache-Control': 'private, no-store' } }
    ))
  }
}
