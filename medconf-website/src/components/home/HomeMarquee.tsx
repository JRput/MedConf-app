'use client'

// src/components/home/HomeMarquee.tsx
//
// The ink band of moving words (mockup E, from A): solid and outlined poster words naming what the directory lists.
// The motion is pure CSS (home.module.css: two identical runs, translateX -50 %, 46 s linear); this island only
// holds the pause state and pauses the loop while the band is off screen or the tab is hidden. Without scripts or
// under reduced motion the words sit still and wrap, and the button is hidden. The list is read once by assistive
// tech (a visually hidden list); the moving copy is aria-hidden.
//
// Pause (WCAG 2.2.2): its own button (fixed label, aria-pressed) AND the hero's "Pause motion". The page-wide pause
// borrows the band; resuming the page gives the band back as the visitor left it (a band paused on its own stays
// paused), and pressing the band's button during a page-wide pause plays just the band.

import * as React from 'react'
import { Pause, Play } from 'lucide-react'
import { homeMotion, marqueePaused } from '@/lib/home/pause'
import s from './home.module.css'

const WORDS: ReadonlyArray<{ text: string; outline: boolean }> = [
  { text: 'Congresses', outline: false },
  { text: 'Courses', outline: true },
  { text: 'Workshops', outline: false },
  { text: 'CPD', outline: true },
  { text: 'Abstract deadlines', outline: false },
  { text: 'Early-bird prices', outline: true },
]

export function HomeMarquee({ label }: { label: string }) {
  const rootRef = React.useRef<HTMLElement | null>(null)
  const globalPaused = React.useSyncExternalStore(homeMotion.subscribe, homeMotion.isPaused, () => false)
  const epoch = React.useSyncExternalStore(homeMotion.subscribe, homeMotion.epoch, () => 0)
  const [own, setOwn] = React.useState(false)
  const [overrideEpoch, setOverrideEpoch] = React.useState<number | null>(null)
  const paused = marqueePaused(own, globalPaused, overrideEpoch, epoch)

  // Off screen or tab hidden: pause the CSS loop (a DOM flag, no re-render).
  React.useEffect(() => {
    const el = rootRef.current
    if (!el) return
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

  const toggle = () => {
    const next = !paused
    setOwn(next)
    setOverrideEpoch(globalPaused && !next ? epoch : null)
  }

  const run = (hidden: boolean) => (
    <div className={s.mqRun} aria-hidden={hidden || undefined}>
      {WORDS.map((w) => (
        <React.Fragment key={w.text}>
          <span className={w.outline ? `${s.mqWord} ${s.mqOutline}` : s.mqWord}>{w.text}</span>
          <span className={s.mqSep}>▸</span>
        </React.Fragment>
      ))}
    </div>
  )

  return (
    <section ref={rootRef} className={`band-ink ${s.mq}`} aria-label={label} data-paused={paused ? '' : undefined}>
      <ul className="sr-only">
        {WORDS.map((w) => (
          <li key={w.text}>{w.text}</li>
        ))}
      </ul>
      <div className={s.mqVp} aria-hidden="true">
        <div className={s.mqTrack}>
          {run(false)}
          {run(true)}
        </div>
      </div>
      <button type="button" className={s.mqPause} aria-pressed={paused} aria-label="Pause the moving words" onClick={toggle}>
        {paused ? <Play aria-hidden="true" /> : <Pause aria-hidden="true" />}
      </button>
    </section>
  )
}
