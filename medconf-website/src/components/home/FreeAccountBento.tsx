// src/components/home/FreeAccountBento.tsx
//
// "Also with a free account" (mockup E): exactly three cells, one per thing the How-it-works demo does not show in
// full (bento rule: 3 items, 3 cells). The dotted Follow tile leads (FollowTile, client); Calendar and the CPD log
// (ink) are static. The chips in them are pictures of the real feature, not controls, so they are not buttons.
// Each tile that shows invented events or figures says "Illustration"; nothing about a real event.

import { Calendar, Download, FileText } from 'lucide-react'
import { Reveal } from '@/components/motion/Reveal'
import { FollowTile } from './FollowTile'
import s from './home.module.css'

export function FreeAccountBento({ societyCounts, specialtyCounts }: { societyCounts: Record<string, number>; specialtyCounts: Record<string, number> }) {
  return (
    <section className={s.sec} aria-labelledby="feat-h" style={{ paddingTop: 'clamp(24px, 4vw, 56px)' }}>
      <div className={s.wrap}>
        <Reveal as="h2" id="feat-h" className={`${s.poster} ${s.h2}`}>
          Also with a <span className={s.acc}>free account</span>
        </Reveal>
        <div className={s.bento}>
          <FollowTile societyCounts={societyCounts} specialtyCounts={specialtyCounts} />
          <article className={`${s.cell} ${s.cCal}`}>
            <h3>Your dates, in your calendar</h3>
            <p>
              Add any event&apos;s dates to Google Calendar or Apple Calendar, or download an .ics file. On your Calendar
              page, subscribe once and one feed keeps every saved event in sync in your calendar app.
            </p>
            <div className={s.panel}>
              <ul className={s.chipRow} aria-label="Calendar options">
                <li className={s.mini}>
                  <Calendar aria-hidden="true" />
                  Google Calendar
                </li>
                <li className={s.mini}>
                  <Calendar aria-hidden="true" />
                  Apple Calendar
                </li>
                <li className={s.mini}>
                  <Download aria-hidden="true" />
                  .ics
                </li>
              </ul>
            </div>
          </article>
          <article className={`band-ink ${s.cell} ${s.cCpd}`}>
            <span className={s.exBadge}>Illustration</span>
            <h3>A CPD log for appraisal</h3>
            <p>CPD points and your reflections kept with each entry, totalled for your appraisal year.</p>
            <div className={s.panel}>
              <ul className={s.log}>
                <li>
                  Regional oncology update<span>6.0 pts</span>
                </li>
                <li>
                  Simulation course, day 1<span>7.5 pts</span>
                </li>
              </ul>
              <div className={s.logFoot}>
                <span className={s.dBig}>
                  13.5<small>CPD points this year</small>
                </span>
                <ul className={s.chipRow} aria-label="Illustration: exports">
                  <li className={s.mini}>
                    <FileText aria-hidden="true" />
                    PDF
                  </li>
                  <li className={s.mini}>
                    <FileText aria-hidden="true" />
                    CSV
                  </li>
                </ul>
              </div>
            </div>
          </article>
        </div>
      </div>
    </section>
  )
}
