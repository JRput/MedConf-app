'use client'

// A small listbox / combobox kit for the Atlas menus, search and town picker: the text field keeps focus, ↑/↓ move
// the active option (aria-activedescendant), Enter picks, the mouse moves the highlight. Options are 44 px tall on
// touch screens. A pick says whether it came from the keyboard (Enter, or a click with no pointer: detail 0), so what
// it opens or closes can skip its animation (a keyboard action never animates).

import * as React from 'react'
import { cn } from '@/lib/utils'

export function useListNav(idPrefix: string, count: number, onPick: (index: number, fromKeyboard: boolean) => void, resetKey?: unknown) {
  const [active, setActive] = React.useState({ key: resetKey, i: 0 })
  const i = active.key === resetKey ? Math.min(active.i, Math.max(0, count - 1)) : 0
  if (active.key !== resetKey) setActive({ key: resetKey, i: 0 })

  const move = (next: number) => {
    setActive({ key: resetKey, i: next })
    document.getElementById(`${idPrefix}-${next}`)?.scrollIntoView({ block: 'nearest' })
  }
  const onKeyDown = (e: React.KeyboardEvent) => {
    if (!count) return
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      move(Math.min(count - 1, i + 1))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      move(Math.max(0, i - 1))
    } else if (e.key === 'Enter') {
      e.preventDefault()
      onPick(i, true)
    }
  }
  return { active: i, setActive: (n: number) => setActive({ key: resetKey, i: n }), onKeyDown }
}

export function Option({
  id,
  index,
  active,
  selected,
  onPick,
  onHover,
  className,
  children,
}: {
  id: string
  index: number
  active: boolean
  selected?: boolean
  /** true when the option was activated without a pointer (detail 0) */
  onPick: (fromKeyboard: boolean) => void
  onHover: () => void
  className?: string
  children: React.ReactNode
}) {
  return (
    <li
      id={id}
      role="option"
      data-index={index}
      aria-selected={selected ?? active}
      onMouseMove={onHover}
      onMouseDown={(e) => e.preventDefault()}
      onClick={(e) => onPick(e.detail === 0)}
      className={cn(
        'flex min-h-11 cursor-pointer items-center justify-between gap-3 rounded-lg px-2.5 py-1.5 text-left text-sm pointer-fine:min-h-9',
        active && 'bg-brand-subtle',
        className
      )}
    >
      {children}
    </li>
  )
}

export const COUNT = 'font-mono text-[0.6875rem] font-medium text-fg-muted'
export const LIST_HEAD = 'type-mono-label px-2.5 pt-2 pb-1 text-fg-muted'
export const FILTER_INPUT =
  'h-11 w-full rounded-lg border border-border bg-bg px-2.5 text-sm outline-none placeholder:text-fg-muted focus:border-brand pointer-fine:h-9'
