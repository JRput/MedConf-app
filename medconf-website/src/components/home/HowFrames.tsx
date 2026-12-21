// src/components/home/HowFrames.tsx
//
// The four still example frames of "How it works" (mockup E). They are what phones, tablets and visitors without
// scripts see under each stop, and they are server-rendered. Every frame is labelled Example and carries example
// data only: no real event, fee, CPD value, venue or exact date.

import { Bell, Bookmark, Calendar, Check, ChevronDown, Download, Rss } from 'lucide-react'
import h from './how.module.css'

function Ex() {
  return <span className={h.sfEx}>Example</span>
}

export function FindFrame({ eventCount }: { eventCount: number }) {
  return (
    <figure className={h.sf} aria-label="Example: a filter narrows the directory">
      <Ex />
      <div className={h.sfTop}>
        <span className={`${h.dchip} ${h.dchipOn}`}>
          <Check aria-hidden="true" />
          Oncology · UK · Spring
        </span>
      </div>
      <p className={h.sfCount}>
        <b>38</b> of {eventCount.toLocaleString('en-GB')} events
      </p>
      <ul className={h.sfRows}>
        <li>
          <span className={h.ddate}>
            18<small>MAR</small>
          </span>
          <span>
            <b className={h.ti}>Oncology Congress</b>
            <small>Example society · London · In person</small>
          </span>
          <span />
        </li>
        <li>
          <span className={h.ddate}>
            09<small>APR</small>
          </span>
          <span>
            <b className={h.ti}>Lung Cancer Study Day</b>
            <small>Example society · Salford · Hybrid</small>
          </span>
          <span />
        </li>
      </ul>
    </figure>
  )
}

export function TrackFrame() {
  return (
    <figure className={h.sf} aria-label="Example: a saved event added to a calendar">
      <Ex />
      <div className={h.sfRow}>
        <span className={h.ddate}>
          18<small>MAR</small>
        </span>
        <span>
          <b className={h.ti}>Oncology Congress</b>
          <span className={`${h.badge} ${h.bWrap} ${h.bDanger}`}>Abstracts close in 3 days</span>
        </span>
        <span className={`${h.bm} ${h.bmOn}`} aria-label="Saved">
          <Bookmark aria-hidden="true" />
        </span>
      </div>
      <span className={h.dcal} style={{ alignSelf: 'flex-start' }}>
        <Calendar aria-hidden="true" />
        Add to calendar
        <ChevronDown aria-hidden="true" />
      </span>
      <ul className={h.sfMenu}>
        <li>
          <Calendar aria-hidden="true" />
          Google Calendar
          <span className={h.ok}>
            <Check aria-hidden="true" />
            Added
          </span>
        </li>
        <li>
          <Calendar aria-hidden="true" />
          Apple Calendar
        </li>
        <li>
          <Download aria-hidden="true" />
          Download .ics
        </li>
        <li>
          <Rss aria-hidden="true" />
          Subscribe to calendar feed
        </li>
      </ul>
      <p className={h.sfNote}>
        <Bell aria-hidden="true" />
        Reminders are set for you.
      </p>
    </figure>
  )
}

export function LogFrame() {
  return (
    <figure className={h.sf} aria-label="Example: key dates and a CPD entry">
      <Ex />
      <ol className={h.sfDates}>
        <li>
          <i className={h.iDanger} />
          <span className={h.cDanger}>Abstracts close</span>
          <small className={h.cDanger}>in 3 days</small>
        </li>
        <li>
          <i className={h.iWarn} />
          <span className={h.cWarn}>Early bird ends</span>
          <small className={h.cWarn}>in 3 weeks</small>
        </li>
        <li>
          <i className={h.iBrand} />
          <span className={h.cBrand}>Congress starts</span>
          <small className={h.cBrand}>in 2 months</small>
        </li>
      </ol>
      <div className={h.sfLogged}>
        <span>
          <Check aria-hidden="true" />
          Logged to your CPD record
        </span>
        <span className={h.exp}>
          <span className={`${h.badge} ${h.bEx}`}>PDF</span>
          <span className={`${h.badge} ${h.bEx}`}>CSV</span>
        </span>
      </div>
    </figure>
  )
}

export function ConnectFrame() {
  return (
    <figure className={h.sf} aria-label="Example: MediConnect, coming soon">
      <div className={h.dcH}>
        <b>MediConnect</b>
        <span className={`${h.badge} ${h.bHi}`}>Coming soon</span>
      </div>
      <div className={h.dcEv} style={{ marginBottom: 0 }}>
        Oncology Congress · Example
      </div>
      <div className={h.dcBtns}>
        <span className={`${h.dcBtn} ${h.dcBtnOn}`}>
          <Check aria-hidden="true" />
          <span>Going</span>
        </span>
        <span className={h.dcBtn}>Interested</span>
      </div>
      <div className={h.avs} style={{ marginTop: 0 }}>
        <i className={`${h.av} ${h.a1}`}>AK</i>
        <i className={`${h.av} ${h.a2}`}>RM</i>
        <i className={`${h.av} ${h.a3}`}>SO</i>
        <i className={`${h.av} ${h.a4}`}>JP</i>
        <i className={h.av}>+8</i>
        <span>12 colleagues going</span>
      </div>
    </figure>
  )
}
