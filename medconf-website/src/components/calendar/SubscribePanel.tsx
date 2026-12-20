'use client'

import { useCallback, useState } from 'react'
import { CalendarSync, Check, ChevronDown, Copy, ExternalLink, RotateCcw } from 'lucide-react'
import { toast } from 'sonner'
import { createSupabaseClient } from '@/lib/supabase'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'

/** The https feed URL for a token, on this site's own origin. The URL is a secret: it is never logged or sent to analytics. */
export function feedUrlFor(origin: string, token: string): string {
  return `${origin}/api/calendar/${token}.ics`
}

export function webcalUrlFor(httpsUrl: string): string {
  return httpsUrl.replace(/^https?:\/\//i, 'webcal://')
}

type State =
  | { kind: 'closed' }
  | { kind: 'loading' }
  | { kind: 'error' }
  | { kind: 'ready'; url: string }

/**
 * "Subscribe" on /calendar: a private link that keeps an external calendar in step with the saved list.
 * The token is created on first open (calendar_feed_token), so a user who never opens this never gets one.
 */
export function SubscribePanel() {
  const [state, setState] = useState<State>({ kind: 'closed' })
  const [open, setOpen] = useState(false)
  const [copied, setCopied] = useState(false)
  const [confirmReset, setConfirmReset] = useState(false)
  const [resetting, setResetting] = useState(false)

  const load = useCallback(async (fn: 'calendar_feed_token' | 'reset_calendar_feed_token'): Promise<boolean> => {
    const { data, error } = await createSupabaseClient().rpc(fn)
    if (error || typeof data !== 'string') return false
    setState({ kind: 'ready', url: feedUrlFor(window.location.origin, data) })
    return true
  }, [])

  const toggle = useCallback(async () => {
    const next = !open
    setOpen(next)
    if (next && state.kind !== 'ready' && state.kind !== 'loading') {
      setState({ kind: 'loading' })
      if (!(await load('calendar_feed_token'))) setState({ kind: 'error' })
    }
  }, [open, state.kind, load])

  const copy = useCallback(async () => {
    if (state.kind !== 'ready') return
    try {
      await navigator.clipboard.writeText(state.url)
      setCopied(true)
      toast.success('Calendar link copied')
      setTimeout(() => setCopied(false), 2000)
    } catch {
      toast.error('Could not copy. Select the link and copy it by hand.')
    }
  }, [state])

  const reset = useCallback(async () => {
    setResetting(true)
    const ok = await load('reset_calendar_feed_token')
    setResetting(false)
    setConfirmReset(false)
    if (ok) toast.success('New link created', { description: 'The old link has stopped working.' })
    else toast.error('Could not reset the link. Try again.')
  }, [load])

  const url = state.kind === 'ready' ? state.url : ''

  return (
    <section aria-labelledby="subscribe-heading" className="mt-6 rounded-lg border border-border bg-surface">
      <h2 id="subscribe-heading" className="m-0">
        <button
          type="button"
          onClick={toggle}
          aria-expanded={open}
          aria-controls="subscribe-body"
          className="flex min-h-11 w-full items-center gap-2 rounded-lg px-4 py-3 text-left type-body font-medium text-fg-strong outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <CalendarSync className="size-4 text-brand-text" aria-hidden />
          <span className="flex-1">Subscribe in your calendar app</span>
          <ChevronDown className={`size-4 text-fg-subtle transition-transform duration-150 ease-(--ease-out) ${open ? 'rotate-180' : ''}`} aria-hidden />
        </button>
      </h2>

      {open && (
        <div id="subscribe-body" className="animate-in space-y-4 border-t border-border px-4 py-4 duration-200 ease-(--ease-out) fade-in-0 slide-in-from-top-1 motion-reduce:slide-in-from-top-0">
          <p className="type-small text-fg-muted">
            A private link that keeps Google Calendar, Outlook or Apple Calendar up to date with your saved events,
            abstract deadlines and early-bird end dates. Saved events that have already happened stay in the calendar for 12 months, then drop off. Prices are never included.
          </p>

          {state.kind === 'loading' && (
            <p role="status" className="type-small text-fg-muted">
              Getting your link…
            </p>
          )}

          {state.kind === 'error' && (
            <div role="alert" className="flex flex-wrap items-center gap-3 type-small text-danger">
              <span>We could not get your calendar link.</span>
              <Button
                size="sm"
                variant="outline"
                onClick={async () => {
                  setState({ kind: 'loading' })
                  if (!(await load('calendar_feed_token'))) setState({ kind: 'error' })
                }}
              >
                Try again
              </Button>
            </div>
          )}

          {state.kind === 'ready' && (
            <>
              <div>
                <label htmlFor="calendar-feed-url" className="type-small font-medium text-fg-strong">
                  Your calendar link
                </label>
                <div className="mt-1.5 flex flex-col gap-2 sm:flex-row">
                  <input
                    id="calendar-feed-url"
                    readOnly
                    value={url}
                    onFocus={(e) => e.currentTarget.select()}
                    className="h-11 min-w-0 flex-1 rounded-md border border-border bg-surface-sunken px-3 font-mono text-xs text-fg outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  />
                  <Button type="button" onClick={copy} className="press h-11 w-32 sm:h-9">
                    {/* Swaps to "Copied" with a check icon for 2 s: the label fades in with a small scale (state change, rare). The toast announces it, so the button is not a live region. */}
                    <span key={copied ? 'copied' : 'copy'} className="inline-flex animate-in items-center gap-2 duration-150 ease-(--ease-out) fade-in-0 zoom-in-95">
                      {copied ? <Check aria-hidden /> : <Copy aria-hidden />}
                      {copied ? 'Copied' : 'Copy link'}
                    </span>
                  </Button>
                </div>
                <p className="mt-1.5 type-small text-fg-muted">
                  Anyone with this link can see your saved events. Do not share it. Events you save later are added
                  automatically.
                </p>
                <a
                  href={webcalUrlFor(url)}
                  className="mt-2 inline-flex min-h-11 items-center gap-1.5 type-small font-medium text-brand-text hover-fine:hover:underline sm:min-h-0"
                >
                  <ExternalLink className="size-4" aria-hidden />
                  Open in your calendar app (webcal)
                </a>
              </div>

              <ul className="space-y-2 type-small text-fg-muted">
                <li>
                  <strong className="font-medium text-fg-strong">Google Calendar:</strong> Other calendars, then From URL,
                  and paste the link. Updates can take up to a day in Google Calendar.
                </li>
                <li>
                  <strong className="font-medium text-fg-strong">Outlook:</strong> Add calendar, then Subscribe from web,
                  and paste the link.
                </li>
                <li>
                  <strong className="font-medium text-fg-strong">Apple Calendar:</strong> File, then New Calendar
                  Subscription, and paste the link (or use the webcal link above).
                </li>
              </ul>

              <Button type="button" variant="outline" size="sm" onClick={() => setConfirmReset(true)}>
                <RotateCcw aria-hidden />
                Reset link
              </Button>
            </>
          )}
        </div>
      )}

      <Dialog open={confirmReset} onOpenChange={(o) => !resetting && setConfirmReset(o)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Reset your calendar link?</DialogTitle>
            <DialogDescription>
              A new link is created and the old one stops working at once. Any calendar already subscribed to the old link
              will stop updating until you subscribe again with the new one.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setConfirmReset(false)} disabled={resetting}>
              Keep current link
            </Button>
            <Button variant="destructive" onClick={reset} disabled={resetting}>
              {resetting ? 'Resetting…' : 'Reset link'}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </section>
  )
}
