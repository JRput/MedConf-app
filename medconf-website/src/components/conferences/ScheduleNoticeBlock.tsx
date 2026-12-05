// src/components/conferences/ScheduleNoticeBlock.tsx
// Replaces the date + location rows of the event sidebar for course-hub courses that have no ordinary
// date (local centres, nothing listed, invitation only, no schedule). No centre list, ever.
import { CalendarClock, ExternalLink } from 'lucide-react'
import { Button } from '@/components/ui/button'
import type { ScheduleNotice } from '@/lib/courses/schedule'

export function ScheduleNoticeBlock({ notice }: { notice: ScheduleNotice }) {
  return (
    <div className="space-y-3" data-schedule-kind={notice.kind}>
      {(notice.headline || notice.regionLine) && (
        <div className="flex items-start gap-3">
          <CalendarClock className="mt-0.5 size-4 shrink-0 text-fg-subtle" strokeWidth={1.75} aria-hidden />
          <div className="min-w-0 space-y-1">
            {notice.headline && <p className="type-body font-medium text-fg-strong">{notice.headline}</p>}
            {notice.regionLine && <p className="type-small text-fg-muted">{notice.regionLine}</p>}
          </div>
        </div>
      )}
      {notice.cta && (
        <Button asChild variant={notice.kind === 'local_centres' ? 'default' : 'outline'} size="lg" className="h-auto min-h-11 w-full whitespace-normal py-2 text-center">
          <a href={notice.cta.href} target="_blank" rel="noopener noreferrer">
            {notice.cta.label}
            <ExternalLink className="size-4" aria-hidden />
          </a>
        </Button>
      )}
    </div>
  )
}
