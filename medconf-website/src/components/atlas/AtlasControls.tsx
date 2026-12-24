'use client'

// Right-hand controls: Near me (primary), zoom in / out, reset to the whole globe, the list of events in view, and
// the theme. 44 px targets; zoom buttons are left to pinch on phones. The public teaser (`teaser`) shows zoom, reset,
// "List places" (in the list button's slot: every place and its count, the keyboard / screen-reader route to the
// places, F-ATLAS-P2 #3) and theme: Near me and the events-in-view list are signed-in features.

import * as React from 'react'
import { Globe2, List, LocateFixed, Maximize2, Minimize2, Minus, Moon, Plus, Sun } from 'lucide-react'
import { cn } from '@/lib/utils'

const ICON =
  'press grid size-11 place-items-center rounded-[10px] text-fg outline-none transition-colors duration-150 ' +
  'hover-fine:hover:bg-brand-subtle focus-visible:ring-2 focus-visible:ring-ring aria-pressed:bg-brand-subtle aria-pressed:text-brand-text'

export function AtlasControls({
  teaser = false,
  nearActive,
  listOpen,
  dark,
  nearMeRef,
  onNearMe,
  onZoomIn,
  onZoomOut,
  onReset,
  onList,
  onTheme,
  fullscreenSupported = false,
  fullscreenActive = false,
  onFullscreen,
  placesOpen,
  placesRef,
  placesId,
  onPlaces,
  children,
}: {
  /** public teaser: no Near me button, no list button */
  teaser?: boolean
  nearActive?: boolean
  listOpen?: boolean
  dark: boolean
  nearMeRef?: React.RefObject<HTMLButtonElement | null>
  /** fromKeyboard (here and below): pressed with Enter / Space (click detail 0), so what it opens or closes is instant */
  onNearMe?: (fromKeyboard: boolean) => void
  onZoomIn: () => void
  onZoomOut: () => void
  onReset: (fromKeyboard: boolean) => void
  onList?: (fromKeyboard: boolean) => void
  onTheme: () => void
  /** the browser can do full screen (decided on the client after mount; false renders no button) */
  fullscreenSupported?: boolean
  fullscreenActive?: boolean
  onFullscreen?: () => void
  /** teaser only: the Places list is open */
  placesOpen?: boolean
  placesRef?: React.RefObject<HTMLButtonElement | null>
  /** teaser only: the id of the Places list (aria-controls) */
  placesId?: string
  /** teaser only: open / close the Places list (true when pressed from the keyboard: no animation) */
  onPlaces?: (fromKeyboard: boolean) => void
  /** the Near me consent card, placed beside the button */
  children?: React.ReactNode
}) {
  return (
    <div
      className={cn(
        'absolute top-[78px] right-3 z-[15] flex flex-col items-end gap-2.5 max-sm:top-auto max-sm:right-2 max-sm:gap-2',
        // phones: just above the bottom bar, whose measured height is --atlas-bottom (useBottomInset)
        teaser ? 'max-sm:bottom-[calc(var(--atlas-bottom,158px)+10px)]' : 'max-sm:bottom-[calc(var(--atlas-bottom,188px)+10px)]'
      )}
    >
      {!teaser && (
        <div className="relative max-sm:order-2">
          <button
            ref={nearMeRef}
            type="button"
            aria-haspopup="dialog"
            aria-pressed={nearActive}
            onClick={(e) => onNearMe?.(e.detail === 0)}
            className="press inline-flex h-11 items-center gap-2 rounded-xl bg-brand pr-4 pl-3.5 text-sm font-semibold text-fg-onbrand shadow-[var(--atlas-shadow)] outline-none transition-colors duration-150 hover-fine:hover:bg-brand-hover focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
          >
            <LocateFixed className="size-[18px]" aria-hidden />
            Near me
          </button>
          {children}
        </div>
      )}
      <div role="toolbar" aria-label="Map controls" aria-orientation="vertical" className="flex flex-col gap-0.5 rounded-[14px] border border-border bg-surface p-1 shadow-[var(--atlas-shadow)]">
        <button type="button" aria-label="Zoom in" onClick={onZoomIn} className={cn(ICON, 'max-sm:hidden')}>
          <Plus className="size-[18px]" aria-hidden />
        </button>
        <button type="button" aria-label="Zoom out" onClick={onZoomOut} className={cn(ICON, 'max-sm:hidden')}>
          <Minus className="size-[18px]" aria-hidden />
        </button>
        <span aria-hidden className="mx-1.5 my-0.5 h-px bg-border max-sm:hidden" />
        <button type="button" aria-label="Reset view to the whole globe" onClick={(e) => onReset(e.detail === 0)} className={ICON}>
          <Globe2 className="size-[18px]" aria-hidden />
        </button>
        {fullscreenSupported && (
          <button
            type="button"
            aria-label={fullscreenActive ? 'Exit full screen' : 'Enter full screen'}
            onClick={onFullscreen}
            className={ICON}
          >
            {fullscreenActive ? <Minimize2 className="size-[18px]" aria-hidden /> : <Maximize2 className="size-[18px]" aria-hidden />}
          </button>
        )}
        {!teaser && (
          <button type="button" aria-label="List the events in view" aria-pressed={listOpen} onClick={(e) => onList?.(e.detail === 0)} className={ICON}>
            <List className="size-[18px]" aria-hidden />
          </button>
        )}
        {teaser && onPlaces && (
          <button
            ref={placesRef}
            type="button"
            aria-label="List places"
            aria-expanded={!!placesOpen}
            aria-controls={placesId}
            onClick={(e) => onPlaces(e.detail === 0)}
            className={cn(ICON, 'aria-expanded:bg-brand-subtle aria-expanded:text-brand-text')}
          >
            <List className="size-[18px]" aria-hidden />
          </button>
        )}
        <button type="button" aria-label={dark ? 'Switch to light mode' : 'Switch to dark mode'} onClick={onTheme} className={ICON}>
          {dark ? <Sun className="size-[18px]" aria-hidden /> : <Moon className="size-[18px]" aria-hidden />}
        </button>
      </div>
    </div>
  )
}
