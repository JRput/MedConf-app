'use client'

// "Search a city or event": a combobox over the Atlas's own data. Countries frame the map, places open the city,
// events open their city on that event, and the last option filters every number on the page by the words typed.
// The list appears and goes at once when the keyboard drove it (typing, Enter, Escape) and with its short fade when a
// pointer did (a press on the field, an option or elsewhere on the page): a keyboard action never animates.

import * as React from 'react'
import { ArrowRight, Search, X } from 'lucide-react'
import { cn } from '@/lib/utils'
import type { AtlasData } from '@/lib/atlas/data'
import type { Placements } from '@/lib/atlas/group'
import { placeIndex, searchAtlas } from '@/lib/atlas/search'
import { formatDateRange } from '@/lib/format'
import { COUNT, LIST_HEAD, Option, useListNav } from '@/components/atlas/listbox'

type Pick =
  | { kind: 'country'; country: string }
  | { kind: 'place'; city: string; country: string | null }
  | { kind: 'event'; event: number; cityKey: string }
  | { kind: 'text'; text: string }

const fmt = (n: number) => n.toLocaleString('en-GB')

export function AtlasSearch({
  data,
  placements,
  activeText,
  onPick,
  onOpenChange,
  closeSignal,
}: {
  data: AtlasData | null
  placements: Placements | null
  /** the search words currently filtering the map (directory `q`) */
  activeText: string
  /** fromKeyboard: picked with Enter (or a click with no pointer), so what it opens appears at once */
  onPick: (pick: Pick, fromKeyboard: boolean) => void
  onOpenChange: (open: boolean) => void
  /** bumping this closes the list (Escape handled by the page) */
  closeSignal: number
}) {
  const [value, setValue] = React.useState(activeText)
  const [lastActive, setLastActive] = React.useState(activeText)
  if (lastActive !== activeText) {
    setLastActive(activeText)
    setValue(activeText)
  }
  const [open, setOpen] = React.useState(false)
  // The page's Escape closes the list: a keyboard action, so at once.
  const [closedAt, setClosedAt] = React.useState(closeSignal)
  const [instant, setInstant] = React.useState(false)
  if (closedAt !== closeSignal) {
    setClosedAt(closeSignal)
    setInstant(true)
    if (open) setOpen(false)
  }
  // Any press on the page gives the list its motion back (it may be about to close because of that press).
  React.useEffect(() => {
    if (!open) return
    const onDown = () => setInstant(false)
    document.addEventListener('pointerdown', onDown, true)
    return () => document.removeEventListener('pointerdown', onDown, true)
  }, [open])
  const index = React.useMemo(() => (data ? placeIndex(data) : []), [data])
  const results = React.useMemo(
    () => (data && placements ? searchAtlas(data, index, placements, value) : { countries: [], places: [], events: [] }),
    [data, index, placements, value]
  )
  const q = value.trim()
  const showList = open && q.length >= 2

  React.useEffect(() => {
    onOpenChange(showList)
  }, [showList, onOpenChange])

  const options: { pick: Pick; head?: string; node: React.ReactNode; n?: number }[] = []
  results.countries.forEach((c, i) =>
    options.push({ pick: { kind: 'country', country: c }, head: i === 0 ? 'Countries' : undefined, node: <span>{c}<span className="text-[0.75rem] text-fg-muted"> · fit to map</span></span> })
  )
  results.places.forEach((p, i) =>
    options.push({
      pick: { kind: 'place', city: p.place.city, country: p.place.country },
      head: i === 0 ? 'Places' : undefined,
      n: p.total,
      node: <span>{p.place.city}{p.place.country && <span className="text-[0.75rem] text-fg-muted"> · {p.place.country}</span>}</span>,
    })
  )
  if (data)
    results.events.forEach((r, i) => {
      const e = data.events[r.event]
      const city = placements?.cities.get(r.place)?.place.city
      options.push({
        pick: { kind: 'event', event: r.event, cityKey: r.place },
        head: i === 0 ? 'Events' : undefined,
        node: (
          <span className="min-w-0">
            <span className="block truncate">{e.name}</span>
            <span className="text-[0.75rem] text-fg-muted">{[e.start ? formatDateRange(e.start, e.end) : null, city].filter(Boolean).join(' · ')}</span>
          </span>
        ),
      })
    })
  if (q.length >= 2)
    options.push({
      pick: { kind: 'text', text: q },
      node: (
        <span className="flex items-center gap-2">
          Show all events matching “{q}”
          <ArrowRight className="size-4" aria-hidden />
        </span>
      ),
    })

  const pick = (i: number, fromKeyboard: boolean) => {
    const o = options[i]
    if (!o) return
    setInstant(fromKeyboard)
    setOpen(false)
    if (o.pick.kind !== 'text') setValue(activeText)
    onPick(o.pick, fromKeyboard)
  }
  const nav = useListNav('atlas-s', options.length, pick, q)

  return (
    // a press on the field (or the list) is a pointer action: the list keeps its fade
    <div className="relative" onPointerDown={() => setInstant(false)}>
      <label className="flex h-9 items-center gap-2 rounded-[10px] border border-border bg-bg pr-1.5 pl-[11px] text-sm focus-within:border-brand pointer-coarse:h-11">
        <Search className="size-4 shrink-0 text-fg-muted" aria-hidden />
        <input
          type="search"
          value={value}
          onChange={(e) => {
            setValue(e.target.value)
            setOpen(true)
          }}
          onFocus={() => setOpen(true)}
          onBlur={() => setOpen(false)}
          onKeyDown={(e) => {
            setInstant(true)
            nav.onKeyDown(e)
          }}
          disabled={!data}
          placeholder="Search a city or event"
          aria-label="Search a city or event"
          role="combobox"
          aria-expanded={showList}
          aria-controls="atlas-search-list"
          aria-autocomplete="list"
          aria-activedescendant={showList && options.length ? `atlas-s-${nav.active}` : undefined}
          autoComplete="off"
          className="h-full min-w-0 flex-1 bg-transparent outline-none placeholder:text-fg-muted disabled:cursor-default [&::-webkit-search-cancel-button]:hidden"
        />
        {(value || activeText) && (
          <button
            type="button"
            aria-label="Clear search"
            onMouseDown={(e) => e.preventDefault()}
            onClick={(e) => {
              setValue('')
              if (activeText) onPick({ kind: 'text', text: '' }, e.detail === 0)
            }}
            // 36 px drawn inside the 44 px field; on touch screens the press area reaches 44 px (F-A8 L1)
            className="press relative grid size-8 shrink-0 place-items-center rounded-[7px] text-fg-muted hover-fine:hover:bg-surface-hover pointer-coarse:size-9 pointer-coarse:after:absolute pointer-coarse:after:-inset-1 pointer-coarse:after:content-['']"
          >
            <X className="size-4" aria-hidden />
          </button>
        )}
      </label>
      <div
        data-state={showList ? 'open' : 'closed'}
        data-instant={instant ? '' : undefined}
        className="atlas-menu absolute top-[calc(100%+8px)] right-0 z-40 w-full min-w-[320px] rounded-xl border border-border bg-surface p-1.5 shadow-[var(--atlas-shadow-lg)] max-sm:-left-[60px] max-sm:w-auto max-sm:min-w-0"
      >
        <ul id="atlas-search-list" role="listbox" aria-label="Search results" data-lenis-prevent className="scroll-quiet max-h-[360px] overflow-y-auto overscroll-contain">
          {options.map((o, i) => (
            <React.Fragment key={i}>
              {o.head && (
                <li role="presentation" className={LIST_HEAD}>
                  {o.head}
                </li>
              )}
              <Option id={`atlas-s-${i}`} index={i} active={nav.active === i} onPick={(kb) => pick(i, kb)} onHover={() => nav.setActive(i)} className={cn(o.pick.kind === 'text' && 'text-brand-text')}>
                {o.node}
                {o.n != null && <span className={COUNT}>{fmt(o.n)}</span>}
              </Option>
            </React.Fragment>
          ))}
        </ul>
      </div>
    </div>
  )
}

export type AtlasSearchPick = Pick
