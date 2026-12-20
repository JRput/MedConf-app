'use client'

// Wayfinding for the event page. Two presentations of the same links, mounted in two places by the page:
//   variant="rail"  desktop (>= 1280 px): sticky left index with a 2 px clay marker that follows the section in view
//   variant="chips" below 1280 px: a sticky, horizontally scrollable chip row under the header
// Scroll-spy: a rAF-throttled scroll listener compares section tops with a reading line (35 % of the viewport).
// Clicking uses native scrollIntoView after stopSmoothScroll() (so a Lenis glide cannot fight it); instant under
// reduced motion. Content and anchors work without JS (plain #hash links).

import { useEffect, useRef, useState } from 'react'
import { stopSmoothScroll } from '@/components/motion/SmoothScroll'
import { activeSectionId, presentSections, type EventSection } from '@/lib/event/section-spy'
import { cn } from '@/lib/utils'

const LINK_H = 36 // px, fixed so the marker is a pure translateY

export function EventSectionNav({ sections, variant, className }: { sections: readonly EventSection[]; variant: 'rail' | 'chips'; className?: string }) {
  const [shown, setShown] = useState<readonly EventSection[]>(sections)
  const [active, setActive] = useState<string | null>(sections[0]?.id ?? null)
  const rowRef = useRef<HTMLDivElement | null>(null)

  // Sections that render conditionally (reminders, organiser) drop out when absent from the DOM.
  useEffect(() => {
    const present = presentSections(sections, (id) => !!document.getElementById(id))
    // eslint-disable-next-line react-hooks/set-state-in-effect -- one-off reconciliation with the rendered DOM after mount
    setShown(present)
  }, [sections])

  useEffect(() => {
    if (shown.length === 0) return
    let raf = 0
    const measure = () => {
      raf = 0
      const tops = shown
        .map((s) => ({ id: s.id, el: document.getElementById(s.id) }))
        .filter((s): s is { id: string; el: HTMLElement } => !!s.el)
        .map((s) => ({ id: s.id, top: s.el.getBoundingClientRect().top }))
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
  }, [shown])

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
