'use client'

// src/components/home/HowStage.tsx
//
// The interactive part of "How it works" (mockup E): C's 4-stop route line driving ONE demo panel (HowDemo, loaded
// as its own chunk, only where the panel shows). Layout is CSS (how.module.css); this island adds behaviour:
//
//  sticky  (>= 1024 px, motion allowed): the stage is pinned while the section scrolls at normal speed. Four
//          sentinels in the scroll track are watched by IntersectionObserver against a reading line at half the
//          viewport: no scroll listener, no per-frame layout reads, no scroll hijack. Each entry's own rect gives the
//          whole state (lib/home/how.ts). The lit stop's step plays in the panel. Stops are buttons: they show the
//          step at once and bring the page to that stop's place (stopSmoothScroll first) so scroll and panel agree.
//  panel   (>= 1024 px, reduced motion): no sticky stage; stops switch the panel instantly to a still frame.
//  stacked (< 1024 px, and the server HTML): a vertical line; each stop is followed by its own still frame
//          (HowFrames); stops light once as they reach the lower third of the screen.
//
// React state changes only when the lit stop changes (four times per pass); the line's fill is written straight
// onto its three segment nodes.

import * as React from 'react'
import dynamic from 'next/dynamic'
import Link from 'next/link'
import { ArrowRight } from 'lucide-react'
import { stopSmoothScroll } from '@/components/motion/SmoothScroll'
import {
  fillsForStep,
  howMode,
  progressFromSentinel,
  segmentFills,
  stepFromProgress,
  stopBody,
  type HowMode,
  type HowStop,
} from '@/lib/home/how'
import h from './how.module.css'

const HowDemo = dynamic(() => import('./HowDemo'), {
  ssr: false,
  loading: () => <DemoShell />,
})

/** Same frame as the demo window, empty: holds the panel's place until the demo chunk arrives. */
function DemoShell() {
  return (
    <div className={h.win} aria-hidden="true">
      <div className={h.winBar}>
        <span className={h.cap}>Directory</span>
        <span className={`${h.badge} ${h.bEx}`}>Illustration</span>
      </div>
      <div className={h.wb} />
    </div>
  )
}

function useMedia(query: string): boolean {
  const subscribe = React.useCallback(
    (cb: () => void) => {
      const mq = window.matchMedia(query)
      mq.addEventListener('change', cb)
      return () => mq.removeEventListener('change', cb)
    },
    [query]
  )
  return React.useSyncExternalStore(
    subscribe,
    () => window.matchMedia(query).matches,
    () => false
  )
}

const THRESHOLDS = Array.from({ length: 51 }, (_, q) => q / 50)

export function HowStage({ stops, frames, eventCount, societyCount }: { stops: readonly HowStop[]; frames: React.ReactNode[]; eventCount: number; societyCount: number }) {
  const desktop = useMedia('(min-width: 1024px)')
  const reducedMotion = useMedia('(prefers-reduced-motion: reduce)')
  const mode: HowMode = howMode({ desktop, reducedMotion })

  const [step, setStep] = React.useState(0)
  const [lit, setLit] = React.useState<number>(0) // stacked: highest stop lit so far
  const [announce, setAnnounce] = React.useState(0) // bumps when the visitor picks a stop
  const segRefs = React.useRef<Array<HTMLElement | null>>([])
  const planIndex = stops.findIndex((s) => s.soon) - 1 // the dashed segment leads into the "coming soon" stop
  const sentinelRefs = React.useRef<Array<HTMLElement | null>>([])
  const stopRefs = React.useRef<Array<HTMLLIElement | null>>([])
  /** While a picked stop's scroll is under way the sentinels do not change the lit stop. */
  const locked = React.useRef(false)
  const lastProg = React.useRef<number[]>([0, 0, 0, 0])

  /** Write the line's fill onto the segment nodes (no React state). */
  const paint = React.useCallback(
    (fills: number[], vertical: boolean) => {
      segRefs.current.forEach((el, k) => {
        if (!el) return
        const f = Math.max(0, Math.min(1, fills[k] ?? 0))
        if (k === planIndex) {
          el.style.transform = ''
          el.style.clipPath = vertical ? `inset(0 0 ${((1 - f) * 100).toFixed(1)}% 0)` : `inset(0 ${((1 - f) * 100).toFixed(1)}% 0 0)`
        } else {
          el.style.clipPath = ''
          el.style.transform = `${vertical ? 'scaleY' : 'scaleX'}(${f.toFixed(3)})`
        }
      })
    },
    [planIndex]
  )

  // Sticky: sentinels drive the lit stop and the line.
  React.useEffect(() => {
    if (mode !== 'sticky') return
    const update = (prog: number[]) => {
      lastProg.current = prog
      paint(segmentFills(prog), false)
      if (locked.current) return
      setStep(stepFromProgress(prog))
    }
    const fromEntry = (en: IntersectionObserverEntry, line: number) => {
      const k = Number((en.target as HTMLElement).dataset.k)
      update(progressFromSentinel(k, en.boundingClientRect.top, en.boundingClientRect.height, line))
    }
    const below = new IntersectionObserver(
      (es) => {
        const en = es[es.length - 1]
        fromEntry(en, en.rootBounds ? en.rootBounds.bottom : window.innerHeight / 2)
      },
      { rootMargin: '0px 0px -50% 0px', threshold: THRESHOLDS }
    )
    // Catches jumps (Home, End, a stop click) that skip every sentinel's threshold.
    const whole = new IntersectionObserver(
      (es) => {
        const en = es[es.length - 1]
        fromEntry(en, (en.rootBounds ? en.rootBounds.bottom : window.innerHeight) / 2)
      },
      { threshold: [0, 1] }
    )
    sentinelRefs.current.forEach((el) => {
      if (!el) return
      below.observe(el)
      whole.observe(el)
    })
    const segs = segRefs.current
    return () => {
      below.disconnect()
      whole.disconnect()
      segs.forEach((el) => {
        if (el) {
          el.style.transform = ''
          el.style.clipPath = ''
        }
      })
    }
  }, [mode, paint])

  // Panel: the line shows the picked stop.
  React.useEffect(() => {
    if (mode === 'panel') paint(fillsForStep(step), false)
  }, [mode, step, paint])

  // Stacked: stops light once as they reach the lower third; the line fills behind them.
  React.useEffect(() => {
    if (mode !== 'stacked') return
    const io = new IntersectionObserver(
      (es) => {
        let top = -1
        es.forEach((en) => {
          if (en.isIntersecting || en.boundingClientRect.top < 0) top = Math.max(top, Number((en.target as HTMLElement).dataset.k))
        })
        if (top >= 0) setLit((cur) => Math.max(cur, top))
      },
      { rootMargin: '0px 0px -35% 0px', threshold: 0 }
    )
    stopRefs.current.forEach((el) => el && io.observe(el))
    const segs = segRefs.current
    return () => {
      io.disconnect()
      segs.forEach((el) => {
        if (el) {
          el.style.transform = ''
          el.style.clipPath = ''
        }
      })
    }
  }, [mode])
  React.useEffect(() => {
    if (mode === 'stacked') paint(fillsForStep(lit), true)
  }, [mode, lit, paint])

  const pick = (k: number) => {
    if (mode === 'stacked') {
      const el = stopRefs.current[k]?.querySelector('figure')
      if (el) {
        stopSmoothScroll()
        el.scrollIntoView({ block: 'nearest', behavior: reducedMotion ? 'auto' : 'smooth' })
      }
      return
    }
    setAnnounce((n) => n + 1)
    setStep(k)
    if (mode === 'panel') return
    // sticky: show the step now, then bring the page to that stop's place so scroll and panel agree
    locked.current = true
    const sn = sentinelRefs.current[k]
    if (sn) {
      stopSmoothScroll()
      sn.scrollIntoView({ block: 'start', behavior: 'smooth' })
    }
    const done = () => {
      window.clearTimeout(timer)
      locked.current = false
      setStep(stepFromProgress(lastProg.current))
    }
    const timer = window.setTimeout(done, 1400)
    if ('onscrollend' in window) window.addEventListener('scrollend', done, { once: true })
  }

  const isOn = (k: number) => (mode === 'stacked' ? k <= lit : k <= step)
  const row = mode !== 'stacked'

  return (
    <div className={h.track}>
      {stops.map((_, k) => (
        <i
          key={k}
          ref={(el) => {
            sentinelRefs.current[k] = el
          }}
          className={h.sn}
          data-k={k}
          aria-hidden="true"
          style={{ top: `calc(50svh - var(--hdr) + ${k} * var(--seg))` }}
        />
      ))}
      <div className={h.stage}>
        <ol className={h.route}>
          {stops.map((stop, k) => (
            <li
              key={stop.num}
              ref={(el) => {
                stopRefs.current[k] = el
              }}
              className={h.stop}
              data-k={k}
              data-on={isOn(k) ? '' : undefined}
            >
              {k < stops.length - 1 && (
                <span className={k === planIndex ? `${h.seg} ${h.plan}` : h.seg} aria-hidden="true">
                  <i
                    ref={(el) => {
                      segRefs.current[k] = el
                    }}
                  />
                </span>
              )}
              <span className={h.stn} aria-hidden="true">
                <b />
              </span>
              <h3 className={h.stopH}>
                <button
                  type="button"
                  className={h.stopBtn}
                  aria-controls={row ? 'how-live' : undefined}
                  aria-current={row && k === step ? 'step' : undefined}
                  onClick={() => pick(k)}
                >
                  <span className={h.num}>{stop.num}</span>
                  <span className={h.t}>
                    <span className={h.tt}>{stop.title}</span>
                    {stop.soon && <span className={h.soonBadge}>Coming soon</span>}
                  </span>
                </button>
              </h3>
              <p>
                {stop.lead && (
                  <>
                    <b>{stop.lead}</b>{' '}
                  </>
                )}
                {stopBody(stop, eventCount)}
              </p>
              {stop.fine && <p className={h.fine}>{stop.fine}</p>}
              {stop.link && (
                <Link href={stop.link.href} className={h.stopLink}>
                  {stop.link.label}
                  <ArrowRight aria-hidden="true" />
                </Link>
              )}
              {frames[k]}
            </li>
          ))}
        </ol>
        <div className={h.live} id="how-live">
          {row ? <HowDemo step={step} still={mode === 'panel'} announce={announce} eventCount={eventCount} societyCount={societyCount} /> : <DemoShell />}
          <p className={h.hint}>
            <span>{mode === 'panel' ? 'Pick a stop to see that step' : 'Scroll, or pick a stop, to play each step'}</span>
            <span>Illustration: invented events</span>
          </p>
        </div>
      </div>
    </div>
  )
}
