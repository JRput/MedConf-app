'use client'

import * as React from 'react'
import { startsBelowFold, staggerIndex } from '@/lib/motion/reveal'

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

    const io = new IntersectionObserver(
      (entries) => {
        if (!entries.some((e) => e.isIntersecting)) return
        targets.forEach((t) => t.classList.add('rv-in'))
        io.disconnect() // once only
      },
      { rootMargin: '0px 0px -10% 0px', threshold: 0.05 }
    )
    io.observe(el)

    return () => {
      io.disconnect()
      targets.forEach((t) => {
        t.classList.remove('rv-pending', 'rv-blur', 'rv-in')
        t.style.removeProperty('--rv-i')
      })
    }
  }, [blur, stagger])

  return ref
}
