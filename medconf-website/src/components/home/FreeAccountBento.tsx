// src/components/home/FreeAccountBento.tsx
//
// "Also with a free account" (mockup E): exactly three cells, one per thing the How-it-works demo does not show in
// full (bento rule: 3 items, 3 cells). The dotted Follow tile leads (FollowTile, client); Calendar and the CPD log
// (ink) are static. The chips in them are example pictures of the feature, not controls, so they are not buttons.
// Example data only; nothing about a real event.

import { Calendar, Download, FileText, Rss } from 'lucide-react'
import { Reveal } from '@/components/motion/Reveal'
import { FollowTile } from './FollowTile'
import s from './home.module.css'

export function FreeAccountBento() {
  return (
    <section className={s.sec} aria-labelledby="feat-h" style={{ paddingTop: 'clamp(24px, 4vw, 56px)' }}>
      <div className={s.wrap}>
        <Reveal as="h2" id="feat-h" className={`${s.poster} ${s.h2}`}>
          Also with a <span className={s.acc}>free account</span>
        </Reveal>
        <div className={s.bento}>
          <FollowTile />
          <article className={`${s.cell} ${s.cCal}`}>
            <span className={s.exBadge}>Example</span>
            <h3>Your dates, in your calendar</h3>
            <p>
              Add any event&apos;s dates to Google Calendar or Apple Calendar, or download an .ics file. Subscribe once and
              one feed keeps every saved event in sync, in Google, Apple and Outlook calendars.
            </p>
            <div className={s.panel}>
              <ul className={s.chipRow} aria-label="Example calendar options">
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
              <span className={s.feed}>
                <Rss aria-hidden="true" />
                Feed connected · Example
              </span>
            </div>
          </article>
          <article className={`band-ink ${s.cell} ${s.cCpd}`}>
            <span className={s.exBadge}>Example</span>
            <h3>A CPD log for appraisal</h3>
            <p>Hours and your reflections kept with each entry, totalled for your appraisal year.</p>
            <div className={s.panel}>
              <ul className={s.log}>
                <li>
                  Regional oncology update<span>6.0 h</span>
                </li>
                <li>
                  Simulation course, day 1<span>7.5 h</span>
                </li>
              </ul>
              <div className={s.logFoot}>
                <span className={s.dBig}>
                  13.5<small>hours this year</small>
                </span>
                <ul className={s.chipRow} aria-label="Example exports">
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
