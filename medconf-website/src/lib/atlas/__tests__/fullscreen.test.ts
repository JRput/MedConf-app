// Atlas full screen: feature detection, enter/exit, state follows the change event, keyboard lock, unmount cleanup.
import { describe, expect, it, vi } from 'vitest'
import {
  enterFullscreen,
  fullscreenSupported,
  isFullscreen,
  toggleFullscreen,
  watchFullscreen,
  type FsDocument,
  type FsEvents,
  type FsKeyboard,
} from '@/lib/atlas/fullscreen'

type FakeDoc = FsDocument & FsEvents & { fire: (type: string) => void }

function fakeDoc(over: Partial<FsDocument> = {}): FakeDoc {
  const handlers = new Map<string, Set<() => void>>()
  const doc: FakeDoc = {
    documentElement: {},
    addEventListener: (t, f) => {
      if (!handlers.has(t)) handlers.set(t, new Set())
      handlers.get(t)!.add(f)
    },
    removeEventListener: (t, f) => handlers.get(t)?.delete(f),
    fire: (t) => handlers.get(t)?.forEach((f) => f()),
    ...over,
  }
  return doc
}
const el = {} as Element

describe('feature detection', () => {
  it('standard, webkit-only, none', () => {
    expect(fullscreenSupported(fakeDoc({ fullscreenEnabled: true }))).toBe(true)
    expect(fullscreenSupported(fakeDoc({ webkitFullscreenEnabled: true }))).toBe(true)
    expect(fullscreenSupported(fakeDoc({}))).toBe(false)
    expect(fullscreenSupported(fakeDoc({ fullscreenEnabled: false }))).toBe(false)
    expect(fullscreenSupported(undefined)).toBe(false)
  })
  it('reads the standard or the webkit element', () => {
    expect(isFullscreen(fakeDoc({ fullscreenElement: el }))).toBe(true)
    expect(isFullscreen(fakeDoc({ webkitFullscreenElement: el }))).toBe(true)
    expect(isFullscreen(fakeDoc({}))).toBe(false)
  })
})

describe('enter / exit call the right API on the page element', () => {
  it('standard request, then standard exit', async () => {
    const request = vi.fn().mockResolvedValue(undefined)
    const exit = vi.fn().mockResolvedValue(undefined)
    const doc = fakeDoc({ documentElement: { requestFullscreen: request }, exitFullscreen: exit })
    expect(await enterFullscreen(doc)).toBe(true)
    expect(request).toHaveBeenCalledTimes(1)
    await toggleFullscreen({ ...doc, fullscreenElement: el }, undefined)
    expect(exit).toHaveBeenCalledTimes(1)
  })
  it('webkit request and webkit exit', async () => {
    const request = vi.fn()
    const exit = vi.fn()
    const doc = fakeDoc({ documentElement: { webkitRequestFullscreen: request }, webkitExitFullscreen: exit })
    expect(await enterFullscreen(doc)).toBe(true)
    expect(request).toHaveBeenCalledTimes(1)
    await toggleFullscreen({ ...doc, webkitFullscreenElement: el }, undefined)
    expect(exit).toHaveBeenCalledTimes(1)
  })
  it('a rejected or throwing request resolves false and changes nothing', async () => {
    const lock = vi.fn()
    const kb: FsKeyboard = { lock }
    const rejecting = fakeDoc({ documentElement: { requestFullscreen: () => Promise.reject(new Error('no')) } })
    expect(await enterFullscreen(rejecting)).toBe(false)
    await toggleFullscreen(rejecting, kb)
    const throwing = fakeDoc({ documentElement: { requestFullscreen: () => { throw new Error('no') } } })
    expect(await enterFullscreen(throwing)).toBe(false)
    await toggleFullscreen(throwing, kb)
    expect(lock).not.toHaveBeenCalled()
  })
})

describe('state follows the browser', () => {
  it('reports the real state on mount and on each change event (standard and webkit)', () => {
    const doc = fakeDoc({ fullscreenEnabled: true })
    const seen: Array<[boolean, boolean]> = []
    watchFullscreen(doc, undefined, (s, a) => seen.push([s, a]))
    expect(seen).toEqual([[true, false]])
    doc.fullscreenElement = el
    doc.fire('fullscreenchange')
    doc.fullscreenElement = null
    doc.fire('fullscreenchange')
    doc.webkitFullscreenElement = el
    doc.fire('webkitfullscreenchange')
    expect(seen.slice(1).map((x) => x[1])).toEqual([true, false, true])
  })
  it('a request that is never granted leaves state false (no local guess)', async () => {
    const doc = fakeDoc({ fullscreenEnabled: true, documentElement: { requestFullscreen: () => Promise.reject(new Error('x')) } })
    const seen: boolean[] = []
    watchFullscreen(doc, undefined, (_s, a) => seen.push(a))
    await toggleFullscreen(doc, undefined)
    expect(seen).toEqual([false])
  })
})

describe('keyboard lock', () => {
  it('locks Escape after entering and unlocks on leaving, only when present', async () => {
    const lock = vi.fn().mockResolvedValue(undefined)
    const unlock = vi.fn()
    const kb: FsKeyboard = { lock, unlock }
    const doc = fakeDoc({ fullscreenEnabled: true, documentElement: { requestFullscreen: () => Promise.resolve() }, exitFullscreen: () => Promise.resolve() })
    await toggleFullscreen(doc, kb)
    expect(lock).toHaveBeenCalledWith(['Escape'])
    doc.fullscreenElement = el
    await toggleFullscreen(doc, kb)
    expect(unlock).toHaveBeenCalledTimes(1)
    // the browser leaving fullscreen on its own also unlocks
    unlock.mockClear()
    const off = watchFullscreen(doc, kb, () => {})
    doc.fullscreenElement = null
    doc.fire('fullscreenchange')
    expect(unlock).toHaveBeenCalledTimes(1)
    off()
  })
  it('without navigator.keyboard nothing throws', async () => {
    const doc = fakeDoc({ documentElement: { requestFullscreen: () => Promise.resolve() }, exitFullscreen: () => Promise.resolve() })
    await expect(toggleFullscreen(doc, undefined)).resolves.toBeUndefined()
    await expect(toggleFullscreen(doc, {})).resolves.toBeUndefined()
    doc.fullscreenElement = el
    await expect(toggleFullscreen(doc, {})).resolves.toBeUndefined()
  })
  it('a lock that rejects is swallowed', async () => {
    const kb: FsKeyboard = { lock: () => Promise.reject(new Error('denied')) }
    const doc = fakeDoc({ documentElement: { requestFullscreen: () => Promise.resolve() } })
    await expect(toggleFullscreen(doc, kb)).resolves.toBeUndefined()
  })
})

describe('unmount cleanup', () => {
  it('exits fullscreen and unlocks the keyboard when the page is still in fullscreen', () => {
    const exit = vi.fn().mockResolvedValue(undefined)
    const unlock = vi.fn()
    const doc = fakeDoc({ fullscreenEnabled: true, fullscreenElement: el, exitFullscreen: exit })
    const cleanup = watchFullscreen(doc, { unlock }, () => {})
    cleanup()
    expect(exit).toHaveBeenCalledTimes(1)
    expect(unlock).toHaveBeenCalledTimes(1)
  })
  it('does nothing when not in fullscreen, and stops listening', () => {
    const exit = vi.fn()
    const doc = fakeDoc({ fullscreenEnabled: true, exitFullscreen: exit })
    const seen: boolean[] = []
    const cleanup = watchFullscreen(doc, undefined, (_s, a) => seen.push(a))
    cleanup()
    doc.fullscreenElement = el
    doc.fire('fullscreenchange')
    expect(exit).not.toHaveBeenCalled()
    expect(seen).toEqual([false])
  })
})

describe('toggleFullscreen after the Atlas has gone (F-ATLAS-P3 M1)', () => {
  it('leaves full screen and never locks Escape when the request lands after unmount', async () => {
    let resolve: () => void = () => {}
    const exitFullscreen = vi.fn(async () => {})
    const doc: FsDocument = {
      documentElement: { requestFullscreen: () => new Promise<void>((r) => { resolve = r }) },
      fullscreenEnabled: true,
      fullscreenElement: null,
      exitFullscreen,
    }
    const kb = { lock: vi.fn(async () => {}), unlock: vi.fn() }
    let disposed = false
    const pending = toggleFullscreen(doc, kb, () => disposed)
    disposed = true // the cleanup ran while the browser was still switching
    resolve()
    await pending
    expect(exitFullscreen).toHaveBeenCalledTimes(1)
    expect(kb.lock).not.toHaveBeenCalled()
  })
})
