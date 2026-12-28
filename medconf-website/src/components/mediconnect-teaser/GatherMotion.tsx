'use client'

// src/components/mediconnect-teaser/GatherMotion.tsx
//
// The only script of the "MediConnect, coming soon" page. It moves the picture on by writing `data-beat` on server-
// rendered nodes; the stylesheet does the rest with interruptible transitions, so scrolling back plays it backwards.
//  - wide screens, motion allowed: one hall is pinned beside the steps (CSS); the step on the middle line of the
//    screen sets its beat.
//  - phones and tablets: each step has its own still. One that starts below the fold is put back by one beat and
//    released the first time it is properly on screen.
//  - reduced motion, or no script: nothing here runs on the stills, which are complete as served.
// IntersectionObserver only: no scroll listener, no React state, nothing stored.

import * as React from 'react'

const setBeat = (el: HTMLElement | null, beat: number) => {
  if (el) el.dataset.beat = String(beat)
}

export function GatherMotion({ className, children }: { className?: string; children: React.ReactNode }) {
  const ref = React.useRef<HTMLDivElement>(null)

  React.useEffect(() => {
    const root = ref.current
    if (!root || typeof IntersectionObserver === 'undefined') return

    const steps = Array.from(root.querySelectorAll<HTMLElement>('[data-step]'))
    const live = root.querySelector<HTMLElement>('[data-live] [data-beat]')
    const stills = Array.from(root.querySelectorAll<HTMLElement>('[data-still] [data-beat]'))

    const show = (k: number) => {
      setBeat(live, k)
      steps.forEach((s, i) => s.toggleAttribute('data-on', i === Math.max(0, k - 1)))
    }
    const middle = new IntersectionObserver(
      (entries) => {
        for (const en of entries) {
          const k = steps.indexOf(en.target as HTMLElement) + 1
          if (en.isIntersecting) show(k)
          else if (k === 1 && en.boundingClientRect.top > window.innerHeight / 2) show(0)
          else if (k === steps.length && en.boundingClientRect.bottom < window.innerHeight / 2) show(k)
        }
      },
      { rootMargin: '-50% 0px -50% 0px' }
    )
    steps.forEach((s) => middle.observe(s))

    let seen: IntersectionObserver | null = null
    if (window.matchMedia('(prefers-reduced-motion: no-preference)').matches) {
      seen = new IntersectionObserver(
        (entries) => {
          for (const en of entries) {
            if (!en.isIntersecting) continue
            const el = en.target as HTMLElement
            setBeat(el, Number(el.dataset.solo))
            seen?.unobserve(el)
          }
        },
        { rootMargin: '0px 0px -35% 0px' } // not a share of the still: a tall one never fits a small window
      )
      for (const el of stills) {
        if (el.getBoundingClientRect().top < window.innerHeight) continue
        setBeat(el, Number(el.dataset.solo) - 1)
        seen.observe(el)
      }
    }

    return () => {
      middle.disconnect()
      seen?.disconnect()
      stills.forEach((el) => setBeat(el, Number(el.dataset.solo)))
    }
  }, [])

  return (
    <div ref={ref} className={className}>
      {children}
    </div>
  )
}
