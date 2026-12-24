// The signed-out Atlas teaser's data, cached on the server (ticket F-ATLAS-P2 #2, review R-P2 M1).
//
// public.atlas_preview() aggregates the whole atlas_data() payload (about 0.5 s of database time) and its answer is the
// same for every anonymous visitor, so it is fetched at most once every ten minutes and shared:
//   - cookie-less: a server client with NO cookies (the homepage's pattern), so the cached answer can never depend on
//     who asked; the anon key reaches exactly what any signed-out visitor may receive (places and counts only)
//   - Next's data cache (unstable_cache, revalidate 600 s): the page itself stays dynamic (it reads the session cookie
//     to tell signed in from signed out); only this call is shared
//   - errors are NEVER cached: a failed or malformed answer throws inside the cached function, so the next request
//     tries again and the "map isn't available" state recovers on its own
// Level-2 decision (F-ATLAS-P2 report): unstable_cache rather than 'use cache', which needs `cacheComponents` in
// next.config.ts (not enabled in this app, and outside this change).

import { unstable_cache } from 'next/cache'
import { createServerClient } from '@supabase/ssr'
import { parseAtlasPreview, type AtlasPreview } from '@/lib/atlas/teaser'

/** Seconds a shared answer is served before the next request refreshes it. */
export const ATLAS_PREVIEW_REVALIDATE = 600
export const ATLAS_PREVIEW_CACHE_KEY = ['atlas-preview', 'v1']
export const ATLAS_PREVIEW_TAG = 'atlas-preview'

/** A failed call (code only, never the message body). Thrown so the data cache does not keep it. */
export class AtlasPreviewError extends Error {
  constructor(readonly code: string) {
    super(`atlas_preview failed: ${code}`)
    this.name = 'AtlasPreviewError'
  }
}

type RpcClient = { rpc: (fn: 'atlas_preview') => PromiseLike<{ data: unknown; error: { code?: string; message?: string } | null }> }

/** A Supabase client that sends no cookies at all: every caller is the same anonymous visitor. */
export function anonPreviewClient(): RpcClient {
  return createServerClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!, {
    cookies: { getAll: () => [], setAll: () => {} },
  }) as unknown as RpcClient
}

/** One uncached call: the parsed preview, or a throw (an error or an unexpected shape). */
export async function fetchAtlasPreview(client: RpcClient = anonPreviewClient()): Promise<AtlasPreview> {
  const { data, error } = await client.rpc('atlas_preview')
  if (error) throw new AtlasPreviewError(error.code ?? 'unknown')
  const preview = parseAtlasPreview(data)
  if (!preview) throw new AtlasPreviewError('bad_shape')
  return preview
}

/** The shared, ten-minute copy (built with the cookie-less client inside, never a request's own client). */
export const cachedAtlasPreview = unstable_cache(() => fetchAtlasPreview(anonPreviewClient()), ATLAS_PREVIEW_CACHE_KEY, {
  revalidate: ATLAS_PREVIEW_REVALIDATE,
  tags: [ATLAS_PREVIEW_TAG],
})

/** What the page uses: the cached preview, or null after logging the code (the calm unavailable state). */
export async function getAtlasPreview(): Promise<AtlasPreview | null> {
  try {
    return await cachedAtlasPreview()
  } catch (err) {
    console.warn('[atlas] atlas_preview failed', err instanceof AtlasPreviewError ? err.code : 'unknown')
    return null
  }
}
