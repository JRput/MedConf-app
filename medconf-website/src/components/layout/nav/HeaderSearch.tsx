'use client'

// Header search for signed-in users: a real GET form to /conferences?q=. No animation
// (search is a frequent, keyboard-driven path).
//
// Cmd/Ctrl+K: focuses this field everywhere EXCEPT on the directory list (`/conferences`),
// where DirectoryClient mounts <CommandPalette/>, which owns the shortcut and calls
// preventDefault on a window listener. Skipping by pathname (not by listener order) means
// exactly one handler ever acts on the keystroke.

import { useEffect, useRef, useState, useSyncExternalStore } from 'react'
import { usePathname, useRouter } from 'next/navigation'
import { Search } from 'lucide-react'
import { cn } from '@/lib/utils'

/** Routes where the directory CommandPalette is mounted and owns Cmd/Ctrl+K. */
export const PALETTE_PATHS = ['/conferences']

export function paletteOwnsShortcut(pathname: string | null): boolean {
  return pathname != null && PALETTE_PATHS.includes(pathname)
}

/** "⌘K" on Apple platforms, "Ctrl K" elsewhere. */
export function shortcutHint(platform: string): string {
  return /mac|iphone|ipad|ipod/i.test(platform) ? '⌘K' : 'Ctrl K'
}

function platformOf(nav: Navigator): string {
  const uaData = (nav as Navigator & { userAgentData?: { platform?: string } }).userAgentData
  return uaData?.platform || nav.platform || ''
}

const subscribeNever = () => () => {}
const clientHint = () => shortcutHint(platformOf(navigator))
const serverHint = () => null

export function HeaderSearch({ className, compact = false, autoFocus = false, onDone }: { className?: string; compact?: boolean; autoFocus?: boolean; onDone?: () => void }) {
  const router = useRouter()
  const pathname = usePathname()
  const inputRef = useRef<HTMLInputElement>(null)
  const [term, setTerm] = useState('')
  // The shortcut hint names the platform's key. Hidden until mounted (the server cannot know the platform).
  const hint = useSyncExternalStore(subscribeNever, clientHint, serverHint)

  useEffect(() => {
    if (compact) return // the phone row has no shortcut
    if (paletteOwnsShortcut(pathname)) return
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        // Below 1024 px this field is display:none (offsetParent is null): leave the keystroke to the browser.
        const input = inputRef.current
        if (!input || input.offsetParent === null) return
        e.preventDefault()
        input.focus()
        input.select()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [pathname, compact])

  return (
    <form
      action="/conferences"
      method="get"
      role="search"
      className={className}
      onSubmit={(e) => {
        e.preventDefault()
        const q = term.trim()
        router.push(q ? `/conferences?q=${encodeURIComponent(q)}` : '/conferences')
        onDone?.()
      }}
    >
      <label htmlFor={compact ? 'header-search-m' : 'header-search'} className="sr-only">
        Search medical conferences, courses and CPD events
      </label>
      <div className="relative">
        <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-fg-subtle" aria-hidden />
        <input
          ref={inputRef}
          id={compact ? 'header-search-m' : 'header-search'}
          name="q"
          type="search"
          autoComplete="off"
          autoFocus={autoFocus}
          value={term}
          onChange={(e) => setTerm(e.target.value)}
          placeholder="Search events, societies…"
          className={cn(
            'h-10 w-full rounded-lg border border-border bg-surface pr-12 pl-9 text-[0.875rem] text-fg placeholder:text-fg-subtle',
            'transition-colors duration-150 hover-fine:hover:border-border-strong',
            'focus-visible:border-brand focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none',
            compact && 'h-11 pr-3 text-base'
          )}
        />
        {!compact && hint && !paletteOwnsShortcut(pathname) && (
          <kbd className="pointer-events-none absolute top-1/2 right-2.5 -translate-y-1/2 rounded border border-border px-1.5 py-px font-mono text-[0.6875rem] text-fg-subtle">
            {hint}
          </kbd>
        )}
      </div>
    </form>
  )
}
