'use client'

// Wayfinding for the event page. Two presentations of the same links, mounted in two places by the page:
//   variant="rail"  desktop (>= 1280 px): sticky left index with a 2 px clay marker that follows the section in view
//   variant="chips" below 1280 px: a sticky, horizontally scrollable chip row under the header
// Scroll-spy: a rAF-throttled scroll listener compares MEASURED section tops with a reading line (35 % of the
// viewport) — Level 2 deviation from IntersectionObserver, recorded: one cheap pass gives a total order of the
// sections (the marker can never stick on an out-of-order list) and doubles as the re-check for sections that
// render late (a MutationObserver on <main> schedules the same pass, so "Reminders" joins once it mounts).
// Clicking uses native scrollIntoView after stopSmoothScroll() (so a Lenis glide cannot fight it; instant under
// reduced motion), then moves focus to the section and writes #id to the URL (replaceState: no history entry).
// Content and anchors work without JS (plain #hash links).

import { useEffect, useRef, useState } from 'react'
import { stopSmoothScroll } from '@/components/motion/SmoothScroll'
import { activeSectionId, presentSections, type EventSection } from '@/lib/event/section-spy'
import { cn } from '@/lib/utils'

const SETTLE_MS = 1500 // how long a declared-but-not-yet-mounted section stays listed
const LINK_H = 44 // px (a 44 px target), fixed so the marker is a pure translateY

export function EventSectionNav({ sections, variant, className }: { sections: readonly EventSection[]; variant: 'rail' | 'chips'; className?: string }) {
  const [shown, setShown] = useState<readonly EventSection[]>(sections)
  const [active, setActive] = useState<string | null>(sections[0]?.id ?? null)
  const rowRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    let raf = 0
    // Late-mounting sections ("Reminders" mounts after auth resolves): until every declared section has been seen once,
    // or SETTLE_MS have passed, an absent one stays listed (as in the server HTML) instead of dropping out and coming
    // back — no flicker. After that the list follows the DOM as before.
    let settled = false
    const measure = () => {
      raf = 0
      const present = presentSections(sections, (id) => !!document.getElementById(id))
      if (present.length === sections.length) settled = true
      const listed = settled ? present : sections
      setShown((prev) => (prev.length === listed.length && prev.every((p, i) => p.id === listed[i].id) ? prev : listed))
      const tops = present.map((s) => ({ id: s.id, top: (document.getElementById(s.id) as HTMLElement).getBoundingClientRect().top }))
      const doc = document.documentElement
      const atBottom = window.innerHeight + window.scrollY >= doc.scrollHeight - 2
      const next = activeSectionId(tops, window.innerHeight, atBottom)
      setActive((prev) => (prev === next ? prev : next))
    }
    const schedule = () => {
      if (!raf) raf = requestAnimationFrame(measure)
    }
    const settle = window.setTimeout(() => {
      settled = true
      schedule()
    }, SETTLE_MS)
    measure()
    window.addEventListener('scroll', schedule, { passive: true })
    window.addEventListener('resize', schedule)
    const mo = new MutationObserver(schedule)
    mo.observe(document.querySelector('main') ?? document.body, { childList: true, subtree: true })
    return () => {
      window.removeEventListener('scroll', schedule)
      window.removeEventListener('resize', schedule)
      mo.disconnect()
      window.clearTimeout(settle)
      if (raf) cancelAnimationFrame(raf)
    }
  }, [sections])

  // Chip row: keep the active chip in view by moving the row itself (never the page).
  useEffect(() => {
    if (variant !== 'chips' || !active) return
    const row = rowRef.current
    const chip = row?.querySelector<HTMLElement>(`[data-sec="${active}"]`)
    if (!row || !chip) return
    row.scrollLeft = chip.offsetLeft - (row.clientWidth - chip.offsetWidth) / 2
  }, [active, variant])

  const go = (e: React.MouseEvent<HTMLAnchorElement>, id: string) => {
    const el = document.getElementById(id)
    if (!el) return
    e.preventDefault()
    stopSmoothScroll()
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    el.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'start' })
    setActive(id)
    // Keyboard and screen-reader users land in the section, and the URL carries it (no new history entry).
    if (!el.hasAttribute('tabindex')) el.setAttribute('tabindex', '-1')
    el.focus({ preventScroll: true })
    window.history.replaceState(null, '', `#${id}`)
  }

  if (shown.length < 2) return null
  const activeIndex = Math.max(0, shown.findIndex((s) => s.id === active))

  if (variant === 'rail') {
    return (
      <nav aria-label="On this page" className={cn('sticky top-24', className)}>
        <ul className="relative border-l border-border">
          <span
            aria-hidden
            className="absolute -left-px top-0 w-0.5 rounded-sm bg-clay transition-transform duration-[250ms] ease-[var(--ease-in-out)] motion-reduce:transition-none"
            style={{ height: LINK_H, transform: `translateY(${activeIndex * LINK_H}px)` }}
          />
          {shown.map((s) => (
            <li key={s.id}>
              <a
                href={`#${s.id}`}
                data-sec={s.id}
                aria-current={s.id === active ? 'location' : undefined}
                onClick={(e) => go(e, s.id)}
                style={{ height: LINK_H }}
                className={cn(
                  'flex items-center rounded-sm pl-3.5 text-[0.84375rem] outline-none transition-colors duration-150 focus-visible:ring-2 focus-visible:ring-ring',
                  s.id === active ? 'font-medium text-fg-strong' : 'text-fg-subtle hover-fine:hover:text-fg',
                )}
              >
                {s.label}
              </a>
            </li>
          ))}
        </ul>
      </nav>
    )
  }

  return (
    <nav aria-label="On this page" className={cn('sticky top-16 z-30 -mx-4 mb-6 border-b border-border bg-bg px-4 sm:-mx-6 sm:px-6', className)}>
      <div ref={rowRef} className="flex gap-2 overflow-x-auto py-2 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
        {shown.map((s) => (
          <a
            key={s.id}
            href={`#${s.id}`}
            data-sec={s.id}
            aria-current={s.id === active ? 'location' : undefined}
            onClick={(e) => go(e, s.id)}
            className={cn(
              'press inline-flex min-h-11 shrink-0 items-center rounded-md border px-3.5 text-[0.84375rem] font-medium outline-none transition-colors duration-150 focus-visible:ring-2 focus-visible:ring-ring',
              s.id === active
                ? 'border-brand-border bg-brand-subtle text-brand-text'
                : 'border-border bg-surface text-fg-muted hover-fine:hover:border-border-strong hover-fine:hover:text-fg',
            )}
          >
            {s.label}
          </a>
        ))}
      </div>
    </nav>
  )
}
