// Welcome email: who gets it, what is sent, and that it can never break a sign-in.
import { existsSync } from 'node:fs'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { NextRequest } from 'next/server'

const exchange = vi.fn()
const verifyOtp = vi.fn()
const pending: Promise<unknown>[] = []
vi.mock('@supabase/ssr', () => ({ createServerClient: () => ({ auth: { exchangeCodeForSession: exchange, verifyOtp } }) }))
vi.mock('next/server', async (orig) => ({
  ...(await orig<typeof import('next/server')>()),
  after: (fn: () => Promise<unknown>) => void pending.push(fn()),
}))

import { GET } from '@/app/auth/callback/route'
import { buildWelcomeEmail, isNewUser } from '@/lib/email/welcome'

const fetchMock = vi.fn()
const user = (hoursOld: number) => ({
  id: 'user-1',
  email: 'jane@example.com',
  created_at: new Date(Date.now() - hoursOld * 3600_000).toISOString(),
  user_metadata: { full_name: 'Dr Jane Doe' },
})
const call = async (qs: string) => {
  const r = await GET(new NextRequest(`https://www.medi-con.co.uk/auth/callback?${qs}`))
  await Promise.all(pending)
  return r
}

beforeEach(() => {
  pending.length = 0
  exchange.mockReset()
  verifyOtp.mockReset()
  fetchMock.mockReset().mockImplementation(async () => new Response('{}', { status: 200 }))
  vi.stubGlobal('fetch', fetchMock)
  vi.stubEnv('RESEND_API_KEY', 're_test')
  vi.spyOn(console, 'error').mockImplementation(() => {})
})
afterEach(() => {
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('who gets it', () => {
  it.each(['google', 'linkedin'])('a new %s user', async (via) => {
    exchange.mockResolvedValue({ data: { user: user(0) }, error: null })
    await call(`via=${via}&from=signup&code=abc`)
    expect(fetchMock).toHaveBeenCalledTimes(1)
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('https://api.resend.com/emails')
    expect(init.headers['Idempotency-Key']).toBe('welcome-user-1')
    const body = JSON.parse(init.body)
    expect(body).toMatchObject({ to: ['jane@example.com'], from: 'MediCon <updates@mail.medi-con.co.uk>', reply_to: 'hellomedicon@gmail.com' })
    expect(body.text).toContain('Hi Jane,')
  })
  it('an email sign-up when the link is opened, however old the account is', async () => {
    verifyOtp.mockResolvedValue({ data: { user: user(72) }, error: null })
    await call('token_hash=h&type=signup')
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })
  it('not a returning Google user', async () => {
    exchange.mockResolvedValue({ data: { user: user(24) }, error: null })
    await call('via=google&from=login&code=abc')
    expect(fetchMock).not.toHaveBeenCalled()
  })
  it.each(['recovery', 'email_change', 'magiclink'])('not a %s link', async (type) => {
    verifyOtp.mockResolvedValue({ data: { user: user(0) }, error: null })
    await call(`token_hash=h&type=${type}`)
    expect(fetchMock).not.toHaveBeenCalled()
  })
  it('not a failed sign-in', async () => {
    exchange.mockResolvedValue({ data: { user: null }, error: { message: 'x' } })
    await call('via=google&from=signup&code=abc')
    expect(fetchMock).not.toHaveBeenCalled()
  })
  it('an unreadable creation date is not new', () => expect(isNewUser({ created_at: '' }, null)).toBe(false))
})

describe('switch', () => {
  it.each([['RESEND_API_KEY', ''], ['WELCOME_EMAIL', 'off']])('%s=%j sends nothing', async (k, v) => {
    vi.stubEnv(k, v)
    exchange.mockResolvedValue({ data: { user: user(0) }, error: null })
    await call('via=google&from=signup&code=abc')
    expect(fetchMock).not.toHaveBeenCalled()
  })
})

describe('failures never reach the sign-in and never log an address', () => {
  it.each([
    ['network error', () => Promise.reject(new TypeError('jane@example.com')), 2, 1],
    ['Resend down', async () => new Response('', { status: 503 }), 2, 1],
    ['refused', async () => new Response('jane@example.com', { status: 403 }), 1, 1],
    ['already sent', async () => new Response('', { status: 409 }), 1, 0],
  ] as const)('%s', async (_n, impl, calls, logs) => {
    fetchMock.mockImplementation(impl)
    exchange.mockResolvedValue({ data: { user: user(0) }, error: null })
    const r = await call('via=google&from=signup&code=abc')
    expect(new URL(r.headers.get('location')!).pathname).toBe('/onboarding')
    expect(fetchMock).toHaveBeenCalledTimes(calls)
    expect(console.error).toHaveBeenCalledTimes(logs)
    expect(JSON.stringify(vi.mocked(console.error).mock.calls)).not.toContain('jane')
  })
})

describe('content', () => {
  it('escapes the name and copes without one', () => {
    expect(buildWelcomeEmail('<b>x</b>').html).not.toContain('<b>')
    expect(buildWelcomeEmail('').text.startsWith('Hello,\n')).toBe(true)
  })
  it('the header picture and font it links to exist on the site', () => {
    const paths = [...buildWelcomeEmail('').html.matchAll(/\/brand\/email\/[\w.-]+/g)].map((m) => m[0])
    expect(paths).toHaveLength(2)
    for (const path of paths) expect(existsSync(`public${path}`)).toBe(true)
  })
})
