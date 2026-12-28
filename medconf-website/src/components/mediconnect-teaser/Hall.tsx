// src/components/mediconnect-teaser/Hall.tsx
//
// The picture on the "MediConnect, coming soon" page: rows of seats round one event card. `beat` is how far the story
// has got (0 empty hall, 1 you are going, 2 colleagues have taken their seats, 3 the filters pick three of them, 4 two
// people meet); every beat is a complete still in the server HTML, and teaser.module.css moves the faces between beats
// when GatherMotion changes `data-beat`. Drawn, not operable: spans only, and hidden from assistive tech (the page
// carries one text alternative). Server component.

import type { CSSProperties } from 'react'
import { Check } from 'lucide-react'
import { PEOPLE, SEATS, driftOf, faceOffsets } from './seating'
import t from './teaser.module.css'

const TINT = { 1: t.t1, 2: t.t2, 3: t.t3, 4: t.t4 } as const

type Vars = CSSProperties & Record<`--${string}`, string | number>

/** Seats and faces. `drift` (the hero) leaves out the seats people sit in: their faces move a little, and a fixed ring
 * underneath would show as a double edge. */
export function Rows({ drift = false }: { drift?: boolean }) {
  const seats = drift ? SEATS.filter((s) => !PEOPLE.some((p) => p.key === s.key)) : SEATS
  return (
    <div className={t.rows}>
      {seats.map((s) => (
        <i key={s.key} className={t.seat} style={{ '--x': s.x, '--y': s.y } as Vars} />
      ))}
      {PEOPLE.map((p, i) => {
        const o = faceOffsets(p)
        const style: Vars = {
          '--x': p.x,
          '--y': p.y,
          '--i': i,
          '--ox': o.outX,
          '--oy': o.outY,
          '--mx': o.meetX,
          '--my': o.meetY,
        }
        if (drift) {
          const d = driftOf(i)
          style['--dx'] = d.x
          style['--dy'] = d.y
          style['--tx'] = `${d.xSeconds}s`
          style['--ty'] = `${d.ySeconds}s`
          style['--at'] = `${d.startSeconds}s`
        }
        return (
          <span key={p.initials} className={`${t.face} ${p.role === 'you' ? t.you : TINT[p.tint]}`} data-role={p.role} data-match={p.match ? '' : undefined} style={style}>
            {p.initials}
          </span>
        )
      })}
    </div>
  )
}

function Stack() {
  return (
    <span className={t.stack}>
      <i className={t.t1}>AK</i>
      <i className={t.t2}>RM</i>
      <i className={t.t3}>SO</i>
      <i className={t.t4}>JP</i>
      <i className={t.t0}>+8</i>
    </span>
  )
}

/** What the lower half of the event card says at each beat, worded like the real thing. */
const PANELS = [
  <p key="0" className={t.quiet}>
    Going or Interested also saves the event with reminders.
  </p>,
  <p key="1" className={t.quiet}>
    Saved, with reminders on. Tap again to clear it.
  </p>,
  <div key="2">
    <div className={t.panelRow}>
      <Stack />
      <b className={t.count}>12 colleagues going</b>
    </div>
    <p className={`${t.quiet} ${t.finePrint}`}>Counts show from 3 people. Profiles visible only to signed-in members.</p>
  </div>,
  <div key="3">
    <div className={`${t.pills} ${t.filters}`}>
      <span className={t.filter}>
        <Check />
        Medical oncology
      </span>
      <span className={t.filter}>
        <Check />
        Registrar
      </span>
      <span className={t.result}>
        <b>3</b> of 12
      </span>
    </div>
    <div className={t.person}>
      <i className={`${t.mini} ${t.t3}`}>SO</i>
      <span className={t.cardTitle}>
        <b>Sam Oakes</b>
        <small>Registrar · Medical oncology</small>
      </span>
      <span className={t.pill}>Connect</span>
    </div>
  </div>,
  <div key="4" className={t.exchange}>
    <p className={t.note}>
      <small>Your note to Sam</small>
      Coffee after the first session?
    </p>
    <div className={t.accepted}>
      <span className={t.sent}>Request sent</span>
      <span className={t.ok}>
        <Check />
        Sam accepted
      </span>
      <span className={t.link}>LinkedIn</span>
    </div>
  </div>,
] as const

/** The hall with its event card. `solo` draws one still beat; without it the card holds every beat for the live hall. */
export function Hall({ beat, solo = false, className = '' }: { beat: 0 | 1 | 2 | 3 | 4; solo?: boolean; className?: string }) {
  return (
    <div className={`${t.hall} ${className}`} data-beat={beat} data-solo={solo ? beat : undefined}>
      <Rows />
      <div className={t.card}>
        <div className={t.cardHead}>
          <span className={t.date}>
            18<small>MAR</small>
          </span>
          <span className={t.cardTitle}>
            <b>Oncology Congress</b>
            <small>Oncology · London</small>
          </span>
          <span className={t.label}>Illustration</span>
        </div>
        <div className={t.pills}>
          <span className={`${t.pill} ${t.going}`}>
            <Check />
            <span>Going</span>
          </span>
          <span className={t.pill}>Interested</span>
        </div>
        <div className={t.panels}>
          {PANELS.map((panel, k) =>
            solo && k !== beat ? null : (
              <div key={k} className={t.panel} data-k={k}>
                {panel}
              </div>
            )
          )}
        </div>
      </div>
    </div>
  )
}
