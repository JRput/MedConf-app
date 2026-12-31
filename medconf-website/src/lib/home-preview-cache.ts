// home_preview() for the public browse pages (/conferences and /societies, signed out).
//
// Those pages read the session cookie, so they are dynamic; the numbers on them are the same for every visitor and
// change once a day. As in lib/atlas-preview-cache.ts: a cookie-less client, shared for ten minutes, errors never cached.

import { unstable_cache } from 'next/cache'
import { createServerClient } from '@supabase/ssr'
import { fetchHomePreview, type HomePreview } from '@/lib/preview'

const cached = unstable_cache(
  async (): Promise<HomePreview> => {
    const client = createServerClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!, {
      cookies: { getAll: () => [], setAll: () => {} },
    })
    const r = await fetchHomePreview(client)
    if (r.status !== 'ok') throw new Error(`home_preview ${r.status}`)
    return r.data
  },
  ['browse-home-preview', 'v1'],
  { revalidate: 600 }
)

/** The shared copy, or null when it can't be read (the page then shows its links without counts). */
export async function getBrowsePreview(): Promise<HomePreview | null> {
  try {
    return await cached()
  } catch (err) {
    console.warn('[browse]', err instanceof Error ? err.message : 'unknown')
    return null
  }
}
