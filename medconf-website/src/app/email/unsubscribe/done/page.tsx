// Confirmation after the unsubscribe POST. Neutral for any failure (no enumeration).
import type { Metadata } from 'next'
import Link from 'next/link'
import { KIND_LABEL, isKind } from '@/lib/email/unsubscribe'

export const metadata: Metadata = { title: 'Unsubscribed', robots: { index: false, follow: false } }
export const dynamic = 'force-dynamic'

type Params = Record<string, string | string[] | undefined>
const first = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v)

export default async function UnsubscribeDonePage({ searchParams }: { searchParams: Promise<Params> }) {
  const sp = await searchParams
  const k = first(sp.k)
  const kind = isKind(k) && first(sp.r) !== 'invalid' ? k : null

  return (
    <div className="mx-auto flex min-h-[60vh] w-full max-w-[480px] items-center px-4 py-12">
      <div className="w-full space-y-3 rounded-2xl border border-border bg-surface p-6 sm:p-7">
        {kind ? (
          <>
            <p className="chip-bracket">Email settings</p>
            <h1 className="type-poster-sm text-fg-strong">You&apos;re unsubscribed</h1>
            <p className="type-body text-fg-muted">
              You won&apos;t get {KIND_LABEL[kind]} any more. You can change this any time in{' '}
              <Link href="/settings" className="text-brand-text hover:underline">
                Settings
              </Link>
              .
            </p>
          </>
        ) : (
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
        )}
      </div>
    </div>
  )
}
