import { describe, expect, it } from 'vitest'
import { shortcutHint, paletteOwnsShortcut } from '@/components/layout/nav/HeaderSearch'

describe('header search shortcut hint', () => {
  it('names the Command key on Apple platforms and Ctrl elsewhere', () => {
    expect(shortcutHint('MacIntel')).toBe('⌘K')
    expect(shortcutHint('macOS')).toBe('⌘K')
    expect(shortcutHint('iPad')).toBe('⌘K')
    expect(shortcutHint('Win32')).toBe('Ctrl K')
    expect(shortcutHint('Linux x86_64')).toBe('Ctrl K')
    expect(shortcutHint('')).toBe('Ctrl K')
  })
  it('the directory list owns the shortcut (no hint there)', () => {
    expect(paletteOwnsShortcut('/conferences')).toBe(true)
    expect(paletteOwnsShortcut('/dashboard')).toBe(false)
  })
})
