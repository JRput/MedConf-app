// src/components/home/HowFrames.tsx
//
// The four still frames of "How it works" (mockup E). They are what phones, tablets and visitors without
// scripts see under each stop, and they are server-rendered. Each shows the real feature with the real wording;
// the events are invented, so each frame with one is labelled "Illustration": no real event, fee, CPD value,
// venue or exact date.

import { Bell, Bookmark, Calendar, Check, ChevronDown, Download } from 'lucide-react'
import h from './how.module.css'

function Ex() {
  return <span className={h.sfEx}>Illustration</span>
}

export function FindFrame() {
  return (
    <figure className={h.sf} aria-label="Illustration: filters narrow the directory">
      <Ex />
      <div className={h.sfTop}>
        <span className={`${h.dchip} ${h.dchipOn}`}>
          <Check aria-hidden="true" />
          Oncology
        </span>
        <span className={`${h.dchip} ${h.dchipOn}`}>
          <Check aria-hidden="true" />
          UK
        </span>
        <span className={`${h.dchip} ${h.dchipOn}`}>
          <Check aria-hidden="true" />
          Next 3 months
        </span>
      </div>
      <p className={h.sfCount}>
        <b>38</b> events · 9 societies
      </p>
      <ul className={h.sfRows}>
        <li>
          <span className={h.ddate}>
            18<small>MAR</small>
          </span>
          <span>
            <b className={h.ti}>Oncology Congress</b>
            <small>Oncology · London</small>
            <span className={h.k}>
              <span className={`${h.badge} ${h.bEx}`}>In person</span>
              <span className={`${h.badge} ${h.bWarn}`}>Early bird ends 6 Feb</span>
            </span>
          </span>
          <span />
        </li>
        <li>
          <span className={h.ddate}>
            09<small>APR</small>
          </span>
          <span>
            <b className={h.ti}>Lung Cancer Study Day</b>
            <small>Oncology · Salford</small>
            <span className={h.k}>
              <span className={`${h.badge} ${h.bEx}`}>Hybrid</span>
            </span>
          </span>
          <span />
        </li>
      </ul>
    </figure>
  )
}

export function TrackFrame() {
  return (
    <figure className={h.sf} aria-label="Illustration: a saved event added to a calendar">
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
        </li>
        <li>
          <Calendar aria-hidden="true" />
          Apple Calendar
          <span className={h.cmSub}>.ics file</span>
        </li>
        <li>
          <Download aria-hidden="true" />
          Download .ics
        </li>
      </ul>
      <p className={h.sfNote}>
        <Bell aria-hidden="true" />
        We&apos;ll remind you before its key dates unless you&apos;ve turned reminders off in Settings.
      </p>
    </figure>
  )
}

export function LogFrame() {
  return (
    <figure className={h.sf} aria-label="Illustration: key dates and a CPD entry">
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
          <small className={h.cWarn}>in 21 days</small>
        </li>
        <li>
          <i className={h.iBrand} />
          <span className={h.cBrand}>Starts</span>
          <small className={h.cBrand}>in 61 days</small>
        </li>
      </ol>
      <div className={h.sfLogged}>
        <span>
          <Check aria-hidden="true" />
          In your CPD log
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
    <figure className={h.sf} aria-label="Illustration: MediConnect, coming soon">
      <div className={h.dcH}>
        <b>MediConnect</b>
        <span className={`${h.badge} ${h.bHi}`}>Coming soon</span>
      </div>
      <div className={h.dcEv} style={{ marginBottom: 0 }}>
        Oncology Congress · Illustration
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
