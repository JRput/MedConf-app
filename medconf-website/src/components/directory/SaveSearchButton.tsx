'use client'

// "Save this search" in the directory (UX Brief E §3). Stores the directory's normalised URL params
// (lib/saved-searches.ts) in public.saved_searches; matching new events join the daily in-app alert.
// With no filter or search active the button stays focusable but only explains what to do first.

import * as React from 'react'
import Link from 'next/link'
import { BookmarkPlus, Loader2 } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { createSupabaseClient } from '@/lib/supabase'
import { useAuth } from '@/hooks/useAuth'
import type { DirectoryFilters } from '@/lib/directory-query'
import {
  SAVED_SEARCH_DUPLICATE_MESSAGE,
  SAVED_SEARCH_EMPTY_HINT,
  SAVED_SEARCH_LIMIT,
  SAVED_SEARCH_LIMIT_MESSAGE,
  SAVED_SEARCH_NAME_MAX,
  createSavedSearch,
  defaultSavedSearchName,
  hasSavableFilters,
} from '@/lib/saved-searches'

export function SaveSearchForm({
  initialName,
  saving,
  error,
  onSave,
  onCancel,
}: {
  initialName: string
  saving: boolean
  error: string | null
  onSave: (name: string) => void
  onCancel: () => void
}) {
  const [name, setName] = React.useState(initialName)
  const errorId = React.useId()
  const inputId = React.useId()
  return (
    <form
      className="space-y-3"
      onSubmit={(e) => {
        e.preventDefault()
        onSave(name)
      }}
    >
      <div className="space-y-1.5">
        <label htmlFor={inputId} className="text-[0.875rem] font-medium text-fg-strong">
          Name this search
        </label>
        <Input
          id={inputId}
          value={name}
          maxLength={SAVED_SEARCH_NAME_MAX}
          onChange={(e) => setName(e.target.value)}
          aria-invalid={!!error || undefined}
          aria-describedby={error ? errorId : undefined}
          autoFocus
        />
        <p className="type-caption text-fg-subtle">
          New events that match appear in your daily alerts. You can save up to {SAVED_SEARCH_LIMIT} searches.
        </p>
      </div>
      {error && (
        <p id={errorId} role="alert" className="type-small text-danger-text">
          {error}
          {(error === SAVED_SEARCH_LIMIT_MESSAGE || error === SAVED_SEARCH_DUPLICATE_MESSAGE) && (
            <>
              {' '}
              <Link href="/settings#saved-searches" className="font-medium underline underline-offset-2">
                Manage saved searches
              </Link>
            </>
          )}
        </p>
      )}
      <div className="flex justify-end gap-2">
        <Button type="button" variant="ghost" size="sm" onClick={onCancel}>
          Cancel
        </Button>
        <Button type="submit" size="sm" disabled={saving || !name.trim()} aria-busy={saving || undefined}>
          {saving && <Loader2 className="animate-spin" aria-hidden />}
          {saving ? 'Saving…' : 'Save search'}
        </Button>
      </div>
    </form>
  )
}

export function SaveSearchButton({ filters }: { filters: DirectoryFilters }) {
  const { user } = useAuth()
  const supabase = React.useMemo(() => createSupabaseClient(), [])
  const [open, setOpen] = React.useState(false)
  const [saving, setSaving] = React.useState(false)
  const [error, setError] = React.useState<string | null>(null)
  const savable = hasSavableFilters(filters)
  const suggested = React.useMemo(() => defaultSavedSearchName(filters), [filters])

  async function save(name: string) {
    if (!user || saving) return
    setSaving(true)
    setError(null)
    const r = await createSavedSearch(supabase, user.id, name, filters)
    setSaving(false)
    if (r.error !== null) {
      setError(r.error)
      return
    }
    setOpen(false)
    toast.success('Search saved', { description: 'New matching events will appear in your daily alerts. Manage it in Settings.' })
  }

  return (
    <Popover
      open={open}
      onOpenChange={(next) => {
        setOpen(next)
        if (next) setError(null)
      }}
    >
      <PopoverTrigger asChild>
        <Button
          variant="outline"
          size="sm"
          className={savable ? 'h-11 sm:h-8' : 'h-11 text-fg-subtle sm:h-8'}
          aria-disabled={!savable || !user || undefined}
          data-testid="save-search"
        >
          <BookmarkPlus aria-hidden />
          Save this search
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-[min(20rem,calc(100vw-2rem))]">
        {!savable ? (
          <p className="type-small text-fg-muted" role="status">
            {SAVED_SEARCH_EMPTY_HINT}
          </p>
        ) : !user ? (
          <p className="type-small text-fg-muted" role="status">
            Sign in to save searches.
          </p>
        ) : (
          // key: a fresh form (and suggested name) each time the filters change
          <SaveSearchForm key={suggested} initialName={suggested} saving={saving} error={error} onSave={save} onCancel={() => setOpen(false)} />
        )}
      </PopoverContent>
    </Popover>
  )
}
