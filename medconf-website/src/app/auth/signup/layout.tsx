// src/app/auth/signup/layout.tsx
// Search details only: the page itself is a client component, which cannot export metadata.
import type { Metadata } from 'next'
import { SITE_NAME } from '@/lib/site'

// One main address: the many /auth/signup?next=... links are the same page, so Google keeps only this one.
export const metadata: Metadata = {
  title: `Create a free account — ${SITE_NAME}`,
  description: `Create a free ${SITE_NAME} account to search medical conferences, save events, get deadline reminders and keep your CPD log.`,
  alternates: { canonical: '/auth/signup' },
}

export default function Layout({ children }: { children: React.ReactNode }) {
  return children
}
