// F-A8 security LOW 4: browser fetches of /api/atlas give up after 20 s (then the existing error state), combined with
// the unmount abort; AbortSignal.any where the browser has it, a timer fallback where it does not.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ATLAS_FETCH_TIMEOUT_MS, timeoutSignal } from '@/lib/atlas/fetch-timeout'

afterEach(() => vi.useRealTimers())

describe('timeoutSignal', () => {
  it('20 seconds by default', () => {
    expect(ATLAS_FETCH_TIMEOUT_MS).toBe(20_000)
  })

  it('native path: aborts after the time with a TimeoutError', async () => {
    const t = timeoutSignal(20)
    expect(t.signal.aborted).toBe(false)
    await new Promise((r) => setTimeout(r, 60))
    expect(t.signal.aborted).toBe(true)
    expect((t.signal.reason as DOMException).name).toBe('TimeoutError')
  })

  it('native path: the unmount abort still aborts at once', () => {
    const ctrl = new AbortController()
    const t = timeoutSignal(20_000, ctrl.signal)
    ctrl.abort()
    expect(t.signal.aborted).toBe(true)
  })

  it('fallback without AbortSignal.any / timeout: a timer and a listener do the same, and done() clears them', () => {
    vi.useFakeTimers()
    const ctrl = new AbortController()
    const t = timeoutSignal(20_000, ctrl.signal, {})
    vi.advanceTimersByTime(19_999)
    expect(t.signal.aborted).toBe(false)
    vi.advanceTimersByTime(1)
    expect(t.signal.aborted).toBe(true)
    expect((t.signal.reason as DOMException).name).toBe('TimeoutError')

    const ctrl2 = new AbortController()
    const t2 = timeoutSignal(20_000, ctrl2.signal, {})
    ctrl2.abort()
    expect(t2.signal.aborted).toBe(true)

    const t3 = timeoutSignal(20_000, undefined, {})
    t3.done()
    vi.advanceTimersByTime(30_000)
    expect(t3.signal.aborted).toBe(false)
  })

  it('both browser fetches of /api/atlas use it', async () => {
    const { readFileSync } = await import('node:fs')
    const { join } = await import('node:path')
    const root = join(__dirname, '..', '..', '..')
    const app = readFileSync(join(root, 'components', 'atlas', 'AtlasApp.tsx'), 'utf8')
    expect(app).toMatch(/const timeout = timeoutSignal\(undefined, ctrl\.signal\)\s+fetch\('\/api\/atlas', \{ credentials: 'same-origin', signal: timeout\.signal \}\)/)
    const nearest = readFileSync(join(root, 'components', 'directory', 'NearestResults.tsx'), 'utf8')
    expect(nearest).toMatch(/fetch\('\/api\/atlas', \{ credentials: 'same-origin', signal: timeout\.signal \}\)/)
  })
})

describe('session expiry keeps the view (F-A8 L5)', () => {
  it('a 401 from /api/atlas signs in back to /atlas with the current query', async () => {
    const { readFileSync } = await import('node:fs')
    const { join } = await import('node:path')
    const app = readFileSync(join(__dirname, '..', '..', '..', 'components', 'atlas', 'AtlasApp.tsx'), 'utf8')
    expect(app).toContain("window.location.assign(loginHrefFor('/atlas', new URLSearchParams(window.location.search)))")
    const { loginHrefFor } = await import('@/lib/auth/gate')
    const href = loginHrefFor('/atlas', new URLSearchParams('specialty=oncology&month=2027-03&city=London~United+Kingdom'))
    const next = new URL(decodeURIComponent(href.split('next=')[1]), 'https://x.test')
    expect(next.pathname).toBe('/atlas')
    expect(Object.fromEntries(next.searchParams)).toEqual({ specialty: 'oncology', month: '2027-03', city: 'London~United Kingdom' })
  })
})
