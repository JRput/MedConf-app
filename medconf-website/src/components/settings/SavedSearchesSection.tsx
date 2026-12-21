'use client'

// Settings → Saved searches (UX Brief E §3): open, rename, delete. The list view is presentational so it can be
// rendered in tests; SavedSearchesSection loads and writes through lib/saved-searches.ts.

import * as React from 'react'
import Link from 'next/link'
import { ExternalLink, Loader2, Pencil, Trash2 } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { createSupabaseClient } from '@/lib/supabase'
import {
  SAVED_SEARCH_LIMIT,
  SAVED_SEARCH_NAME_MAX,
  deleteSavedSearch,
  describeSavedSearchQuery,
  listSavedSearches,
  renameSavedSearch,
  savedSearchHref,
  type SavedSearch,
} from '@/lib/saved-searches'

export type SavedSearchesStatus = 'loading' | 'ready' | 'error'

function SavedSearchRow({
  item,
  onRename,
  onDelete,
}: {
  item: SavedSearch
  onRename: (id: string, name: string) => Promise<string | null>
  onDelete: (id: string) => Promise<string | null>
}) {
  const [mode, setMode] = React.useState<'view' | 'edit' | 'confirm'>('view')
  const [draft, setDraft] = React.useState(item.name)
  const [busy, setBusy] = React.useState(false)
  const [error, setError] = React.useState<string | null>(null)
  const inputId = React.useId()
  const errorId = React.useId()
  const summary = describeSavedSearchQuery(item.query)

  async function rename() {
    setBusy(true)
    setError(null)
    const err = await onRename(item.id, draft)
    setBusy(false)
    if (err) setError(err)
    else setMode('view')
  }

  async function remove() {
    setBusy(true)
    setError(null)
    const err = await onDelete(item.id)
    setBusy(false)
    if (err) setError(err)
  }

  return (
    <li className="space-y-2 border-b border-border-subtle py-3 first:pt-0 last:border-b-0 last:pb-0" data-testid="saved-search-row">
      {mode === 'edit' ? (
        <form
          className="flex flex-col gap-2 sm:flex-row sm:items-center"
          onSubmit={(e) => {
            e.preventDefault()
            void rename()
          }}
        >
          <label htmlFor={inputId} className="sr-only">
            New name for {item.name}
          </label>
          <Input
            id={inputId}
            value={draft}
            maxLength={SAVED_SEARCH_NAME_MAX}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Escape') {
                setDraft(item.name)
                setMode('view')
              }
            }}
            aria-invalid={!!error || undefined}
            aria-describedby={error ? errorId : undefined}
            autoFocus
            className="sm:flex-1"
          />
          <div className="flex gap-2">
            <Button type="submit" size="sm" disabled={busy || !draft.trim()} className="h-11 sm:h-8">
              {busy && <Loader2 className="animate-spin" aria-hidden />}
              Save
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              className="h-11 sm:h-8"
              onClick={() => {
                setDraft(item.name)
                setError(null)
                setMode('view')
              }}
            >
              Cancel
            </Button>
          </div>
        </form>
      ) : (
        <div className="min-w-0">
          <p className="text-[0.9375rem] font-semibold break-words text-fg-strong">{item.name}</p>
          {summary && summary !== item.name && <p className="type-small break-words text-fg-muted">{summary}</p>}
        </div>
      )}

      {mode !== 'edit' && (
        <div className="flex flex-wrap items-center gap-2">
          <Button asChild variant="outline" size="sm" className="h-11 sm:h-8">
            <Link href={savedSearchHref(item.query)}>
              <ExternalLink aria-hidden />
              Open<span className="sr-only"> {item.name}</span>
            </Link>
          </Button>
          {mode === 'confirm' ? (
            <>
              <Button variant="destructive" size="sm" className="h-11 sm:h-8" disabled={busy} onClick={() => void remove()}>
                {busy && <Loader2 className="animate-spin" aria-hidden />}
                Delete<span className="sr-only"> {item.name}</span>
              </Button>
              <Button variant="ghost" size="sm" className="h-11 sm:h-8" disabled={busy} onClick={() => setMode('view')}>
                Keep it
              </Button>
            </>
          ) : (
            <>
              <Button variant="ghost" size="sm" className="h-11 sm:h-8" onClick={() => setMode('edit')}>
                <Pencil aria-hidden />
                Rename<span className="sr-only"> {item.name}</span>
              </Button>
              <Button variant="ghost" size="sm" className="h-11 sm:h-8" onClick={() => setMode('confirm')}>
                <Trash2 aria-hidden />
                Delete<span className="sr-only"> {item.name}</span>
              </Button>
            </>
          )}
        </div>
      )}
      {error && (
        <p id={errorId} role="alert" className="type-small text-danger-text">
          {error}
        </p>
      )}
    </li>
  )
}

export function SavedSearchesView({
  status,
  items,
  error,
  onRetry,
  onRename,
  onDelete,
}: {
  status: SavedSearchesStatus
  items: SavedSearch[]
  error?: string | null
  onRetry?: () => void
  onRename: (id: string, name: string) => Promise<string | null>
  onDelete: (id: string) => Promise<string | null>
}) {
  return (
    <div className="space-y-3 rounded-lg border border-border bg-surface p-5">
      <p className="type-small text-fg-muted">
        New events that match a saved search appear in your daily alerts (switch alerts on or off under Notifications). You can
        save up to {SAVED_SEARCH_LIMIT}.
      </p>
      {status === 'loading' ? (
        <p className="flex items-center gap-2 type-small text-fg-muted" role="status">
          <Loader2 className="size-4 animate-spin" aria-hidden /> Loading your saved searches…
        </p>
      ) : status === 'error' ? (
        <div className="flex flex-wrap items-center gap-3" role="alert">
          <p className="type-small text-danger-text">{error ?? 'Could not load your saved searches.'}</p>
          {onRetry && (
            <Button variant="outline" size="sm" className="h-11 sm:h-8" onClick={onRetry}>
              Try again
            </Button>
          )}
        </div>
      ) : items.length === 0 ? (
        <p className="type-small text-fg-muted" data-testid="saved-searches-empty">
          You have no saved searches yet. In the{' '}
          <Link href="/conferences" className="font-medium text-brand-text underline-offset-2 hover:underline">
            directory
          </Link>
          , choose your filters and select <span className="font-medium text-fg">Save this search</span>.
        </p>
      ) : (
        <>
          <ul className="space-y-0">
            {items.map((item) => (
              <SavedSearchRow key={item.id} item={item} onRename={onRename} onDelete={onDelete} />
            ))}
          </ul>
          <p className="type-caption text-fg-subtle">
            {items.length} of {SAVED_SEARCH_LIMIT} saved
          </p>
        </>
      )}
    </div>
  )
}

export function SavedSearchesSection({ userId }: { userId: string }) {
  const supabase = React.useMemo(() => createSupabaseClient(), [])
  const [status, setStatus] = React.useState<SavedSearchesStatus>('loading')
  const [items, setItems] = React.useState<SavedSearch[]>([])
  const [error, setError] = React.useState<string | null>(null)
  const [attempt, setAttempt] = React.useState(0)

  React.useEffect(() => {
    let live = true
    void listSavedSearches(supabase, userId).then((r) => {
      if (!live) return
      if (r.error !== null) {
        setError(r.error)
        setStatus('error')
      } else {
        setItems(r.data)
        setStatus('ready')
      }
    })
    return () => {
      live = false
    }
  }, [supabase, userId, attempt])

  return (
    <SavedSearchesView
      status={status}
      items={items}
      error={error}
      onRetry={() => {
        setStatus('loading')
        setAttempt((n) => n + 1)
      }}
      onRename={async (id, name) => {
        const r = await renameSavedSearch(supabase, userId, id, name)
        if (r.error !== null) return r.error
        setItems((prev) => prev.map((s) => (s.id === id ? { ...s, name: name.trim().replace(/\s+/g, ' ') } : s)))
        toast.success('Search renamed')
        return null
      }}
      onDelete={async (id) => {
        const r = await deleteSavedSearch(supabase, userId, id)
        if (r.error !== null) return r.error
        setItems((prev) => prev.filter((s) => s.id !== id))
        toast.success('Search deleted')
        return null
      }}
    />
  )
}
