'use client'

// src/components/mediconnect-teaser/HeroHall.tsx
//
// Holds the hero's picture and its "Pause motion" control (WCAG 2.2.2: the faces never stop moving on their own). The
// movement itself is CSS (teaser.module.css, driftX / driftY); this only sets two flags on the box: paused by the
// visitor, or off because the picture is off screen or the tab is hidden. Nothing is stored.

import * as React from 'react'
import s from '@/components/home/home.module.css'
import t from './teaser.module.css'

export function HeroHall({ children }: { children: React.ReactNode }) {
  const ref = React.useRef<HTMLDivElement>(null)
  const [paused, setPaused] = React.useState(false)

  React.useEffect(() => {
    const el = ref.current
    if (!el || typeof IntersectionObserver === 'undefined') return
    let onScreen = true
    const sync = () => el.toggleAttribute('data-off', !onScreen || document.hidden)
    const io = new IntersectionObserver(([e]) => {
      onScreen = e.isIntersecting
      sync()
    })
    io.observe(el)
    document.addEventListener('visibilitychange', sync)
    return () => {
      io.disconnect()
      document.removeEventListener('visibilitychange', sync)
    }
  }, [])

  return (
    <>
      <div ref={ref} className={t.heroHall} data-paused={paused ? '' : undefined} aria-hidden="true">
        {children}
      </div>
      <button type="button" className={`${s.pp} ${t.pause}`} aria-pressed={paused} onClick={() => setPaused((v) => !v)}>
        Pause motion
      </button>
    </>
  )
}
