'use client'

// src/app/error.tsx
//
// Error boundary for every route below the root layout (header and footer stay). The visitor never sees error.message
// or a stack: the error goes to the console only.

import { useEffect } from 'react'
import Link from 'next/link'
import { Button } from '@/components/ui/button'
import { StatusPage } from '@/components/status/StatusPage'

export default function ErrorPage({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  useEffect(() => {
    console.error(error)
  }, [error])

  return (
    <StatusPage
      label="Error"
      title="Something went wrong"
      actions={
        <>
          <Button size="lg" onClick={reset}>
            Try again
          </Button>
          <Button asChild size="lg" variant="outline">
            <Link href="/">Home</Link>
          </Button>
        </>
      }
    >
      The page could not be loaded. Try again, and if it keeps happening, come back in a few minutes.
    </StatusPage>
  )
}
