import { Reveal } from '@/components/motion/Reveal'
import { Badge } from '@/components/ui/badge'
import { hasAbstractSection } from '@/lib/conference-helpers'
import { abstractStatus, informativeNote } from '@/lib/event/abstract-status'
import type { Conference } from '@/lib/types'
import type { FactField } from '@/lib/community/types'
import { CommunityTag } from '@/components/community/CommunityTag'
import { FieldCheckedNote } from '@/components/event/CheckedLine'
import { abstractCheckedDate } from '@/lib/checked-on'

/** Abstract submission status — only renders when there's something to say. */
export function AbstractsBlock({
  conference,
  communityFields = [],
}: {
  conference: Conference
  /** Fields whose value came from the community overlay (see lib/community/overlay). */
  communityFields?: readonly FactField[]
}) {
  const fromCommunity = communityFields.some((f) => f === 'abstract_deadline' || f === 'abstract_deadline_note')
  if (!hasAbstractSection(conference)) return null
  const status = abstractStatus({
    open: conference.abstract_open,
    deadline: conference.abstract_deadline,
    note: conference.abstract_deadline_note,
    opens: conference.abstract_opens,
    opensText: conference.abstract_opens_text,
  })
  if (status.kind === 'none') return null
  const note = informativeNote(status)

  return (
    <section id="ev-abstracts" className="scroll-mt-32 space-y-2 xl:scroll-mt-24">
      <Reveal as="h2" className="type-poster-xs flex flex-wrap items-center gap-x-3 gap-y-1 text-fg-strong">
        Abstract submissions
        {fromCommunity && <CommunityTag />}
      </Reveal>
      <div className="rounded-lg border border-border bg-surface-muted px-4 py-3">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
          {status.word && <span className="type-body font-medium text-fg-strong">{status.word}</span>}
          {status.opening && (
            <span className="type-numeric text-[0.875rem] text-fg" data-testid="abstract-opening-line">
              {status.opening}
            </span>
          )}
          {status.deadlineLine && (
            <span className="type-numeric text-[0.875rem] text-fg" data-testid="abstract-deadline-line">
              {status.deadlineLine}
            </span>
          )}
          {status.pill && (
            <Badge
              variant={status.pill.variant}
              caps={false}
              className={status.pill.struck ? 'line-through decoration-1' : undefined}
            >
              {status.pill.text}
            </Badge>
          )}
        </div>
        {note && <p className="mt-1.5 type-small text-fg-muted">{note}</p>}
        {status.hint && <p className="mt-1.5 type-small text-fg-muted">{status.hint}</p>}
      </div>
      {!fromCommunity && <FieldCheckedNote label={conference.abstract_deadline ? 'Abstract deadline' : 'Abstract dates'} date={abstractCheckedDate(conference)} />}
    </section>
  )
}
