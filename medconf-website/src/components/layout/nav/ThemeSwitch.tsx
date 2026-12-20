'use client'

// Light/dark switch for the menus. Same two-state logic as components/theme/ThemeToggle
// (resolvedTheme, inert placeholder before mount) but shaped for a menu row: the desktop
// pop-out needs it to be a real menu item (Radix menus swallow Tab, so a plain button
// inside would be unreachable from the keyboard) and stay open when chosen.

import * as React from 'react'
import { useTheme } from 'next-themes'
import { Moon, Sun } from 'lucide-react'
import { DropdownMenuItem } from '@/components/ui/dropdown-menu'
import { cn } from '@/lib/utils'

function useThemeSwitch() {
  const { resolvedTheme, setTheme } = useTheme()
  const [mounted, setMounted] = React.useState(false)
  React.useEffect(() => setMounted(true), [])
  const isDark = resolvedTheme === 'dark'
  return { mounted, isDark, toggle: () => setTheme(isDark ? 'light' : 'dark') }
}

const LABEL = (isDark: boolean) => (isDark ? 'Switch to light theme' : 'Switch to dark theme')

/** Icon-only theme switch as a menu item (last row of the desktop pop-out, so keyboard focus opens on the first link). */
export function ThemeMenuItem({ className }: { className?: string }) {
  const { mounted, isDark, toggle } = useThemeSwitch()
  if (!mounted) return <span aria-hidden className={cn('size-11 shrink-0', className)} />
  return (
    <DropdownMenuItem
      aria-label={LABEL(isDark)}
      onSelect={(e) => {
        e.preventDefault() // keep the menu open: it is a switch, not a destination
        toggle()
      }}
      className={cn('press size-11 shrink-0 justify-center rounded-md border border-border p-0', className)}
    >
      {isDark ? <Sun className="size-[18px]" strokeWidth={1.75} aria-hidden /> : <Moon className="size-[18px]" strokeWidth={1.75} aria-hidden />}
    </DropdownMenuItem>
  )
}

/** Labelled theme switch row for the phone sheet (44 px target). */
export function ThemeSheetRow({ className }: { className?: string }) {
  const { mounted, isDark, toggle } = useThemeSwitch()
  if (!mounted) return <span aria-hidden className={cn('size-11 shrink-0', className)} />
  return (
    <button
      type="button"
      onClick={toggle}
      aria-label={LABEL(isDark)}
      className={cn(
        'press inline-flex size-11 shrink-0 items-center justify-center rounded-md border border-border text-fg-muted hover-fine:hover:bg-surface-hover hover-fine:hover:text-fg',
        'focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none',
        className
      )}
    >
      {isDark ? <Sun className="size-[18px]" strokeWidth={1.75} aria-hidden /> : <Moon className="size-[18px]" strokeWidth={1.75} aria-hidden />}
    </button>
  )
}
