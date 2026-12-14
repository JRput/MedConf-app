'use client'

// src/components/home/BrowseTileLink.tsx
//
// A homepage tile whose subject has a public landing page (UX Brief E §5). Signed out (and in the static
// server HTML, and while the session is still loading) it is a plain link to the public page — no sign-in
// gate, nothing gated to prefetch. Once a session is known it points at the filtered directory instead.

import Link from 'next/link'
import { cn } from '@/lib/utils'
import { browseTileHref } from '@/lib/home-teaser'
import { useGate } from '@/components/auth/GateProvider'

export function BrowseTileLink({
  href,
  publicHref,
  className,
  children,
}: {
  /** Members-only directory view. */
  href: string
  /** Public landing page. */
  publicHref: string
  className?: string
  children: React.ReactNode
}) {
  const { user } = useGate()
  return (
    <Link href={browseTileHref({ href, publicHref }, !!user)} className={cn('cursor-pointer', className)}>
      {children}
    </Link>
  )
}
