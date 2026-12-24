// F-ATLAS-P2 #2 (review R-P2 M1): the signed-out /atlas shares one atlas_preview() answer for ten minutes, fetched with
// a client that carries NO cookies, and never keeps an error (so the unavailable state recovers on the next request).
import { beforeEach, describe, expect, it, vi } from 'vitest'

const h = vi.hoisted(() => ({
  cacheCalls: [] as { keyParts?: string[]; options?: { revalidate?: number | false; tags?: string[] } }[],
  clientOptions: [] as { cookies: { getAll: () => unknown[] } }[],
  rpc: vi.fn(),
}))

vi.mock('next/cache', () => ({
  unstable_cache: (fn: (...a: unknown[]) => Promise<unknown>, keyParts?: string[], options?: { revalidate?: number | false; tags?: string[] }) => {
    h.cacheCalls.push({ keyParts, options })
    return fn
  },
}))
vi.mock('@supabase/ssr', () => ({
  createServerClient: (_url: string, _key: string, options: { cookies: { getAll: () => unknown[] } }) => {
    h.clientOptions.push(options)
    return { rpc: h.rpc }
  },
}))

import { ATLAS_PREVIEW_REVALIDATE, AtlasPreviewError, fetchAtlasPreview, getAtlasPreview } from '@/lib/atlas-preview-cache'

const RAW = { places: [{ city: 'Leeds', country: 'United Kingdom', lat: 53.8, lon: -1.55, n: 12 }], placed: 12, online: 3, unplaced: 1 }

beforeEach(() => {
  h.rpc.mockReset()
  h.clientOptions.length = 0
  process.env.NEXT_PUBLIC_SUPABASE_URL = 'http://supabase.test'
  process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY = 'anon'
})

describe('atlas preview cache', () => {
  it('is one shared entry revalidated every 10 minutes', () => {
    expect(ATLAS_PREVIEW_REVALIDATE).toBe(600)
    expect(h.cacheCalls).toHaveLength(1)
    expect(h.cacheCalls[0].options?.revalidate).toBe(600)
    expect(h.cacheCalls[0].keyParts).toEqual(['atlas-preview', 'v1'])
  })

  it('the cached function builds its own cookie-less client and calls atlas_preview() only', async () => {
    h.rpc.mockResolvedValue({ data: RAW, error: null })
    const preview = await getAtlasPreview()
    expect(preview?.placed).toBe(12)
    expect(h.clientOptions).toHaveLength(1)
    expect(h.clientOptions[0].cookies.getAll()).toEqual([])
    expect(h.rpc.mock.calls).toEqual([['atlas_preview']])
  })

  it('throws on an error or a bad shape (so the data cache never keeps it); the page gets null and the code is logged', async () => {
    h.rpc.mockResolvedValueOnce({ data: null, error: { code: '42883', message: 'secret detail' } })
    await expect(fetchAtlasPreview({ rpc: h.rpc })).rejects.toBeInstanceOf(AtlasPreviewError)
    h.rpc.mockResolvedValueOnce({ data: { nope: true }, error: null })
    await expect(fetchAtlasPreview({ rpc: h.rpc })).rejects.toThrow('bad_shape')

    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    h.rpc.mockResolvedValueOnce({ data: null, error: { code: '42883', message: 'secret detail' } })
    expect(await getAtlasPreview()).toBeNull()
    expect(warn).toHaveBeenCalledWith('[atlas] atlas_preview failed', '42883')
    expect(JSON.stringify(warn.mock.calls)).not.toContain('secret detail')
    // the next request tries again and recovers
    h.rpc.mockResolvedValueOnce({ data: RAW, error: null })
    expect((await getAtlasPreview())?.places[0].city).toBe('Leeds')
    warn.mockRestore()
  })
})
