// src/components/about/Desk.tsx
//
// The About page's one picture: a doctor's desk from above. A flyer, a sticky note, a group chat, old browser tabs and
// a badge each hold one piece of the same event; each slides into the laptop and becomes one line of a single listing,
// until only the laptop and the coffee are left. It plays once (about 4 s). The finished desk is what is served; with
// reduced motion there are two stills, before and after. Everything is invented and labelled "Illustration".

import type { CSSProperties, ReactNode } from 'react'
import { Bell, Bookmark, CalendarDays, ClipboardCheck, Clock, Ticket } from 'lucide-react'
import s from '@/components/home/home.module.css'
import { SITE_NAME } from '@/lib/site'
import d from './desk.module.css'
import { PlayInView } from './PlayInView'

/** Seconds: when each piece leaves the desk. Its line lands 0.5 s later. */
const FLYER = 0.9
const NOTE = 1.45
const CHAT = 2
const TABS = 2.55
const BADGE = 3.1
const DONE = 3.8

const at = (seconds: number) => ({ '--at': `${seconds}s` }) as CSSProperties
const to = (seconds: number, x: number, y: number) => ({ '--at': `${seconds}s`, '--x': `${x}px`, '--y': `${y}px` }) as CSSProperties

export function Desk() {
  return (
    <figure className={d.figure}>
      <figcaption className={d.srOnly}>
        Illustration with an invented event. On a desk, a flyer has the event&rsquo;s name, a sticky note asks when and where, a group chat asks when
        abstracts close, old browser tabs show last year&rsquo;s prices and a badge is a reminder to log CPD. On {SITE_NAME}, all of it is one listing:
        Lung Congress, 9 April, Manchester, abstracts close in 3 days, from £180, 6 CPD points, saved with a reminder set.
      </figcaption>
      <div className={`${d.scene} ${d.before}`} aria-hidden="true">
        <Scene />
      </div>
      <PlayInView className={d.scene}>
        <div aria-hidden="true">
          <Scene />
        </div>
      </PlayInView>
    </figure>
  )
}

function Scene() {
  return (
    <>
      <p className={d.head}>
        <span className={d.labels}>
          <span className={d.labelBefore} style={at(DONE)}>
            Five places to look
          </span>
          <span className={d.labelAfter} style={at(DONE + 0.15)}>
            One place
          </span>
        </span>
        <span className={s.exLabel}>Illustration</span>
      </p>

      <svg className={d.art} viewBox="0 0 400 532" focusable="false">
        <rect className={d.desk} x="1" y="1" width="398" height="530" rx="18" />

        {/* where the pieces were */}
        <rect className={d.ghost} style={at(FLYER + 0.3)} x="20" y="18" width="104" height="130" rx="3" transform="rotate(-4 72 83)" />
        <rect className={d.ghost} style={at(NOTE + 0.3)} x="150" y="46" width="92" height="82" rx="3" transform="rotate(3 196 87)" />
        <rect className={d.ghost} style={at(CHAT + 0.3)} x="284" y="14" width="92" height="138" rx="14" transform="rotate(4 330 83)" />
        <rect className={d.ghost} style={at(BADGE + 0.3)} x="92" y="446" width="112" height="66" rx="8" transform="rotate(-3 148 479)" />

        <Laptop />

        {/* the coffee stays */}
        <g>
          <path className={d.handle} d="M352 466C374 458 382 482 360 490" />
          <circle className={d.mug} cx="328" cy="478" r="32" />
          <circle className={d.coffee} cx="328" cy="478" r="25" />
          <path className={d.shine} d="M311 473A19 19 0 0 1 324 460" />
        </g>

        {/* a folded flyer: the name */}
        <g className={d.item} style={to(FLYER, 62, 138)}>
          <g transform="translate(20 18) rotate(-4 52 65)">
            <rect className={d.flyer} width="104" height="130" rx="3" />
            <rect className={d.fold} width="52" height="130" />
            <g className={d.lungs} transform="translate(10 8) scale(.66)">
              <path d="M56 40C44 34 32 54 29 80C28 92 36 92 46 88C54 85 57 80 57 70Z" />
              <path d="M72 40C84 34 96 54 99 80C100 92 92 92 82 88C74 85 71 80 71 70Z" />
              <path className={d.airway} d="M64 22V46M64 46L48 62M64 46L80 62" />
            </g>
            <text className={d.flyerTitle} x="11" y="98">Lung</text>
            <text className={d.flyerTitle} x="11" y="119">Congress</text>
          </g>
        </g>

        {/* a sticky note: when and where? */}
        <g className={d.item} style={to(NOTE, -56, 163)}>
          <g transform="translate(150 46) rotate(3 46 41)">
            <rect className={d.noteBase} width="92" height="82" rx="3" />
            <rect className={d.note} width="92" height="82" rx="3" />
            <text className={d.pen} x="14" y="35">April?</text>
            <text className={d.pen} x="14" y="59">Where?</text>
            <path className={d.scribble} d="M14 67C26 63 34 70 46 66S60 66 68 64" />
          </g>
        </g>

        {/* a group chat: the abstract deadline */}
        <g className={d.item} style={to(CHAT, -180, 189)}>
          <g transform="translate(284 14) rotate(4 46 69)">
            <rect className={d.phone} width="92" height="138" rx="14" />
            <rect className={d.phoneScreen} x="5" y="5" width="82" height="128" rx="10" />
            <rect className={d.bubble} x="10" y="18" width="66" height="58" rx="9" />
            <text className={d.chat} x="17" y="34">When do</text>
            <text className={d.chat} x="17" y="49">abstracts</text>
            <text className={d.chat} x="17" y="64">close?</text>
            <rect className={d.bubbleMine} x="18" y="84" width="64" height="24" rx="9" />
            <text className={d.chatMine} x="27" y="100">No idea</text>
          </g>
        </g>

        {/* last year's badge: CPD still to log */}
        <g className={d.item} style={to(BADGE, 0, -161)}>
          <path className={d.lanyard} d="M150 450C140 426 60 424 36 446S32 512 60 510S84 474 104 462" />
          <g transform="translate(92 446) rotate(-3 56 33)">
            <rect className={d.badge} width="112" height="66" rx="8" />
            <rect className={d.slot} x="46" y="6" width="20" height="5" rx="2.5" />
            <text className={d.badgeSmall} x="12" y="29">Delegate 2025</text>
            <text className={d.pen} x="12" y="52">Log CPD!</text>
          </g>
        </g>
      </svg>
    </>
  )
}

const KEYS = [0, 1, 2].flatMap((row) => Array.from({ length: 12 }, (_, i) => ({ x: 50 + i * 25.3, y: 362 + row * 12 })))

function Laptop() {
  return (
    <g>
      <path className={d.base} d="M34 352H366L372 414Q373 422 365 422H35Q27 422 28 414Z" />
      <g className={d.keys}>
        {KEYS.map((k) => (
          <rect key={`${k.x}-${k.y}`} x={k.x} y={k.y} width="21.5" height="8.5" rx="2" />
        ))}
        <rect x="160" y="400" width="80" height="16" rx="3" />
      </g>
      <rect className={d.lid} x="38" y="158" width="324" height="196" rx="11" />
      <rect className={d.screen} x="46" y="166" width="308" height="180" rx="5" />
      <path className={d.tabBar} d="M46 192V171Q46 166 51 166H349Q354 166 354 171V192Z" />

      <Tab className={d.oldTab} style={at(TABS)} x={52} label="2025 prices" />
      <Tab className={d.oldTab} style={at(TABS + 0.15)} x={136} label="Not found" />
      <Tab className={d.ourTab} style={at(TABS + 0.25)} x={220} label={SITE_NAME} />

      <rect className={d.blank} style={at(FLYER + 0.5)} x="60" y="207" width="124" height="17" rx="4" />
      <text className={`${d.line} ${d.title}`} style={at(FLYER + 0.5)} x="60" y="225">Lung Congress</text>

      <Line t={NOTE + 0.5} y={239} icon={<CalendarDays />} width={118}>9 April, Manchester</Line>
      <Line t={CHAT + 0.5} y={265} icon={<Clock />} width={140} strong>Abstracts close in 3 days</Line>
      <Line t={TABS + 0.5} y={291} icon={<Ticket />} width={62}>From £180</Line>
      <Line t={BADGE + 0.5} y={317} icon={<ClipboardCheck />} width={132}>6 CPD points, ready to log</Line>

      <Pill t={DONE + 0.1} y={204} icon={<Bookmark />} fill>Saved</Pill>
      <Pill t={DONE + 0.25} y={234} icon={<Bell />}>Reminder set</Pill>
    </g>
  )
}

function Tab({ className, style, x, label }: { className: string; style: CSSProperties; x: number; label: string }) {
  return (
    <g className={className} style={style}>
      <path d={`M${x} 192V178Q${x} 172 ${x + 6} 172H${x + 74}Q${x + 80} 172 ${x + 80} 178V192Z`} />
      <text x={x + 9} y="186">{label}</text>
    </g>
  )
}

function Line({ t, y, icon, width, strong, children }: { t: number; y: number; icon: ReactNode; width: number; strong?: boolean; children: ReactNode }) {
  return (
    <>
      <rect className={d.blank} style={at(t)} x="60" y={y + 2} width={width + 22} height="11" rx="3" />
      <g className={`${d.line} ${strong ? d.strong : ''}`} style={at(t)}>
        <svg className={d.icon} x="60" y={y} width="15" height="15" viewBox="0 0 24 24">{icon}</svg>
        <text x="82" y={y + 12}>{children}</text>
      </g>
    </>
  )
}

function Pill({ t, y, icon, fill, children }: { t: number; y: number; icon: ReactNode; fill?: boolean; children: ReactNode }) {
  return (
    <g className={`${d.pill} ${fill ? d.pillOn : ''}`} style={at(t)}>
      <rect x="234" y={y} width="112" height="24" rx="12" />
      <svg className={d.icon} x="244" y={y + 6} width="12" height="12" viewBox="0 0 24 24">{icon}</svg>
      <text x="261" y={y + 16}>{children}</text>
    </g>
  )
}
