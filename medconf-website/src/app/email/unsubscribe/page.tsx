// /email/unsubscribe?t=<uuid>&k=<digest|reminders|all>
// Public, signed-out OK. Shows what will be switched off and posts to the API route.
import type { Metadata } from 'next'
import Link from 'next/link'
import { Button } from '@/components/ui/button'
import { KIND_LABEL, parseUnsubscribe } from '@/lib/email/unsubscribe'

export const metadata: Metadata = { title: 'Unsubscribe', robots: { index: false, follow: false } }
export const dynamic = 'force-dynamic'

type Params = Record<string, string | string[] | undefined>
const first = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v)

export default async function UnsubscribePage({ searchParams }: { searchParams: Promise<Params> }) {
  const sp = await searchParams
  const parsed = parseUnsubscribe(first(sp.t), first(sp.k))

  return (
    <div className="mx-auto flex min-h-[60vh] w-full max-w-[480px] items-center px-4 py-12">
      <div className="w-full space-y-4 rounded-2xl border border-border bg-surface p-6 sm:p-7">
        {parsed ? (
          <>
            <p className="chip-bracket">Email settings</p>
            <h1 className="type-poster-sm text-fg-strong">Unsubscribe from {KIND_LABEL[parsed.kind]}?</h1>
            <p className="type-small text-fg-muted">
              You can switch emails back on at any time in{' '}
              <Link href="/settings" className="text-brand-text hover:underline">
                Settings
              </Link>
              .
            </p>
            <form method="POST" action={`/api/email/unsubscribe?t=${encodeURIComponent(parsed.token)}&k=${parsed.kind}`}>
              <Button type="submit" className="w-full sm:w-auto">
                Unsubscribe
              </Button>
            </form>
          </>
        ) : (
          <InvalidLink />
        )}
      </div>
    </div>
  )
}

function InvalidLink() {
  return (
    <>
      <p className="chip-bracket">Email settings</p>
      <h1 className="type-poster-sm text-fg-strong">Link not valid</h1>
      <p className="type-body text-fg-muted">
        This link is no longer valid — manage emails in{' '}
        <Link href="/settings" className="text-brand-text hover:underline">
          Settings
        </Link>
        .
      </p>
    </>
  )
}

