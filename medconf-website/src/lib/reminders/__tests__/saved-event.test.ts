// @vitest-environment node
import { describe, it, expect, vi, afterEach } from 'vitest'
import { announceSavedChange, onSavedChange, SAVED_CHANGED_EVENT } from '../saved-event'

afterEach(() => vi.unstubAllGlobals())

function fakeWindow() {
  const target = new EventTarget()
  vi.stubGlobal('window', target)
  vi.stubGlobal('CustomEvent', class extends Event { detail: unknown; constructor(t: string, i?: { detail?: unknown }) { super(t); this.detail = i?.detail } })
  return target
}

describe('saved-event broadcast', () => {
  it('delivers only the matching conference, and stops after unsubscribe', () => {
    fakeWindow()
    const cb = vi.fn()
    const off = onSavedChange(7, cb)
    announceSavedChange(8, false)
    announceSavedChange(7, false)
    expect(cb).toHaveBeenCalledTimes(1)
    expect(cb).toHaveBeenCalledWith(false)
    off()
    announceSavedChange(7, true)
    expect(cb).toHaveBeenCalledTimes(1)
    expect(SAVED_CHANGED_EVENT).toBe('medconf:saved-changed')
  })
  it('is a no-op without a window', () => {
    expect(() => announceSavedChange(1, true)).not.toThrow()
    expect(onSavedChange(1, () => {})()).toBeUndefined()
  })
})
