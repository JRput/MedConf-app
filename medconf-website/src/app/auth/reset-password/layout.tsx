// src/app/auth/reset-password/layout.tsx
// Search details only: the page itself is a client component, which cannot export metadata.
import type { Metadata } from 'next'
import { SITE_NAME } from '@/lib/site'

// A step in an account email flow, of no use in search results.
export const metadata: Metadata = {
  title: `Choose a new password — ${SITE_NAME}`,
  robots: { index: false, follow: true },
}

export default function Layout({ children }: { children: React.ReactNode }) {
  return children
}
