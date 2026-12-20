import { describe, expect, it } from 'vitest'
import { saveAction } from '../save-target'

describe('saveAction', () => {
  it('saves only when unsaved and a save is wanted', () => {
    expect(saveAction(false, true)).toBe('save')
  })
  it('unsaves only when saved and an unsave is wanted', () => {
    expect(saveAction(true, false)).toBe('unsave')
  })
  it('does nothing when already in the wanted state (a second Undo click is a no-op)', () => {
    expect(saveAction(true, true)).toBe('none')
    expect(saveAction(false, false)).toBe('none')
  })
})
