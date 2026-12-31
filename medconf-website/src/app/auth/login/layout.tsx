// src/app/auth/login/layout.tsx
// Search details only: the page itself is a client component, which cannot export metadata.
import type { Metadata } from 'next'
import { SITE_NAME } from '@/lib/site'

// One main address: the many /auth/login?next=... links are the same page, so Google keeps only this one.
export const metadata: Metadata = {
  title: `Sign in — ${SITE_NAME}`,
  description: `Sign in to ${SITE_NAME} to search medical conferences, save events and keep your CPD log.`,
  alternates: { canonical: '/auth/login' },
}

export default function Layout({ children }: { children: React.ReactNode }) {
  return children
}
