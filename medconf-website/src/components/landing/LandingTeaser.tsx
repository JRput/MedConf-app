'use client'

// src/components/landing/LandingTeaser.tsx
//
// Ticket R-T4 (owner, 2026-12-14): under the listed events of a public specialty/society page, when the subject
// has more, five BLURRED PLACEHOLDER rows (generic text from landing-copy, never event data: the rows after the
// last one listed are never fetched) in the homepage's this-month teaser frame (BlurOverlay + the TeaserRows look), with a
// sign-in card carrying the owner's sentence (an ink gate since ticket S3, the same locked look as the event teaser). The CTA's `next` is the members-only directory view of the same
// subject. Signed in: nothing (the page's LandingCta already links into the directory).

import { BlurOverlay } from '@/components/auth/BlurOverlay'
import { InkGate } from '@/components/auth/InkGate'
import { SignInActions } from '@/components/auth/SignInPrompt'
import { PlaceholderRows } from '@/components/home/TeaserRows'
import { useAuth } from '@/hooks/useAuth'
import { LANDING_PLACEHOLDERS, LANDING_PLACEHOLDER_ROWS } from '@/lib/landing-copy'

export function LandingTeaser({ text, next }: { text: string; next: string }) {
  const { user, loading } = useAuth()
  if (user) return null
  return (
    <section aria-label="More events for members" data-testid="landing-teaser">
      <BlurOverlay
        cardHidden={loading}
        card={
          <InkGate className="w-full max-w-lg space-y-3 shadow-md">
            <p className="type-heading text-fg-strong">{text}</p>
            <SignInActions next={next} />
          </InkGate>
        }
      >
        {/* The homepage's placeholder rows, on this page's one radius (rounded-2xl, like the list, gates and empty states). */}
        <div className="[&>ul]:rounded-2xl">
          <PlaceholderRows rows={LANDING_PLACEHOLDERS.slice(0, LANDING_PLACEHOLDER_ROWS)} />
        </div>
      </BlurOverlay>
    </section>
  )
}
