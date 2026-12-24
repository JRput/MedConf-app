'use client'

// The public teaser's Places list (F-ATLAS-P2 #3, review R-P2 M2): the keyboard and screen-reader route to every place
// the globe shows. Opened from "List places" in the map controls; in the signed-in side panel's language (left panel
// on wide screens, bottom sheet on phones; atlas.css .atlas-places). Every place is a button named
// "<City>, <Country>, <n> upcoming events", largest first; pressing it opens that place's card at once (no motion: a
// list pick is a deliberate, repeatable action) and focus moves into the card; Escape closes the card and returns focus
// to the button that opened it, a second Escape closes the list (focus back on "List places").
// Places and counts only, exactly what the pins already show: no request, nothing stored.

import * as React from 'react'
import { X } from 'lucide-react'
import { cn } from '@/lib/utils'
import type { TeaserPlaceItem } from '@/lib/atlas/teaser'

const fmt = (n: number) => n.toLocaleString('en-GB')

export function AtlasTeaserPlaces({
  id,
  open,
  instant,
  items,
  activeKey,
  titleRef,
  onPick,
  onClose,
}: {
  id: string
  open: boolean
  /** opened / closed from the keyboard: no animation */
  instant: boolean
  items: readonly TeaserPlaceItem[]
  /** the place whose card is open */
  activeKey: string | null
  titleRef: React.RefObject<HTMLHeadingElement | null>
  onPick: (key: string, button: HTMLButtonElement) => void
  onClose: (fromKeyboard: boolean) => void
}) {
  const titleId = `${id}-title`
  return (
    <section
      id={id}
      aria-labelledby={titleId}
      inert={!open}
      data-state={open ? 'open' : 'closed'}
      data-instant={instant ? '' : undefined}
      className="atlas-places flex flex-col overflow-hidden rounded-[14px] border border-border bg-surface text-fg shadow-[var(--atlas-shadow-lg)]"
    >
      <div className="flex items-start justify-between gap-2 border-b border-border px-3.5 pt-3 pb-2.5">
        <div className="min-w-0 pt-0.5">
          <h2 id={titleId} ref={titleRef} tabIndex={-1} className="rounded-sm text-[0.9375rem] leading-snug font-semibold text-fg-strong outline-none">
            Places
          </h2>
          <p className="mt-0.5 text-[0.75rem] text-fg-muted">
            {fmt(items.length)} {items.length === 1 ? 'place' : 'places'}, most events first
          </p>
        </div>
        <button
          type="button"
          onClick={(e) => onClose(e.detail === 0)}
          aria-label="Close the list of places"
          className="press -mt-1 -mr-1.5 grid size-11 shrink-0 place-items-center rounded-[9px] text-fg-muted outline-none hover-fine:hover:bg-surface-hover hover-fine:hover:text-fg focus-visible:ring-2 focus-visible:ring-ring pointer-fine:size-8"
        >
          <X className="size-4" aria-hidden />
        </button>
      </div>
      <ul className="min-h-0 flex-1 overflow-y-auto overscroll-contain p-1.5" data-lenis-prevent>
        {items.map((p) => (
          <li key={p.key}>
            <button
              type="button"
              aria-label={p.label}
              aria-current={activeKey === p.key ? 'true' : undefined}
              onClick={(e) => onPick(p.key, e.currentTarget)}
              className={cn(
                'flex min-h-11 w-full items-center justify-between gap-3 rounded-[9px] px-2.5 py-1.5 text-left outline-none',
                'transition-colors duration-150 hover-fine:hover:bg-surface-hover focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset',
                activeKey === p.key && 'bg-brand-subtle hover-fine:hover:bg-brand-subtle'
              )}
            >
              <span className="min-w-0">
                <span className="block truncate text-sm font-medium text-fg">{p.city}</span>
                {p.country && <span className="block truncate text-[0.75rem] text-fg-muted">{p.country}</span>}
              </span>
              <span className="shrink-0 font-mono text-[0.75rem] text-fg-muted">{fmt(p.n)}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}
