import { StatusPage, NotFoundActions } from '@/components/status/StatusPage'

// Same look as the root 404 (src/app/not-found.tsx). Home first: a signed-out visitor cannot open the directory.
export default function NotFound() {
  return (
    <StatusPage label="Error 404" title="Event not found" actions={<NotFoundActions />}>
      This event may have been removed or archived, or the link is incorrect. Start from the homepage or browse by
      specialty.
    </StatusPage>
  )
}
