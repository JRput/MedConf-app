// src/app/atlas/page.tsx
// The Atlas: a full-screen globe of every upcoming in-person and hybrid event (UX_ROADMAP/ATLAS_PLAN.md).
// Signed-in only for now (the public teaser is Phase 2): middleware sends signed-out visitors to
// /auth/login?next=/atlas and this page re-checks the session itself (defence in depth). The map data comes from
// /api/atlas, which refuses signed-out requests; nothing from atlas_data() is rendered into this HTML.

import { createServerClient } from '@supabase/ssr'
import { cookies } from 'next/headers'
import { redirect } from 'next/navigation'
import { SITE_NAME } from '@/lib/site'
import { loginHrefFor, logGetUserError } from '@/lib/auth/gate'
import { AtlasApp } from '@/components/atlas/AtlasApp'

export const metadata = {
  title: `Atlas — ${SITE_NAME}`,
  description: 'Every upcoming medical conference and course on one globe.',
  robots: { index: false, follow: false },
}

export default async function AtlasPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>
}) {
  const rawParams = await searchParams
  const cookieStore = await cookies()
  const supabase = createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
    { cookies: { getAll: () => cookieStore.getAll(), setAll: () => {} } }
  )
  const { data: { user }, error: userError } = await supabase.auth.getUser()
  logGetUserError('atlas', userError)
  if (!user) redirect(loginHrefFor('/atlas', rawParams))

  // The shared-link state (filters, month, city, camera) is read on the server too, so the first render matches.
  const query = new URLSearchParams()
  for (const [k, v] of Object.entries(rawParams)) {
    if (typeof v === 'string') query.set(k, v)
    else if (Array.isArray(v) && v.length) query.set(k, v[0])
  }
  return <AtlasApp initialQuery={query.toString()} />
}
