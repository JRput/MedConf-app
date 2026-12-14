'use client'

// src/components/auth/TeaserBlur.tsx
//
// Wraps the "rest of the list" rows. Signed out: the rows are blurred (6px),
// faded out toward the bottom, hidden from assistive tech and from focus
// (aria-hidden + inert), unselectable, and a sign-in card sits over them.
// Signed in: the rows render normally and interactive, no overlay (frame: BlurOverlay). The rows
// handed in must carry only teaser-class fields (name, society, dates) —
// blur is presentation, not protection, so nothing sensitive may be in them.

import { useGate } from './GateProvider'
import { SignInPrompt } from './SignInPrompt'
import { BlurOverlay } from './BlurOverlay'

export function TeaserBlur({
  children,
  total,
  next,
  noun = 'events this month',
}: {
  children: React.ReactNode
  /** Total behind the gate, for the CTA copy. */
  total: number
  next: string
  noun?: string
}) {
  const { user, loading } = useGate()

  if (user) return <>{children}</>

  return (
    <BlurOverlay
      cardHidden={loading}
      card={
        <SignInPrompt
          next={next}
          title={`See all ${total.toLocaleString('en-GB')} ${noun}`}
          body="Unlock the full list with a free account: search, fees, CPD points and deadlines."
          className="w-full max-w-md"
        />
      }
    >
      {children}
    </BlurOverlay>
  )
}
