'use client'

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
import type { Conference, CourseSession } from '@/lib/types'

// 44 px rows on coarse pointers (the dropdown's own rows are 32 px), compact on a fine pointer.
const ITEM = 'min-h-11 xl:min-h-9'

/**
 * Event page "Add to calendar": Google Calendar (outbound link), Apple Calendar and a plain download (both the same
 * .ics, which Apple Calendar opens). Shown in the cases the old "Export .ics" button was: a start date or an
 * abstract deadline. Saving an event is what puts it on MedConf's own /calendar; this is for an EXTERNAL calendar.
 */
export function AddToCalendarMenu({
  conference,
  sessions,
}: {
  conference: Conference
  sessions?: readonly CourseSession[]
}) {
  if (!conference.start_date && !conference.abstract_deadline) return null
  const google = googleCalendarUrl(conference, sessions)
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="outline" className="h-11 xl:h-9">
          <Calendar className="size-4" aria-hidden />
          Add to calendar
          <ChevronDown className="size-4" aria-hidden />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="min-w-48">
        {google && (
          <DropdownMenuItem asChild className={ITEM}>
            <a href={google} target="_blank" rel="noopener noreferrer">
              Google Calendar
            </a>
          </DropdownMenuItem>
        )}
        <DropdownMenuItem className={ITEM} onSelect={() => downloadIcs(conference, sessions)}>
          Apple Calendar
        </DropdownMenuItem>
        <DropdownMenuItem className={ITEM} onSelect={() => downloadIcs(conference, sessions)}>
          Download .ics
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
