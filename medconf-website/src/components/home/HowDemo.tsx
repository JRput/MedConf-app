'use client'

// src/components/home/HowDemo.tsx
//
// D's live demo, driven by the How-it-works line (mockup E). Static example UI on a pausable virtual clock: no
// query, no real event, fee, CPD value or venue; the window and the hint both say "Example". Loaded as its own
// chunk by HowStage, only where the panel shows (>= 1024 px).
//
// Each step plays ONCE when its stop is reached or picked (`step`); `still` (reduced motion) shows the step's
// finished frame at once. The clock runs only while the panel is at least 30 % on screen, the tab is visible and
// the page's "Pause motion" is off; it ignores hover (the scroll-driven panel always plays the lit stop's step).
// States are words in `data-st` on the window (how.module.css), set here and never by React, so a re-render
// cannot undo them; one requestAnimationFrame loop at a time, nothing else per frame.

import * as React from 'react'
import { Bookmark, Calendar, Check, ChevronDown, Download, Rss } from 'lucide-react'
import { homeMotion } from '@/lib/home/pause'
import { HOW_STEP_SAY } from '@/lib/home/how'
import h from './how.module.css'

type Act = [number, () => void]

const ALL = ['f-on', 'saved', 'toast-on', 'cal-on', 'cal-done', 'panel-on', 'tl-on', 'today-moved', 'log-on', 'logged', 'connect-on', 'going']

interface Controller {
  go(step: number, opts: { still: boolean; announce: boolean }): void
  destroy(): void
}

function createController(win: HTMLElement, total: string): Controller {
  const R = (n: string) => win.querySelector<HTMLElement>(`[data-r="${n}"]`)!
  const countEl = R('count')
  const sr = win.querySelector<HTMLElement>('[data-sr]')!
  const flags = new Set<string>()
  const apply = () => {
    win.dataset.st = Array.from(flags).join(' ')
  }
  const on = (f: string) => {
    flags.add(f)
    apply()
  }
  const off = (f: string) => {
    flags.delete(f)
    apply()
  }
  const reducedMq = window.matchMedia('(prefers-reduced-motion: reduce)')

  let countRaf = 0
  const fmt = (n: number) => Math.round(n).toLocaleString('en-GB')
  const countTo = (from: number, to: number, dur: number) => {
    cancelAnimationFrame(countRaf)
    if (reducedMq.matches) {
      countEl.textContent = fmt(to)
      return
    }
    const t0 = performance.now()
    const tick = (now: number) => {
      const k = Math.min(1, (now - t0) / dur)
      countEl.textContent = fmt(from + (to - from) * (1 - Math.pow(1 - k, 3)))
      countRaf = k < 1 ? requestAnimationFrame(tick) : 0
    }
    countRaf = requestAnimationFrame(tick)
  }
  const totalN = Number(total.replace(/[^\d]/g, '')) || 1857

  // Calendar menu: below its button; with no room below, beside it (inside the panel); else above it.
  const showMenu = () => {
    const wb = win.querySelector<HTMLElement>('[data-wb]')!
    const btn = R('cal')
    const m = win.querySelector<HTMLElement>('[data-menu-el]')!
    const w = wb.getBoundingClientRect()
    const b = btn.getBoundingClientRect()
    const mh = m.offsetHeight
    const mw = m.offsetWidth
    m.style.top = ''
    m.style.left = ''
    if (!w.width || b.bottom + 6 + mh <= w.bottom - 6) win.dataset.menu = 'down'
    else if (b.right + 8 + mw <= w.right - 8) {
      win.dataset.menu = 'side'
      const parent = m.parentElement!.getBoundingClientRect()
      m.style.top = `${Math.min(0, Math.round(w.bottom - 6 - mh - b.top))}px`
      m.style.left = `${Math.round(b.right + 8 - parent.left)}px`
    } else win.dataset.menu = 'up'
    on('cal-on')
  }
  let used: HTMLElement | null = null
  const clearUse = () => {
    used?.removeAttribute('data-use')
    used = null
  }
  const point = (el: HTMLElement) => {
    clearUse()
    used = el
    el.setAttribute('data-use', '')
  }
  const tap = (el: HTMLElement) => {
    el.setAttribute('data-press', '')
    window.setTimeout(() => el.removeAttribute('data-press'), 160)
  }

  const STEPS: Array<{ d: number; acts: Act[] }> = [
    {
      d: 3000,
      acts: [
        [200, () => point(R('preset'))],
        [900, () => tap(R('preset'))],
        [
          1040,
          () => {
            on('f-on')
            countTo(totalN, 38, 700)
          },
        ],
      ],
    },
    {
      d: 4800,
      acts: [
        [150, () => point(R('save'))],
        [850, () => tap(R('save'))],
        [
          960,
          () => {
            on('saved')
            on('toast-on')
          },
        ],
        [
          1900,
          () => {
            off('toast-on')
            point(R('cal'))
          },
        ],
        [2500, () => tap(R('cal'))],
        [
          2600,
          () => {
            showMenu()
            clearUse()
          },
        ],
        [3200, () => point(R('gcal'))],
        [3800, () => tap(R('gcal'))],
        [
          3900,
          () => {
            on('cal-done')
            clearUse()
          },
        ],
      ],
    },
    {
      d: 4300,
      acts: [
        [60, () => off('cal-on')],
        [140, () => point(R('otitle'))],
        [760, () => tap(R('otitle'))],
        [
          860,
          () => {
            on('panel-on')
            clearUse()
          },
        ],
        [1350, () => on('tl-on')],
        [2500, () => on('today-moved')],
        [
          3050,
          () => {
            on('log-on')
            point(R('att'))
          },
        ],
        [3700, () => tap(R('att'))],
        [
          3820,
          () => {
            on('logged')
            clearUse()
          },
        ],
      ],
    },
    {
      d: 3300,
      acts: [
        [150, () => on('connect-on')],
        [1000, () => point(R('go'))],
        [1650, () => tap(R('go'))],
        [
          1760,
          () => {
            on('going')
            clearUse()
          },
        ],
      ],
    },
  ]
  // The finished frame of each step, for jumps and reduced motion.
  const END: Array<() => void> = [
    () => {
      on('f-on')
      cancelAnimationFrame(countRaf)
      countEl.textContent = '38'
    },
    () => {
      on('saved')
      off('toast-on')
      showMenu()
      on('cal-done')
    },
    () => {
      off('cal-on')
      on('panel-on')
      on('tl-on')
      on('today-moved')
      on('log-on')
      on('logged')
    },
    () => {
      on('connect-on')
      on('going')
    },
  ]

  let cur = 0
  let elapsed = 0
  let fired = 0
  let last: number | null = null
  let raf = 0
  let playing = false
  let inView = false

  const reset = () => {
    ALL.forEach((f) => flags.delete(f))
    apply()
    cancelAnimationFrame(countRaf)
    countEl.textContent = total
    clearUse()
  }
  const instantly = (fn: () => void) => {
    win.setAttribute('data-instant', '')
    fn()
    void win.offsetWidth
    requestAnimationFrame(() => win.removeAttribute('data-instant'))
  }
  const running = () => !reducedMq.matches && inView && !document.hidden && !homeMotion.isPaused() && playing

  const frame = (now: number) => {
    raf = 0
    if (!running()) {
      last = null
      return
    }
    if (last !== null) elapsed += Math.min(now - last, 64)
    last = now
    const acts = STEPS[cur].acts
    while (fired < acts.length && acts[fired][0] <= elapsed) {
      acts[fired][1]()
      fired++
    }
    if (elapsed >= STEPS[cur].d) {
      playing = false
      return
    }
    raf = requestAnimationFrame(frame)
  }
  const kick = () => {
    if (!raf && running()) raf = requestAnimationFrame(frame)
  }

  const io = new IntersectionObserver(
    ([en]) => {
      inView = en.isIntersecting
      kick()
    },
    { threshold: 0.3 }
  )
  io.observe(win)
  document.addEventListener('visibilitychange', kick)
  const unsub = homeMotion.subscribe(kick)
  // Reduced motion switched on mid-step: show that step finished.
  const onMotion = () => {
    if (!reducedMq.matches) return kick()
    cancelAnimationFrame(raf)
    raf = 0
    instantly(() => {
      reset()
      for (let k = 0; k <= cur; k++) END[k]()
      if (cur > 1) off('cal-on')
    })
    fired = STEPS[cur].acts.length
  }
  reducedMq.addEventListener('change', onMotion)

  return {
    go(n, { still, announce }) {
      const animate = !still && !reducedMq.matches && !homeMotion.isPaused()
      cur = n
      elapsed = 0
      fired = animate ? 0 : STEPS[n].acts.length
      last = null
      playing = animate
      instantly(() => {
        reset()
        for (let k = 0; k < n; k++) END[k]()
        if (n > 1) off('cal-on')
        if (!animate) END[n]()
      })
      sr.setAttribute('aria-live', announce ? 'polite' : 'off')
      sr.textContent = HOW_STEP_SAY[n] ?? ''
      kick()
    },
    destroy() {
      cancelAnimationFrame(raf)
      cancelAnimationFrame(countRaf)
      io.disconnect()
      unsub()
      document.removeEventListener('visibilitychange', kick)
      reducedMq.removeEventListener('change', onMotion)
    },
  }
}

export default function HowDemo({
  step,
  still,
  announce,
  eventCount,
}: {
  step: number
  still: boolean
  /** Increments when the visitor picks a stop: only then is the step announced. */
  announce: number
  eventCount: number
}) {
  const winRef = React.useRef<HTMLDivElement | null>(null)
  const ctrl = React.useRef<Controller | null>(null)
  const announced = React.useRef(announce)
  const total = eventCount.toLocaleString('en-GB')

  React.useEffect(() => {
    if (!winRef.current) return
    const c = createController(winRef.current, total)
    ctrl.current = c
    return () => {
      c.destroy()
      ctrl.current = null
    }
  }, [total])

  React.useEffect(() => {
    const picked = announce !== announced.current
    announced.current = announce
    ctrl.current?.go(step, { still, announce: picked })
  }, [step, still, announce, total])

  return (
    <div ref={winRef} className={h.win} role="region" aria-label="Example of MediCon in use, with example data">
      <div className={h.winBar} aria-hidden="true">
        <span className={h.cap}>Directory</span>
        <span className={`${h.badge} ${h.bEx}`}>Example</span>
      </div>
      <div className={h.wb} data-wb aria-hidden="true">
        <div className={h.dTop}>
          <div className={h.dChips}>
            <span className={`${h.dchip} ${h.dchipP}`} data-r="preset">
              <Check />
              <span>Oncology · UK · Spring</span>
            </span>
            <span className={h.dchip}>Any format</span>
          </div>
          <div className={h.dCount}>
            <b data-r="count">{total}</b> events
          </div>
        </div>
        <div className={h.dList}>
          <div className={`${h.dRows} ${h.dAll}`}>
            <Row day="12" mon="JAN" title="Critical Care Update Day" meta="Example society · London · In person" badges={[[h.bCourse, 'Course'], [h.bNew, 'New']]} />
            <Row day="20" mon="JAN" title="GP Update Course" meta="Example society · Salford · Hybrid" badges={[[h.bCourse, 'Course']]} />
            <Row day="03" mon="FEB" title="Paediatrics Annual Meeting" meta="Example society · Edinburgh · In person" badges={[[h.bConf, 'Conference']]} />
            <Row day="11" mon="FEB" title="Cardiology Study Day" meta="Example society · Online" badges={[[h.bCourse, 'Course']]} />
          </div>
          <div className={`${h.dRows} ${h.dOnc}`}>
            <div className={h.drow}>
              <div className={h.ddate}>
                18<small>MAR</small>
              </div>
              <div>
                <h4 data-r="otitle">Oncology Congress</h4>
                <div className={h.m}>Example society · London · In person</div>
                <div className={h.k}>
                  <span className={`${h.badge} ${h.bConf}`}>Conference</span>
                  <span className={`${h.badge} ${h.bDanger}`}>Abstracts close in 3 days</span>
                </div>
                <div className={h.dcalW}>
                  <span className={h.dcalHint}>Save it to add its dates to a calendar</span>
                  <span className={h.dcal} data-r="cal">
                    <Calendar />
                    Add to calendar
                    <ChevronDown />
                  </span>
                  <div className={h.cmenu} data-menu-el>
                    <div className={h.cmI} data-r="gcal">
                      <Calendar />
                      Google Calendar
                      <span className={`${h.ok} ${h.cmOk}`}>
                        <Check />
                        Added
                      </span>
                    </div>
                    <div className={h.cmI}>
                      <Calendar />
                      Apple Calendar
                    </div>
                    <div className={h.cmI}>
                      <Download />
                      Download .ics
                    </div>
                    <div className={h.cmI}>
                      <Rss />
                      Subscribe to calendar feed
                    </div>
                  </div>
                </div>
              </div>
              <span className={`${h.bm} ${h.bm1}`} data-r="save">
                <Bookmark />
              </span>
            </div>
            <Row day="09" mon="APR" title="Lung Cancer Study Day" meta="Example society · Salford · Hybrid" badges={[[h.bCourse, 'Course'], [h.bWarn, 'Early bird ends in 9 days']]} />
            <Row day="14" mon="MAY" title="Radiotherapy Workshop" meta="Example society · Edinburgh · In person" badges={[[h.bWork, 'Workshop']]} />
          </div>
        </div>
        <div className={h.dToast}>
          <Check />
          Saved · we&apos;ll remind you
        </div>
        <div className={h.dPanel}>
          <div className={h.back}>Directory / Oncology Congress</div>
          <h4>Oncology Congress</h4>
          <div className={h.m}>Example society · London · In person</div>
          <div className={h.lbl}>Key dates</div>
          <div className={h.dtl}>
            <div className={h.dtlTrack} />
            <div className={h.dtlFill} />
            <div className={h.todayRun}>
              <div className={`${h.dm} ${h.dm0}`}>
                <i className={h.iHi} />
                <b className={`${h.cHi} ${h.todayB}`}>Today</b>
              </div>
            </div>
            <div className={`${h.dm} ${h.dm1}`} style={{ left: '34%' }}>
              <i className={h.iDanger} />
              <span className={h.cDanger}>
                Abstracts close<small>in 3 days</small>
              </span>
            </div>
            <div className={`${h.dm} ${h.dm2}`} style={{ left: '67%' }}>
              <i className={h.iWarn} />
              <span className={h.cWarn}>
                Early bird ends<small>in 3 weeks</small>
              </span>
            </div>
            <div className={`${h.dm} ${h.dm3}`} style={{ left: '100%' }}>
              <i className={h.iBrand} />
              <span className={h.cBrand}>
                <span className={h.sA}>
                  Starts<small>in 2 months</small>
                </span>
                <span className={h.sB}>
                  On now<small>today</small>
                </span>
              </span>
            </div>
          </div>
          <div className={h.dLog}>
            <span className={h.q}>Went to it? Add it to your CPD log.</span>
            <span className={h.dAtt} data-r="att">
              I attended
            </span>
            <span className={h.dDone}>
              <Check />
              Logged to your CPD record
            </span>
          </div>
        </div>
        <div className={h.dConnect}>
          <div className={h.dcH}>
            <b>MediConnect</b>
            <span className={`${h.badge} ${h.bHi}`}>Coming soon</span>
          </div>
          <div className={h.dcEv}>Oncology Congress</div>
          <div className={h.dcBtns}>
            <span className={`${h.dcBtn} ${h.dcGo}`} data-r="go">
              <Check />
              <span>Going</span>
            </span>
            <span className={h.dcBtn}>Interested</span>
          </div>
          <div className={h.avs}>
            <i className={`${h.av} ${h.a1}`}>AK</i>
            <i className={`${h.av} ${h.a2}`}>RM</i>
            <i className={`${h.av} ${h.a3}`}>SO</i>
            <i className={`${h.av} ${h.a4}`}>JP</i>
            <i className={h.av}>+8</i>
            <span>12 colleagues going</span>
          </div>
          <p className={h.dcFine}>Counts show from 3 people. Profiles visible only to signed-in members.</p>
        </div>
      </div>
      <p className={h.srOnly} data-sr aria-live="off" />
    </div>
  )
}

function Row({ day, mon, title, meta, badges }: { day: string; mon: string; title: string; meta: string; badges: Array<[string, string]> }) {
  return (
    <div className={h.drow}>
      <div className={h.ddate}>
        {day}
        <small>{mon}</small>
      </div>
      <div>
        <h4>{title}</h4>
        <div className={h.m}>{meta}</div>
        <div className={h.k}>
          {badges.map(([cls, text]) => (
            <span key={text} className={`${h.badge} ${cls}`}>
              {text}
            </span>
          ))}
        </div>
      </div>
      <span className={h.bm}>
        <Bookmark />
      </span>
    </div>
  )
}
