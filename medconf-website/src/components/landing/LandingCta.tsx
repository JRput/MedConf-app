'use client'

// src/components/landing/LandingCta.tsx
//
// The call to action on the public specialty/society pages. The page is static (ISR, no cookies), so the
// server HTML always carries the sign-up card; once the session is known, a signed-in visitor sees a link
// into the members-only directory view of the same subject instead. Plain links only: no gate dialog,
// no analytics event.

import Link from 'next/link'
import { Button } from '@/components/ui/button'
import { PRESS } from '@/components/community/press'
import { InkGate } from '@/components/auth/InkGate'
import { SignInActions } from '@/components/auth/SignInPrompt'
import { useAuth } from '@/hooks/useAuth'
import { LANDING_CTA_TEXT } from '@/lib/landing-copy'

export function LandingCta({
  next,
  directoryHref,
  teaserShown = false,
}: {
  next: string
  directoryHref: string
  /** The blurred teaser (LandingTeaser) carries the sign-up card: signed out, this card is then left out. */
  teaserShown?: boolean
}) {
  const { user } = useAuth()

  if (user) {
    return (
      <section aria-label="Open in the directory" className="space-y-3 rounded-2xl border border-border bg-surface p-5">
        <p className="type-heading text-fg-strong">You are signed in</p>
        <p className="type-body text-fg-muted">The directory shows fees, CPD points and abstract deadlines for these events, with filters.</p>
        <Button asChild size="lg" className={PRESS}>
          <Link href={directoryHref}>Open in the directory</Link>
        </Button>
      </section>
    )
  }

  if (teaserShown) return null

  return (
    <section aria-label="Create a free account">
      <InkGate label="Free account" className="space-y-3">
        <p className="type-heading text-fg-strong">{LANDING_CTA_TEXT}</p>
        <p className="type-body text-fg-muted">It takes a minute. You can also save events, get reminders and keep a CPD log.</p>
        <SignInActions next={next} />
      </InkGate>
    </section>
  )
}
