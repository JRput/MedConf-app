import { describe, it, expect, vi, beforeEach } from 'vitest'

const rpc = vi.fn()
const createClient = vi.fn(() => ({ rpc }))
vi.mock('@supabase/supabase-js', () => ({ createClient: (...a: unknown[]) => (createClient as (...x: unknown[]) => unknown)(...a) }))

import { POST, GET } from '@/app/api/email/unsubscribe/route'
import { parseUnsubscribe, isOneClickBody } from '../unsubscribe'

const T = '123e4567-e89b-42d3-a456-426614174000'
const req = (qs: string, body = '', method = 'POST') =>
  new Request(`https://medconf.vercel.app/api/email/unsubscribe?${qs}`, { method, body: method === 'POST' ? body : undefined })

beforeEach(() => {
  rpc.mockReset()
  createClient.mockClear()
  process.env.NEXT_PUBLIC_SUPABASE_URL = 'https://x.supabase.co'
  process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY = 'anon'
})

describe('parseUnsubscribe', () => {
  it('accepts a uuid and a known kind', () => {
    expect(parseUnsubscribe(T, 'digest')).toEqual({ token: T, kind: 'digest' })
    expect(parseUnsubscribe(T, 'all')?.kind).toBe('all')
  })
  it('rejects bad tokens and kinds', () => {
    expect(parseUnsubscribe('nope', 'digest')).toBeNull()
    expect(parseUnsubscribe(null, 'digest')).toBeNull()
    expect(parseUnsubscribe(T, 'weekly')).toBeNull()
    expect(parseUnsubscribe(T, null)).toBeNull()
  })
  it('detects the one-click body', () => {
    expect(isOneClickBody('List-Unsubscribe=One-Click')).toBe(true)
    expect(isOneClickBody('')).toBe(false)
  })
})

describe('POST /api/email/unsubscribe', () => {
  it('one-click with a valid token calls the RPC and returns 200 with no body', async () => {
    rpc.mockResolvedValue({ data: 'ok', error: null })
    const res = await POST(req(`t=${T}&k=reminders`, 'List-Unsubscribe=One-Click'))
    expect(res.status).toBe(200)
    expect(await res.text()).toBe('')
    expect(res.headers.get('cache-control')).toBe('no-store')
    expect(rpc).toHaveBeenCalledWith('email_unsubscribe', { p_token: T, p_kind: 'reminders' })
  })
  it('form POST redirects to the done page', async () => {
    rpc.mockResolvedValue({ data: 'ok', error: null })
    const res = await POST(req(`t=${T}&k=digest`))
    expect(res.status).toBe(303)
    expect(res.headers.get('location')).toBe('https://medconf.vercel.app/email/unsubscribe/done?k=digest')
    expect(res.headers.get('cache-control')).toBe('no-store')
  })
  it('an unknown token (invalid) gets the neutral redirect', async () => {
    rpc.mockResolvedValue({ data: 'invalid', error: null })
    const res = await POST(req(`t=${T}&k=digest`))
    expect(res.headers.get('location')).toBe('https://medconf.vercel.app/email/unsubscribe/done?r=invalid')
  })
  it('an RPC error looks the same as invalid', async () => {
    rpc.mockResolvedValue({ data: null, error: { message: 'boom' } })
    const res = await POST(req(`t=${T}&k=all`))
    expect(res.headers.get('location')).toBe('https://medconf.vercel.app/email/unsubscribe/done?r=invalid')
    rpc.mockRejectedValue(new Error('network'))
    const res2 = await POST(req(`t=${T}&k=all`))
    expect(res2.headers.get('location')).toBe('https://medconf.vercel.app/email/unsubscribe/done?r=invalid')
  })
  it('validates before calling: bad uuid or bad kind never reaches the database', async () => {
    const a = await POST(req(`t=not-a-uuid&k=digest`))
    const b = await POST(req(`t=${T}&k=everything`))
    const c = await POST(req(`k=digest`))
    for (const r of [a, b, c]) expect(r.headers.get('location')).toContain('r=invalid')
    expect(rpc).not.toHaveBeenCalled()
    expect(createClient).not.toHaveBeenCalled()
    const one = await POST(req(`t=bad&k=digest`, 'List-Unsubscribe=One-Click'))
    expect(one.status).toBe(400)
  })
  it('uses the anon key only', async () => {
    rpc.mockResolvedValue({ data: 'ok', error: null })
    await POST(req(`t=${T}&k=digest`))
    expect((createClient.mock.calls[0] as unknown as unknown[]).slice(0, 2)).toEqual(['https://x.supabase.co', 'anon'])
  })
})

describe('GET /api/email/unsubscribe', () => {
  it('never unsubscribes: redirects to the confirmation page', async () => {
    const res = await GET(req(`t=${T}&k=digest`, '', 'GET'))
    expect(res.status).toBe(303)
    expect(res.headers.get('location')).toBe(`https://medconf.vercel.app/email/unsubscribe?t=${T}&k=digest`)
    expect(rpc).not.toHaveBeenCalled()
  })
})
