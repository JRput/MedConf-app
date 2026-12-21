'use client'

// The societies list (KINETIC_PLAN §5.4). The same societies, counts, links and Follow buttons as before; what is new:
//  - kind filter (All / Royal colleges / Specialist / International / ...): client-side over the list the server already
//    rendered, with one underline that slides to the chosen kind (transform only; a keyboard-made change moves it
//    without animation, as on the directory tabs);
//  - a sticky A–Z index: a vertical rail with a clay marker on desktop (>= 1024 px), a horizontal chip row of the
//    letters that exist below that. The active letter follows the scroll (rAF scroll listener, same reading line as the
//    event page rail); clicking a letter stops any smooth-scroll glide first, then jumps natively (instant under reduced
//    motion);
//  - cards lift 2 px on mouse hover only; the arrow nudges 4 px.
// Level-2 decision: the old per-kind sections became one A–Z list; the kind now shows on each card and in the filter.

import * as React from 'react'
import Link from 'next/link'
import { ArrowRight } from 'lucide-react'
import { stopSmoothScroll } from '@/components/motion/SmoothScroll'
import { FollowButton } from '@/components/societies/FollowButton'
import { FlagIcon } from '@/components/admin/FlagIcon'
import { activeSectionId } from '@/lib/event/section-spy'
import { cn } from '@/lib/utils'
import { ALPHABET, KIND_GROUP_LABEL, filterSocieties, groupByLetter, presentGroups, type BrowseSociety, type KindFilter } from './browse'

const LETTER_H = 22 // px: fixed so the rail marker is a pure translateY

export function SocietiesBrowser({ items }: { items: BrowseSociety[] }) {
  const [filter, setFilter] = React.useState<KindFilter>('all')
  const shown = React.useMemo(() => filterSocieties(items, filter), [items, filter])
  const groups = React.useMemo(() => groupByLetter(shown), [shown])
  const chips = React.useMemo(() => presentGroups(items), [items])
  const present = React.useMemo(() => new Set(groups.map((g) => g.letter)), [groups])

  const [active, setActive] = React.useState<string | null>(null)
  const letterRowRef = React.useRef<HTMLDivElement | null>(null)

  // Scroll-spy over the letter headings that exist for the current filter.
  React.useEffect(() => {
    const ids = groups.map((g) => g.letter)
    if (ids.length === 0) return
    let raf = 0
    const measure = () => {
      raf = 0
      const tops = ids
        .map((l) => ({ id: l, el: document.getElementById(`letter-${l}`) }))
        .filter((x): x is { id: string; el: HTMLElement } => !!x.el)
        .map((x) => ({ id: x.id, top: x.el.getBoundingClientRect().top }))
      const doc = document.documentElement
      const atBottom = window.innerHeight + window.scrollY >= doc.scrollHeight - 2
      setActive(activeSectionId(tops, window.innerHeight, atBottom))
    }
    const onScroll = () => {
      if (!raf) raf = requestAnimationFrame(measure)
    }
    measure()
    window.addEventListener('scroll', onScroll, { passive: true })
    window.addEventListener('resize', onScroll)
    return () => {
      window.removeEventListener('scroll', onScroll)
      window.removeEventListener('resize', onScroll)
      if (raf) cancelAnimationFrame(raf)
    }
  }, [groups])

  // Phone letter row: keep the active letter in view by moving the row itself, never the page.
  React.useEffect(() => {
    const row = letterRowRef.current
    const chip = active ? row?.querySelector<HTMLElement>(`[data-letter="${active}"]`) : null
    if (!row || !chip) return
    row.scrollLeft = chip.offsetLeft - (row.clientWidth - chip.offsetWidth) / 2
  }, [active])

  const go = (e: React.MouseEvent<HTMLAnchorElement>, letter: string) => {
    const el = document.getElementById(`letter-${letter}`)
    if (!el) return
    e.preventDefault()
    stopSmoothScroll()
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    el.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'start' })
    setActive(letter)
  }

  const markerIndex = Math.max(0, active ? ALPHABET.indexOf(active) : 0)

  return (
    <div className="pt-6 lg:grid lg:grid-cols-[2.25rem_minmax(0,1fr)] lg:gap-8">
      {/* Desktop: vertical A–Z rail with a clay marker */}
      <nav aria-label="Jump to a letter" className="sticky top-24 hidden self-start lg:block">
        <ul className="relative border-l border-border">
          <span
            aria-hidden
            className="absolute -left-px top-0 w-0.5 rounded-sm bg-clay transition-transform duration-[250ms] ease-[var(--ease-in-out)] motion-reduce:transition-none"
            style={{ height: LETTER_H, transform: `translateY(${markerIndex * LETTER_H}px)` }}
          />
          {ALPHABET.map((l) => (
            <li key={l} style={{ height: LETTER_H }}>
              {present.has(l) ? (
                <a
                  href={`#letter-${l}`}
                  onClick={(e) => go(e, l)}
                  aria-current={l === active ? 'location' : undefined}
                  className={cn(
                    'flex h-full items-center rounded-sm pl-3 text-[0.75rem] font-medium outline-none transition-colors duration-150 focus-visible:ring-2 focus-visible:ring-ring',
                    l === active ? 'text-fg-strong' : 'text-fg-muted hover-fine:hover:text-fg'
                  )}
                >
                  {l}
                </a>
              ) : (
                <span aria-hidden className="flex h-full items-center pl-3 text-[0.75rem] text-fg-subtle opacity-40">
                  {l}
                </span>
              )}
            </li>
          ))}
        </ul>
      </nav>

      <div className="min-w-0">
        {/* Sticky bar under the header: kind filter, plus the letter chips below 1024 px */}
        <div className="sticky top-16 z-30 -mx-4 border-b border-border bg-bg px-4 sm:-mx-6 sm:px-6 lg:mx-0 lg:px-0">
          <KindTabs chips={chips} value={filter} onChange={setFilter} />
          <div ref={letterRowRef} aria-label="Jump to a letter" role="group" className="flex gap-1.5 overflow-x-auto pb-2 [scrollbar-width:none] lg:hidden [&::-webkit-scrollbar]:hidden">
            {groups.map((g) => (
              <a
                key={g.letter}
                href={`#letter-${g.letter}`}
                data-letter={g.letter}
                onClick={(e) => go(e, g.letter)}
                aria-current={g.letter === active ? 'location' : undefined}
                className={cn(
                  'press inline-flex min-h-11 min-w-11 shrink-0 items-center justify-center rounded-md border px-2 text-[0.84375rem] font-medium outline-none transition-colors duration-150 focus-visible:ring-2 focus-visible:ring-ring',
                  g.letter === active ? 'border-brand-border bg-brand-subtle text-brand-text' : 'border-border bg-surface text-fg-muted'
                )}
              >
                {g.letter}
              </a>
            ))}
          </div>
        </div>

        <p role="status" className="sr-only">
          {shown.length} {shown.length === 1 ? 'society' : 'societies'} shown
        </p>

        <div className="space-y-9 pt-6">
          {groups.map((g) => (
            <section key={g.letter} aria-labelledby={`letter-${g.letter}`} className="scroll-mt-44 lg:scroll-mt-32">
              <h2 id={`letter-${g.letter}`} className="type-heading mb-3 text-fg-strong">
                {g.letter}
              </h2>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {g.items.map((s) => (
                  <SocietyCard key={s.short} s={s} />
                ))}
              </div>
            </section>
          ))}
        </div>
      </div>
    </div>
  )
}

function SocietyCard({ s }: { s: BrowseSociety }) {
  return (
    <div
      className={cn(
        'group relative flex flex-col gap-2 rounded-lg border border-border bg-surface p-4',
        // Lift 2 px and tint on a real pointer only; transform + colour, --ease-out.
        'transition-[transform,background-color] duration-200 ease-[var(--ease-out)] motion-reduce:transition-none',
        'hover-fine:hover:-translate-y-0.5 hover-fine:hover:bg-surface-hover',
        'has-[h3_a:focus-visible]:ring-2 has-[h3_a:focus-visible]:ring-ring has-[h3_a:focus-visible]:ring-offset-2 has-[h3_a:focus-visible]:ring-offset-bg'
      )}
    >
      <div className="flex items-start justify-between gap-2">
        <h3 className="text-[0.9375rem] font-medium leading-snug text-fg-strong">
          {/* The whole tile opens the society's events; the Follow button sits above that link. */}
          <Link
            href={`/conferences?society=${encodeURIComponent(s.short)}`}
            className="outline-none after:absolute after:inset-0 after:rounded-lg after:content-['']"
          >
            {s.name}
          </Link>
        </h3>
        <ArrowRight
          className="size-4 shrink-0 text-fg-subtle transition-transform duration-200 ease-[var(--ease-out)] motion-reduce:transition-none hover-fine:group-hover:translate-x-1 hover-fine:group-hover:text-brand-text"
          aria-hidden
        />
      </div>
      <p className="type-mono-label text-fg-subtle">
        {KIND_GROUP_LABEL[s.group]} · {s.country}
      </p>
      <div className="mt-auto flex items-end justify-between gap-3">
        <p className="text-[0.8125rem] text-fg-muted">
          {s.count} upcoming event{s.count === 1 ? '' : 's'}
          {s.next && <span> · next {s.next}</span>}
        </p>
        <div className="flex shrink-0 items-center gap-1">
          {/* Admin-only: flag the whole society (renders nothing for everyone else) */}
          <FlagIcon kind="society" society={s.short} name={s.name} />
          <FollowButton code={s.short} name={s.name} next="/societies" />
        </div>
      </div>
    </div>
  )
}

/**
 * Kind filter: buttons with aria-pressed and one underline that slides to the chosen one. Same technique as the
 * directory's All / For you tabs: a 1 px bar moved with translateX and scaled to the button's width (transform only,
 * 200 ms, --ease-in-out); a pointer press may animate, a key press, the first placement and a resize do not. Until it
 * is placed (server HTML, no JavaScript) the pressed button draws its own underline.
 */
function KindTabs({
  chips,
  value,
  onChange,
}: {
  chips: Array<{ id: KindFilter; label: string; count: number }>
  value: KindFilter
  onChange: (v: KindFilter) => void
}) {
  const listRef = React.useRef<HTMLDivElement | null>(null)
  const barRef = React.useRef<HTMLSpanElement | null>(null)
  const pointerRef = React.useRef(false)
  const placedRef = React.useRef(false)

  const place = React.useCallback((animate: boolean) => {
    const list = listRef.current
    const bar = barRef.current
    const on = list?.querySelector<HTMLElement>('[aria-pressed="true"]')
    if (!list || !bar || !on) return
    const reduced = typeof window.matchMedia === 'function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches
    bar.style.transition = animate && !reduced ? 'transform 200ms var(--ease-in-out)' : 'none'
    bar.style.transform = `translateX(${on.offsetLeft}px) scaleX(${on.offsetWidth})`
    list.dataset.indicator = 'on'
  }, [])

  React.useLayoutEffect(() => {
    place(placedRef.current && pointerRef.current)
    placedRef.current = true
  }, [value, place])

  React.useEffect(() => {
    const list = listRef.current
    if (!list) return
    const onResize = () => place(false)
    const ro = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(onResize) : null
    ro?.observe(list)
    window.addEventListener('resize', onResize)
    return () => {
      ro?.disconnect()
      window.removeEventListener('resize', onResize)
    }
  }, [place])

  return (
    <div
      ref={listRef}
      role="group"
      aria-label="Filter societies by kind"
      className="group/kinds relative flex gap-1 overflow-x-auto [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
      onPointerDownCapture={() => {
        pointerRef.current = true
      }}
      onKeyDownCapture={() => {
        pointerRef.current = false
      }}
    >
      {chips.map((c) => (
        <button
          key={c.id}
          type="button"
          aria-pressed={value === c.id}
          onClick={() => onChange(c.id)}
          className={cn(
            'press relative inline-flex h-11 shrink-0 items-center gap-1.5 px-3 text-[0.9375rem] font-medium outline-none transition-colors duration-150 focus-visible:ring-2 focus-visible:ring-ring',
            'text-fg-muted hover-fine:hover:text-fg aria-pressed:text-fg-strong',
            // static underline until the sliding bar has been placed
            "after:absolute after:inset-x-3 after:bottom-0 after:h-0.5 after:bg-brand after:opacity-0 after:content-[''] aria-pressed:after:opacity-100 group-data-[indicator=on]/kinds:after:hidden"
          )}
        >
          {c.label}
          <span className="type-numeric text-[0.8125rem] font-normal text-fg-subtle">{c.count}</span>
        </button>
      ))}
      <span
        ref={barRef}
        aria-hidden
        data-tab-indicator
        className="pointer-events-none absolute bottom-0 left-0 h-0.5 w-px origin-left bg-brand opacity-0 group-data-[indicator=on]/kinds:opacity-100"
      />
    </div>
  )
}
