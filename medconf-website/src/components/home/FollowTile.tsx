'use client'

// src/components/home/FollowTile.tsx
//
// The lead tile of "Also with a free account" (mockup E, from A's dotted tile): follow chips (real toggle buttons,
// aria-pressed) decide which EXAMPLE rows show in "Your feed", with an alert bar pinned at the bottom. Everything in
// it is example data (lib/home/follow.ts), labelled Example: no fees, CPD or venues, and nothing is saved.
// Motion: the feed rises in once (Reveal stagger, 40 ms) the first time it scrolls into view; a row added by a chip
// fades in (@starting-style), a row removed fades out in 120 ms. Reduced motion: fades only.

import * as React from 'react'
import { Bell, Check, Plus } from 'lucide-react'
import { Reveal } from '@/components/motion/Reveal'
import { FEED_ROWS, FOLLOW_CHIPS, alertLine, feedFor, initialFollowing, type FeedRow } from '@/lib/home/follow'
import s from './home.module.css'

const LEAVE_MS = 120

export function FollowTile() {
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

  const rows = FEED_ROWS.filter((r) => shown.includes(r) || leaving.includes(r))

  return (
    <article className={`${s.cell} ${s.cFollow}`}>
      <span className={s.exBadge}>Example</span>
      <h3>Follow societies and specialties</h3>
      <p>Hear when new events land in your field.</p>
      <div className={s.fpills} role="group" aria-label="Example follows">
        {FOLLOW_CHIPS.map((chip) => {
          const on = following.has(chip.key)
          return (
            <button key={chip.key} type="button" className={s.fpill} aria-pressed={on} onClick={() => toggle(chip.key)}>
              {on ? <Check aria-hidden="true" /> : <Plus aria-hidden="true" />}
              {chip.label} <small>{chip.count}</small>
            </button>
          )
        })}
      </div>
      <div className={s.ffeed}>
        <p className={s.flabel} id="home-feed-label">
          <span>Your feed</span>
          <span>Example</span>
        </p>
        {rows.length > 0 ? (
          <Reveal as="ul" stagger className={s.frows} aria-labelledby="home-feed-label" aria-live="polite">
            {rows.map((r) => (
              <li key={r.key} className={s.frow} data-leaving={leaving.includes(r) && !shown.includes(r) ? '' : undefined}>
                <span className={s.fcode}>{r.code}</span>
                <span className={s.ftitle}>{r.title}</span>
                <span className={s.fwhen}>{r.when}</span>
                <span className={s.fnew}>New</span>
              </li>
            ))}
          </Reveal>
        ) : (
          <p className={s.fempty}>Follow a society or specialty to fill your feed.</p>
        )}
      </div>
      <div className={s.alert}>
        <span className={s.bell} aria-hidden="true">
          <Bell />
        </span>
        <span>{alertLine(following)}</span>
      </div>
    </article>
  )
}
