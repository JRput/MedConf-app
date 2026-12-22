// src/app/not-found.tsx
//
// Root 404: poster title on Linen, one plain sentence and two actions (components/status/StatusPage). Home is the primary
// action and the second one goes to the public specialty tiles on the homepage, so a signed-out visitor is never sent
// into a gated page from here. Next marks a 404 response noindex by default.

import type { Metadata } from 'next'
import { StatusPage, NotFoundActions } from '@/components/status/StatusPage'

export const metadata: Metadata = { title: 'Page not found' }

export default function NotFound() {
  return (
    <StatusPage label="Error 404" title="Page not found" actions={<NotFoundActions />}>
      The link may be out of date, or the page has moved. Start from the homepage or browse by specialty.
    </StatusPage>
  )
}
