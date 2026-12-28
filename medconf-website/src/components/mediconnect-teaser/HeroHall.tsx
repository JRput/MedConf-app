'use client'

// src/components/mediconnect-teaser/HeroHall.tsx
//
// Holds the hero's picture. The movement is CSS (teaser.module.css, driftX / driftY) and never starts for visitors who
// ask for reduced motion; this only stops it while the picture is off screen or the tab is hidden. Nothing is stored.

import * as React from 'react'
import t from './teaser.module.css'

export function HeroHall({ children }: { children: React.ReactNode }) {
  const ref = React.useRef<HTMLDivElement>(null)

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
    <div ref={ref} className={t.heroHall} aria-hidden="true">
      {children}
    </div>
  )
}
