'use client'

import * as React from 'react'
import { Calendar, ChevronDown } from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { downloadIcs } from '@/lib/ics'
import { googleCalendarUrl } from '@/lib/calendar-links'
import { cn } from '@/lib/utils'
import type { Conference, CourseSession } from '@/lib/types'

// 44 px rows on coarse pointers (the dropdown's own rows are 32 px), compact on a fine pointer.
const ITEM = 'min-h-11 xl:min-h-9'

/**
 * The one "Add to calendar" menu used by the event page, the directory's expanded row and the /calendar side panel:
 * Google Calendar (outbound link; omitted when `google` is null), Apple Calendar and Download .ics (both run
 * `onDownload`: Apple Calendar opens the .ics file). Opened from the keyboard it appears without motion.
 */
export function CalendarMenu({
  google,
  onDownload,
  triggerClassName,
}: {
  google: string | null
  onDownload: () => void
  triggerClassName?: string
}) {
  // Keyboard-initiated actions never animate: remember how the menu was opened and let the content drop its motion.
  const [instant, setInstant] = React.useState(false)
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          variant="outline"
          className={cn('h-11 xl:h-9', triggerClassName)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' || e.key === ' ' || e.key === 'ArrowDown') setInstant(true)
          }}
          onPointerDown={() => setInstant(false)}
        >
          <Calendar className="size-4" aria-hidden />
          Add to calendar
          <ChevronDown className="size-4" aria-hidden />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="min-w-48" data-instant={instant ? 'true' : undefined}>
        {google && (
          <DropdownMenuItem asChild className={ITEM}>
            <a href={google} target="_blank" rel="noopener noreferrer">
              Google Calendar
              <span className="sr-only">(opens in a new tab)</span>
            </a>
          </DropdownMenuItem>
        )}
        <DropdownMenuItem className={ITEM} onSelect={onDownload}>
          Apple Calendar
          <span className="ml-auto text-xs text-fg-subtle">.ics file</span>
        </DropdownMenuItem>
        <DropdownMenuItem className={ITEM} onSelect={onDownload}>
          Download .ics
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

/**
 * Event page "Add to calendar". Shown in the cases the old "Export .ics" button was: a start date or an abstract
 * deadline. Saving an event is what puts it on MedConf's own /calendar; this is for an EXTERNAL calendar.
 */
export function AddToCalendarMenu({
  conference,
  sessions,
}: {
  conference: Conference
  sessions?: readonly CourseSession[]
}) {
  if (!conference.start_date && !conference.abstract_deadline) return null
  return (
    <CalendarMenu
      google={googleCalendarUrl(conference, sessions)}
      onDownload={() => downloadIcs(conference, sessions)}
    />
  )
}
