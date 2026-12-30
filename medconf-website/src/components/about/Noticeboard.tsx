// src/components/about/Noticeboard.tsx
//
// The About page's one picture: a hospital noticeboard (poster, delegate badge, group chat, search results, sticky
// note), with a string from every pin down to one MediCon list. Everything on it is invented and labelled
// "Illustration". One drawing in a 400-wide space, so it scales as a whole; the strings lie behind the items and never
// cross words. They draw themselves once; nothing loops.

import s from '@/components/home/home.module.css'
import { SITE_NAME } from '@/lib/site'
import a from './about.module.css'
import { EVENTS } from './copy'

/** From each pin (or, for the badge, from behind it) to the list. Order matches the items below. */
const STRINGS = [
  'M92 36 Q128 250 200 404',
  'M203 120 Q204 260 200 404',
  'M313 24 Q262 250 200 404',
  'M108 236 Q142 350 200 404',
  'M314 250 Q282 352 200 404',
]

export function Noticeboard() {
  return (
    <figure className={a.board}>
      <figcaption className={a.srOnly}>
        Illustration with invented events: a hospital noticeboard holding a poster, a delegate badge, a group chat, a page of search results and a
        sticky note. A string runs from each one to a single {SITE_NAME} list in date order.
      </figcaption>
      <div aria-hidden="true">
        <svg className={a.boardArt} viewBox="0 0 400 412" focusable="false">
          <rect className={a.cork} x="1" y="1" width="398" height="346" rx="14" />
          <rect className={a.corkEdge} x="8" y="8" width="384" height="332" rx="8" />

          {STRINGS.map((d, i) => (
            <path key={d} className={a.string} d={d} pathLength={1} style={{ animationDelay: `${200 + i * 70}ms` }} />
          ))}

          {/* a conference poster */}
          <g transform="translate(28 30) rotate(-3 64 84)">
            <rect className={a.poster} width="128" height="170" rx="2" />
            <g className={a.lungs}>
              <path d="M56 40C44 34 32 54 29 80C28 92 36 92 46 88C54 85 57 80 57 70Z" />
              <path d="M72 40C84 34 96 54 99 80C100 92 92 92 82 88C74 85 71 80 71 70Z" />
              <path className={a.airway} d="M64 22V46M64 46L48 62M64 46L80 62" />
            </g>
            <text className={a.posterTitle} x="12" y="120">Lung</text>
            <text className={a.posterTitle} x="12" y="143">Congress</text>
            <text className={a.posterSmall} x="12" y="160">Abstracts close soon</text>
          </g>

          {/* a delegate badge on a lanyard */}
          <g>
            <path className={a.lanyard} d="M203 26L186 92M203 26L220 92" />
            <rect className={a.paper} x="170" y="92" width="66" height="88" rx="6" />
            <rect className={a.slot} x="194" y="98" width="18" height="5" rx="2.5" />
            <circle className={a.head} cx="203" cy="125" r="9" />
            <path className={a.head} d="M186 151C187 139 219 139 220 151Z" />
            <text className={a.badge} x="203" y="169" textAnchor="middle">Delegate</text>
          </g>

          {/* a group chat */}
          <g transform="translate(256 20) rotate(3 57 100)">
            <rect className={a.phone} width="114" height="204" rx="16" />
            <rect className={a.screen} x="6" y="6" width="102" height="192" rx="11" />
            <text className={a.chatName} x="57" y="28" textAnchor="middle">Group chat</text>
            <rect className={a.bubble} x="12" y="42" width="86" height="42" rx="10" />
            <text className={a.chat} x="22" y="59">Anyone got</text>
            <text className={a.chat} x="22" y="75">the link?</text>
            <rect className={a.bubbleMine} x="16" y="92" width="87" height="26" rx="10" />
            <text className={a.chatMine} x="26" y="109">Which one?</text>
            <rect className={a.bubble} x="12" y="126" width="91" height="26" rx="10" />
            <text className={a.chat} x="22" y="143">Lost it, sorry</text>
            <rect className={a.bubble} x="12" y="160" width="38" height="24" rx="10" />
            <g className={a.dots}>
              <circle cx="24" cy="172" r="2.4" />
              <circle cx="32" cy="172" r="2.4" />
              <circle cx="40" cy="172" r="2.4" />
            </g>
          </g>

          {/* a page of search results */}
          <g transform="translate(20 230) rotate(1.6 86 48)">
            <rect className={a.paper} width="172" height="98" rx="7" />
            <rect className={a.search} x="9" y="10" width="154" height="24" rx="12" />
            <circle className={a.lens} cx="22" cy="21" r="4.5" />
            <path className={a.lens} d="M25.5 24.5L29 28" />
            <text className={a.query} x="35" y="26">medical conferences</text>
            <text className={a.result} x="13" y="53">Congress 2024</text>
            <text className={a.result} x="13" y="70">Programme (PDF)</text>
            <text className={a.dead} x="13" y="87">Page not found</text>
          </g>

          {/* a sticky note */}
          <g transform="translate(256 244) rotate(-3 58 40)">
            <rect className={a.noteBase} width="116" height="80" rx="2" />
            <rect className={a.note} width="116" height="80" rx="2" />
            <text className={a.noteText} x="13" y="36">Good course</text>
            <text className={a.noteText} x="13" y="56">in March?</text>
            <path className={a.scribble} d="M13 65C28 60 40 68 54 63S74 63 84 61" />
          </g>

          <g className={a.pins}>
            <circle cx="92" cy="36" r="5.5" />
            <circle cx="203" cy="26" r="5.5" />
            <circle cx="313" cy="24" r="5.5" />
            <circle cx="108" cy="236" r="5.5" />
            <circle cx="314" cy="250" r="5.5" />
            <circle cx="200" cy="404" r="6.5" />
          </g>
        </svg>

        <div className={a.list}>
          <p className={a.listHead}>
            <span className={a.listName}>{SITE_NAME}</span>
            <span className={s.exLabel}>Illustration</span>
          </p>
          <ul>
            {EVENTS.map((e) => (
              <li key={e.name}>
                <span className={a.date}>
                  {e.day}
                  <small>{e.month}</small>
                </span>
                <span className={a.ev}>
                  <b>{e.name}</b>
                  <span>{e.place}</span>
                </span>
                <span className={a.tag}>{e.tag}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </figure>
  )
}
