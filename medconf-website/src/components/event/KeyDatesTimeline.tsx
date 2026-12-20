'use client'

// The event page's key-dates timeline (signed-in full page only). Server picks the dates (lib/event/key-dates);
// this island draws the connecting line once on load and offers one "Add all to calendar" file.
// Line: one SVG segment between neighbouring dots (stroke-dashoffset, <= 900 ms in total, --ease-out), horizontal
// from `sm`, vertical on phones. Before hydration, and under reduced motion, the line is simply drawn.

import { useEffect, useState, type CSSProperties } from 'react'
import { CalendarPlus } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Reveal } from '@/components/motion/Reveal'
import { downloadKeyDatesIcs } from '@/lib/ics'
import type { KeyDate } from '@/lib/event/key-dates'
import { cn } from '@/lib/utils'

const TOTAL_DRAW_MS = 900

export function KeyDatesTimeline({
  dates,
  eventId,
  eventName,
  eventPath,
  className,
}: {
  dates: readonly KeyDate[]
  eventId: number
  eventName: string
  /** Path of the event page, e.g. /conferences/42 (made absolute in the browser for the .ics). */
  eventPath: string
  className?: string
}) {
  // 'idle' = server render / not yet armed (line fully drawn); 'armed' = hidden, about to draw; 'drawn'.
  const [phase, setPhase] = useState<'idle' | 'armed' | 'drawn'>('idle')

  useEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return // stays drawn
    const armed = requestAnimationFrame(() => {
      setPhase('armed')
      // two frames: the hidden state must paint before the transition target is applied
      requestAnimationFrame(() => setPhase('drawn'))
    })
    return () => cancelAnimationFrame(armed)
  }, [])

  const segments = dates.length - 1
  const segMs = Math.round(TOTAL_DRAW_MS / Math.max(segments, 1))
  const exportable = dates.filter((d) => d.kind !== 'today')

  const add = () =>
    downloadKeyDatesIcs({
      eventId,
      eventName,
      url: `${window.location.origin}${eventPath}`,
      dates: exportable.map((d) => ({ kind: d.kind, label: d.label, date: d.iso })),
    })

  const hiddenLine = phase === 'armed'

  return (
    <Reveal as="section" id="ev-dates" aria-labelledby="ev-dates-title" className={cn('scroll-mt-32 rounded-lg border border-border bg-surface p-4 sm:p-5 xl:scroll-mt-24', className)}>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h2 id="ev-dates-title" className="type-h3 text-fg-strong">
          Key dates
        </h2>
        <Button variant="outline" size="sm" className="min-h-11 sm:min-h-8" onClick={add}>
          <CalendarPlus className="size-4" aria-hidden />
          Add all {exportable.length} to calendar
        </Button>
      </div>

      <ol className="grid sm:[grid-template-columns:repeat(var(--cols),minmax(0,1fr))]" style={{ '--cols': dates.length } as CSSProperties}>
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
                  <Connector orientation="vertical" index={i} segMs={segMs} hidden={hiddenLine} />
                  <Connector orientation="horizontal" index={i} segMs={segMs} hidden={hiddenLine} />
                </>
              )}
              <time dateTime={d.iso} className="type-numeric block text-[0.9375rem] font-semibold text-fg-strong">
                {d.display}
              </time>
              <span className="type-small block text-fg-muted">{d.label}</span>
              {d.chip && d.tone && (
                <Badge variant={d.tone} className="mt-1.5">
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

function Connector({
  orientation,
  index,
  segMs,
  hidden,
}: {
  orientation: 'horizontal' | 'vertical'
  index: number
  segMs: number
  hidden: boolean
}) {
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
          className={layer === 0 ? 'stroke-border-strong' : 'stroke-brand'}
          // layer 1 is the brand line that draws once
          strokeDasharray={layer === 1 ? 1 : undefined}
          style={
            layer === 1
              ? {
                  strokeDashoffset: hidden ? 1 : 0,
                  transition: hidden ? 'none' : `stroke-dashoffset ${segMs}ms var(--ease-out) ${index * segMs}ms`,
                }
              : undefined
          }
        />
      ))}
    </svg>
  )
}
