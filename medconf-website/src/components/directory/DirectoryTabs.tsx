'use client'

import * as React from 'react'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import type { DirectoryView } from '@/lib/for-you'

const LABEL: Record<DirectoryView, string> = { all: 'All events', foryou: 'For you' }

/**
 * All / For you (UX Brief E §1, owner decision 8). The tab lives in the URL (?view=foryou), so switching keeps every
 * filter and a refresh or shared link opens the same tab; "All" is the default. Manual activation: arrow keys move
 * focus, Enter or Space switches (a switch is a navigation, so it never fires on focus alone).
 *
 * The active-tab underline is one bar that slides to the new tab: it is 1 px wide, moved with translateX and scaled
 * to the tab's width (transform only, 200 ms, --ease-in-out). A change made from the keyboard, the first placement
 * and a resize all move it without animation. The bar is positioned imperatively (no render-time state), and until
 * it has been placed (server HTML, no JavaScript) each tab draws its own static underline, so the active state is
 * visible either way.
 */
export function DirectoryTabs({ value, onChange }: { value: DirectoryView; onChange: (view: DirectoryView) => void }) {
  const listRef = React.useRef<HTMLDivElement | null>(null)
  const barRef = React.useRef<HTMLSpanElement | null>(null)
  // Set by the last input device: a pointer press may animate the move, any key press may not.
  const pointerRef = React.useRef(false)
  const placedRef = React.useRef(false)

  const place = React.useCallback((animate: boolean) => {
    const list = listRef.current
    const bar = barRef.current
    const active = list?.querySelector<HTMLElement>('[data-state="active"]')
    if (!list || !bar || !active) return
    const reduced = typeof window.matchMedia === 'function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches
    bar.style.transition = animate && !reduced ? 'transform 200ms var(--ease-in-out)' : 'none'
    bar.style.transform = `translateX(${active.offsetLeft}px) scaleX(${active.offsetWidth})`
    list.dataset.indicator = 'on'
  }, [])

  React.useLayoutEffect(() => {
    place(placedRef.current && pointerRef.current)
    placedRef.current = true
  }, [value, place])

  React.useEffect(() => {
    const list = listRef.current
    if (!list) return
    const onResize = () => place(false)
    const ro = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(onResize) : null
    ro?.observe(list)
    window.addEventListener('resize', onResize)
    return () => {
      ro?.disconnect()
      window.removeEventListener('resize', onResize)
    }
  }, [place])

  return (
    <Tabs value={value} onValueChange={(v) => onChange(v === 'foryou' ? 'foryou' : 'all')} activationMode="manual" className="min-w-0">
      <TabsList
        ref={listRef}
        variant="line"
        className="relative h-11 w-full justify-start gap-1 border-b border-border pb-0 sm:w-max"
        aria-label="Directory view"
        onPointerDownCapture={() => {
          pointerRef.current = true
        }}
        onKeyDownCapture={() => {
          pointerRef.current = false
        }}
      >
        {(['all', 'foryou'] as const).map((v) => (
          <TabsTrigger
            key={v}
            value={v}
            className="press h-11 flex-none rounded-none px-3 text-[0.9375rem] text-fg-muted data-[state=active]:text-fg-strong group-data-[orientation=horizontal]/tabs:after:bottom-0 group-data-[indicator=on]/tabs-list:after:hidden"
          >
            {LABEL[v]}
          </TabsTrigger>
        ))}
        <span
          ref={barRef}
          aria-hidden
          data-tab-indicator
          className="pointer-events-none absolute -bottom-px left-0 h-0.5 w-px origin-left bg-brand opacity-0 group-data-[indicator=on]/tabs-list:opacity-100"
        />
      </TabsList>
    </Tabs>
  )
}
