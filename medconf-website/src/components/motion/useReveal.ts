'use client'

import * as React from 'react'
import {
  REVEAL_FALLBACK_MS,
  revealCleanupDelay,
  startsBelowFold,
  staggerIndex,
  unreachableByScroll,
} from '@/lib/motion/reveal'

export type RevealOptions = {
  /** Adds a <=4px blur to the entrance (public headings only). */
  blur?: boolean
  /** Reveal the direct children one after another (40 ms apart, max 6 steps). */
  stagger?: boolean
}

/**
 * Scroll reveal. Attach the returned ref to an element.
 *
 * Safety contract (KINETIC_BUILD_RULES): the element is fully visible with JS off, on the
 * server-rendered HTML and at first paint. After hydration it is hidden ONLY if it starts
 * below the fold, then released once, the first time it scrolls into view. Elements already
 * on screen at mount are never touched. Classes live in globals.css (`.rv-*`); this hook only
 * toggles them through classList, so React never re-renders for an animation.
 * Reduced motion: the same classes are used and CSS turns movement/blur off, leaving a fade.
 */
export function useReveal<T extends HTMLElement = HTMLElement>({ blur = false, stagger = false }: RevealOptions = {}) {
  const ref = React.useRef<T | null>(null)

  React.useEffect(() => {
    const el = ref.current
    if (!el || typeof IntersectionObserver === 'undefined') return

    const targets: HTMLElement[] = stagger ? (Array.from(el.children) as HTMLElement[]) : [el]
    if (targets.length === 0) return
    if (!startsBelowFold(el.getBoundingClientRect().top, window.innerHeight)) return

    targets.forEach((t, i) => {
      t.classList.add('rv-pending')
      if (blur) t.classList.add('rv-blur')
      if (stagger) t.style.setProperty('--rv-i', String(staggerIndex(i)))
    })

    let cleanupTimer: ReturnType<typeof setTimeout> | undefined
    const release = () => {
      targets.forEach((t) => t.classList.add('rv-in'))
      // M2: once the transition has finished hand the element back to its own styles.
      cleanupTimer = setTimeout(() => {
        targets.forEach((t) => {
          t.classList.remove('rv-pending', 'rv-blur', 'rv-in')
          t.style.removeProperty('--rv-i')
        })
      }, revealCleanupDelay(targets.length))
    }

    const io = new IntersectionObserver(
      (entries) => {
        if (!entries.some((e) => e.isIntersecting)) return
        io.disconnect() // once only
        window.clearTimeout(fallbackTimer)
        release()
      },
      // bottom margin 0 so elements at the very end of a page can still intersect
      { rootMargin: '0px', threshold: 0.05 }
    )
    io.observe(el)

    // L1: an element that can never scroll into view (short page) must not stay hidden.
    const fallbackTimer = window.setTimeout(() => {
      const r = el.getBoundingClientRect()
      const doc = document.documentElement
      if (unreachableByScroll(r.top, window.innerHeight, window.scrollY, doc.scrollHeight) || r.top < window.innerHeight) {
        io.disconnect()
        release()
      }
    }, REVEAL_FALLBACK_MS)

    return () => {
      io.disconnect()
      window.clearTimeout(fallbackTimer)
      clearTimeout(cleanupTimer)
      targets.forEach((t) => {
        t.classList.remove('rv-pending', 'rv-blur', 'rv-in')
        t.style.removeProperty('--rv-i')
      })
    }
  }, [blur, stagger])

  return ref
}
