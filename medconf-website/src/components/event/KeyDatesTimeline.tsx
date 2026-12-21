'use client'

// The event page's key-dates timeline (signed-in full page only). Server picks the dates (lib/event/key-dates);
// this island draws the connecting line once on load and offers one "Add all to calendar" file.
// Line: one SVG segment between neighbouring dots, horizontal from `sm`, vertical on phones. ONE eased progress
// (--kd-p on the list, 900 ms, --ease-out; see globals.css) drives every segment's stroke-dashoffset, so the line
// draws once across all segments with a single curve. The server HTML is hidden-until-drawn only where scripting
// is on (`@media (scripting: enabled)`), so there is no draw / erase / redraw; the draw starts when the list scrolls
// into view. Without JS, under reduced motion, or where @property is unsupported, the line is simply drawn.

import { useEffect, useRef, useState, type CSSProperties } from 'react'
import { CalendarPlus } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Reveal } from '@/components/motion/Reveal'
import { downloadKeyDatesIcs } from '@/lib/ics'
import type { KeyDate } from '@/lib/event/key-dates'
import { cn } from '@/lib/utils'

export function KeyDatesTimeline({
  dates,
  eventId,
  eventName,
  eventPath,
  mayBeCancelled = false,
  className,
}: {
  dates: readonly KeyDate[]
  eventId: number
  eventName: string
  /** Path of the event page, e.g. /conferences/42 (made absolute in the browser for the .ics). */
  eventPath: string
  /** The page carries a cancellation notice: the .ics says so too, like the other exports. */
  mayBeCancelled?: boolean
  className?: string
}) {
  // 'pending' = as server-rendered (the stylesheet hides the line only when scripting is on); 'run' = draw.
  const [draw, setDraw] = useState<'pending' | 'run'>('pending')
  const listRef = useRef<HTMLOListElement | null>(null)

  useEffect(() => {
    const el = listRef.current
    if (!el || typeof IntersectionObserver === 'undefined') {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- no observer available: show the line drawn
      setDraw('run')
      return
    }
    const io = new IntersectionObserver(
      (entries) => {
        if (!entries.some((e) => e.isIntersecting)) return
        io.disconnect()
        setDraw('run')
      },
      { threshold: 0.4 },
    )
    io.observe(el)
    return () => io.disconnect()
  }, [])

  const exportable = dates.filter((d) => d.kind !== 'today')

  const add = () =>
    downloadKeyDatesIcs({
      eventId,
      eventName,
      url: `${window.location.origin}${eventPath}`,
      mayBeCancelled,
      dates: exportable.map((d) => ({ kind: d.kind, label: d.label, date: d.iso })),
    })

  return (
    <Reveal as="section" id="ev-dates" aria-labelledby="ev-dates-title" className={cn('scroll-mt-32 rounded-lg border border-border bg-surface p-4 sm:p-5 xl:scroll-mt-24', className)}>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h2 id="ev-dates-title" className="type-mono-label text-fg-strong">
          Key dates
        </h2>
        <Button variant="outline" size="sm" className="min-h-11 lg:min-h-8" onClick={add}>
          <CalendarPlus className="size-4" aria-hidden />
          Add all {exportable.length} to calendar
        </Button>
      </div>

      <ol
        ref={listRef}
        data-draw={draw}
        className="kd-timeline grid sm:[grid-template-columns:repeat(var(--cols),minmax(0,1fr))]"
        style={{ '--cols': dates.length, '--kd-n': Math.max(dates.length - 1, 1) } as CSSProperties}
      >
        {dates.map((d, i) => {
          const last = i === dates.length - 1
          const now = d.kind === 'today'
          return (
            <li key={d.kind} className="relative pb-5 pl-8 last:pb-0 sm:pb-0 sm:pl-0 sm:pt-7">
              {/* dot */}
              <span
                aria-hidden
                className={cn(
                  'absolute left-0 top-0.5 size-[18px] rounded-full border-2 sm:top-0',
                  now ? 'border-clay bg-clay' : d.tone === 'danger' ? 'border-danger bg-surface' : 'border-border-strong bg-surface',
                )}
              />
              {/* connector to the next dot: grey base + brand line that draws */}
              {!last && (
                <>
                  <Connector orientation="vertical" index={i} />
                  <Connector orientation="horizontal" index={i} />
                </>
              )}
              <time dateTime={d.iso} className="type-numeric block text-[0.9375rem] font-semibold text-fg-strong">
                {d.display}
              </time>
              <span className="type-small block text-fg-muted">{d.label}</span>
              {d.chip && d.tone && (
                <Badge variant={d.tone} caps={false} className="mt-1.5">
                  {d.chip}
                </Badge>
              )}
            </li>
          )
        })}
      </ol>
    </Reveal>
  )
}

function Connector({ orientation, index }: { orientation: 'horizontal' | 'vertical'; index: number }) {
  const horizontal = orientation === 'horizontal'
  return (
    <svg
      aria-hidden
      className={cn(
        'pointer-events-none absolute overflow-visible',
        horizontal ? 'left-[22px] top-[8px] hidden h-[2px] w-[calc(100%-26px)] sm:block' : 'left-[8px] top-[22px] h-[calc(100%-22px)] w-[2px] sm:hidden',
      )}
    >
      {[0, 1].map((layer) => (
        <line
          key={layer}
          x1={horizontal ? 0 : 1}
          y1={horizontal ? 1 : 0}
          x2={horizontal ? '100%' : 1}
          y2={horizontal ? 1 : '100%'}
          pathLength={1}
          strokeWidth={2}
          strokeLinecap="round"
          className={layer === 0 ? 'stroke-border-strong' : 'kd-line stroke-brand'}
          // layer 1 is the brand line: its dash offset follows the list's single progress (see globals.css)
          strokeDasharray={layer === 1 ? 1 : undefined}
          style={layer === 1 ? ({ '--kd-i': index } as CSSProperties) : undefined}
        />
      ))}
    </svg>
  )
}
