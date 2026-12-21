'use client'

// src/components/home/PauseMotionButton.tsx
//
// The hero's one "Pause motion" control (WCAG 2.2.2): it stops every loop on the homepage at once (globe, moving
// words, demo, live-dot pulse) through the homeMotion store. Fixed label, state in aria-pressed only. Hidden by CSS
// when nothing loops (scripts off, reduced motion). Leaving the page clears the switch.

import * as React from 'react'
import { homeMotion } from '@/lib/home/pause'
import s from './home.module.css'

export function PauseMotionButton() {
  const paused = React.useSyncExternalStore(homeMotion.subscribe, homeMotion.isPaused, () => false)
  React.useEffect(() => () => homeMotion.setPaused(false), [])
  return (
    <button
      type="button"
      className={s.pp}
      aria-pressed={paused}
      title="Pauses the globe, the moving words and the demo"
      onClick={() => homeMotion.setPaused(!homeMotion.isPaused())}
    >
      Pause motion
    </button>
  )
}
