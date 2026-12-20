'use client'

import * as React from 'react'
import { usePathname } from 'next/navigation'
import Lenis from 'lenis'
import { useAuth } from '@/hooks/useAuth'
import {
  LENIS_PREVENT_SELECTOR,
  SCROLL_LERP,
  scrollModeFor,
  smoothScrollEnabled,
  type ScrollMode,
} from '@/lib/motion/scroll-mode'

/**
 * Smooth scrolling (Lenis, MIT, ~13 kB; no cookies/storage/network). Mounted once in layout.tsx.
 *
 * Mode by route (`scrollModeFor`): STRONG (lerp 0.09) on public pages, MILD (0.2) elsewhere.
 * OFF under prefers-reduced-motion and on touch-first devices (`pointer: coarse`): the instance
 * is destroyed and the browser's native scrolling takes over; it follows the OS setting live.
 *
 * Interaction with the rest of the page (Level-2 decisions, documented here):
 *  - Anything inside `[data-lenis-prevent]`, or a Radix menu / dialog / sheet / listbox /
 *    popper / ScrollArea (see LENIS_PREVENT_SELECTOR), keeps native wheel scrolling: Lenis'
 *    `prevent` callback returns true for those nodes.
 *  - While Radix locks body scroll (react-remove-scroll sets `data-scroll-locked` on <body>),
 *    Lenis is paused with `stop()` and resumed with `start()`, observed via MutationObserver.
 *  - Anchor links and `scrollIntoView` stay NATIVE (`anchors: false`, no CSS smooth-scroll):
 *    they jump instantly, honour `scroll-margin-top`, and Lenis syncs to the new position from
 *    the scroll event. Route changes use Next's own scroll-to-top, which Lenis likewise follows.
 *  - No `autoToggle`/`syncTouch`: touch is never smoothed.
 */
export function SmoothScroll() {
  const pathname = usePathname()
  const { user, loading } = useAuth()
  // While the session is still resolving, "/" is treated as signed out (the public front door).
  const mode: ScrollMode = scrollModeFor(pathname ?? '/', !loading && !!user)

  const lenisRef = React.useRef<Lenis | null>(null)
  const modeRef = React.useRef<ScrollMode>(mode)
  React.useEffect(() => {
    modeRef.current = mode
  }, [mode])

  React.useEffect(() => {
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)')
    const coarse = window.matchMedia('(pointer: coarse)')
    let observer: MutationObserver | null = null

    const destroy = () => {
      observer?.disconnect()
      observer = null
      lenisRef.current?.destroy()
      lenisRef.current = null
    }

    const create = () => {
      const lenis = new Lenis({
        autoRaf: true,
        lerp: SCROLL_LERP[modeRef.current],
        smoothWheel: true,
        anchors: false,
        // Respect Radix surfaces and explicit opt-outs.
        prevent: (node: Element) => !!node.closest?.(LENIS_PREVENT_SELECTOR),
      })
      lenisRef.current = lenis

      const sync = () => {
        if (document.body.hasAttribute('data-scroll-locked')) lenis.stop()
        else lenis.start()
      }
      observer = new MutationObserver(sync)
      observer.observe(document.body, { attributes: true, attributeFilter: ['data-scroll-locked'] })
      sync()
    }

    const apply = () => {
      const on = smoothScrollEnabled({ reducedMotion: reduced.matches, coarsePointer: coarse.matches })
      if (on && !lenisRef.current) create()
      else if (!on && lenisRef.current) destroy()
    }

    apply()
    reduced.addEventListener('change', apply)
    coarse.addEventListener('change', apply)
    return () => {
      reduced.removeEventListener('change', apply)
      coarse.removeEventListener('change', apply)
      destroy()
    }
  }, [])

  // Route (or sign-in state) changed: just retune the existing instance.
  React.useEffect(() => {
    const lenis = lenisRef.current
    if (lenis) lenis.options.lerp = SCROLL_LERP[mode]
  }, [mode])

  return null
}
