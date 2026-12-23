'use client'

// src/components/home/FollowTile.tsx
//
// The lead tile of "Also with a free account" (mockup E, from A's dotted tile): follow chips (real toggle buttons,
// aria-pressed) decide which invented events show in the "For you" list, with the daily bell alert pinned at the
// bottom, worded like the real one. The chip counts are live (props from the homepage's own data); the rows are
// invented (lib/home/follow.ts), labelled Illustration: no fees, CPD or venues, and nothing is saved.
// Motion: the feed rises in once (Reveal stagger, 40 ms) the first time it scrolls into view; a row added by a chip
// fades in (@starting-style), a row removed fades out in 120 ms. Reduced motion: fades only.

import * as React from 'react'
import { Bell, Check, Plus } from 'lucide-react'
import { Reveal } from '@/components/motion/Reveal'
import { FEED_ROWS, FOLLOW_CHIPS, alertFor, chipCount, feedFor, initialFollowing, type FeedRow } from '@/lib/home/follow'
import s from './home.module.css'

const LEAVE_MS = 120

export function FollowTile({ societyCounts, specialtyCounts }: { societyCounts: Record<string, number>; specialtyCounts: Record<string, number> }) {
  const [following, setFollowing] = React.useState<Set<string>>(initialFollowing)
  const [leaving, setLeaving] = React.useState<FeedRow[]>([])
  const shown = feedFor(following)

  const toggle = (key: string) => {
    const next = new Set(following)
    if (next.has(key)) next.delete(key)
    else next.add(key)
    const after = feedFor(next)
    const gone = shown.filter((r) => !after.includes(r))
    if (gone.length) {
      setLeaving((cur) => [...cur, ...gone])
      window.setTimeout(() => setLeaving((cur) => cur.filter((r) => !gone.includes(r))), LEAVE_MS)
    }
    setFollowing(next)
  }

  const alert = alertFor(following)
  const counts = { societies: societyCounts, specialties: specialtyCounts }
  const rows = FEED_ROWS.filter((r) => shown.includes(r) || leaving.includes(r))

  return (
    <article className={`${s.cell} ${s.cFollow}`}>
      <span className={s.exBadge}>Illustration</span>
      <h3>Follow societies, choose specialties</h3>
      <p>Follow a society, or choose your specialties in Settings. Your For you list and a daily alert cover both.</p>
      <div className={s.fpills} role="group" aria-label="Illustration: societies and specialties">
        {FOLLOW_CHIPS.map((chip) => {
          const on = following.has(chip.key)
          const count = chipCount(chip, counts)
          return (
            <button key={chip.key} type="button" className={s.fpill} aria-pressed={on} onClick={() => toggle(chip.key)}>
              {on ? <Check aria-hidden="true" /> : <Plus aria-hidden="true" />}
              {chip.label}
              {count !== null && <small>{count.toLocaleString('en-GB')}</small>}
            </button>
          )
        })}
      </div>
      <div className={s.ffeed}>
        <p className={s.flabel} id="home-feed-label">
          <span>For you</span>
          <span>Illustration</span>
        </p>
        {rows.length > 0 ? (
          <Reveal as="ul" stagger className={s.frows} aria-labelledby="home-feed-label" aria-live="polite">
            {rows.map((r) => (
              <li key={r.key} className={s.frow} data-leaving={leaving.includes(r) && !shown.includes(r) ? '' : undefined}>
                <span className={s.fcode}>{r.tag}</span>
                <span className={s.ftitle}>{r.title}</span>
                <span className={s.fwhen}>{r.date}</span>
              </li>
            ))}
          </Reveal>
        ) : (
          <p className={s.fempty}>Follow a society or choose a specialty to fill your For you list.</p>
        )}
      </div>
      <div className={s.alert}>
        <span className={s.bell} aria-hidden="true">
          <Bell />
        </span>
        <span className={s.alertText}>
          {alert ? (
            <>
              <b>{alert.title}</b>
              {alert.lines.map((line) => (
                <small key={line}>{line}</small>
              ))}
            </>
          ) : (
            <b>No alert yet</b>
          )}
        </span>
      </div>
    </article>
  )
}
