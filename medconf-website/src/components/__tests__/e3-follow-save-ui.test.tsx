// UX Brief E §3 UI: Follow button states, the save-search form, the Settings lists (loading / empty / error / list).
import { describe, it, expect } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { FollowButtonView } from '@/components/societies/FollowButton'
import { SaveSearchForm } from '@/components/directory/SaveSearchButton'
import { SavedSearchesView } from '@/components/settings/SavedSearchesSection'
import { FollowedSocietiesView } from '@/components/settings/FollowedSocietiesSection'
import { SAVED_SEARCH_LIMIT_MESSAGE } from '@/lib/saved-searches'

const noop = async () => null

describe('FollowButtonView', () => {
  it('signed out: a sign-in link that comes back to the page', () => {
    const html = renderToStaticMarkup(<FollowButtonView state="signed_out" name="European Society for Medical Oncology" signInHref="/auth/login?next=%2Fsocieties%2FESMO" />)
    expect(html).toContain('href="/auth/login?next=%2Fsocieties%2FESMO"')
    expect(html).toContain('aria-label="Sign in to follow European Society for Medical Oncology"')
    expect(html).not.toContain('<button')
  })
  it('signed in: a toggle with aria-pressed, labelled with the society', () => {
    const off = renderToStaticMarkup(<FollowButtonView state="not_following" name="RCP" />)
    expect(off).toContain('aria-pressed="false"')
    expect(off).toContain('>Follow<')
    expect(off).toContain('aria-label="Follow RCP"')
    const on = renderToStaticMarkup(<FollowButtonView state="following" name="RCP" />)
    expect(on).toContain('aria-pressed="true"')
    expect(on).toContain('>Following<')
  })
  it('while the session loads it is disabled (no layout jump, no wrong state); errors offer a retry', () => {
    const pending = renderToStaticMarkup(<FollowButtonView state="pending" name="RCP" />)
    expect(pending).toContain('disabled=""')
    expect(pending).not.toContain('aria-pressed')
    const err = renderToStaticMarkup(<FollowButtonView state="error" name="RCP" />)
    expect(err).toContain('data-testid="follow-retry"')
    expect(err).toContain('Retry')
  })
  it('focus ring and a 44px touch target on every state', () => {
    for (const state of ['signed_out', 'following', 'not_following', 'error'] as const) {
      const html = renderToStaticMarkup(<FollowButtonView state={state} name="RCP" signInHref="/auth/login" />)
      expect(html).toContain('focus-visible:ring-2')
      expect(html).toContain('after:h-11')
    }
  })
})

describe('SaveSearchForm', () => {
  it('prefills the suggested name, caps it at 80 and explains alerts + the limit', () => {
    const html = renderToStaticMarkup(<SaveSearchForm initialName="Oncology · ESMO" saving={false} error={null} onSave={() => {}} onCancel={() => {}} />)
    expect(html).toContain('value="Oncology · ESMO"')
    expect(html).toContain('maxLength="80"')
    expect(html).toContain('You can save up to 10 searches')
    expect(html).toContain('Name this search')
  })
  it('shows the limit message with a way to manage saved searches', () => {
    const html = renderToStaticMarkup(<SaveSearchForm initialName="x" saving={false} error={SAVED_SEARCH_LIMIT_MESSAGE} onSave={() => {}} onCancel={() => {}} />)
    expect(html).toContain('role="alert"')
    expect(html).toContain('You can save up to 10 searches — delete one to save another.')
    expect(html).toContain('href="/settings#saved-searches"')
  })
})

describe('SavedSearchesView', () => {
  const item = { id: 's1', name: 'Lung meetings', query: 'specialty=respiratory-medicine&scope=uk', created_at: '2026-12-14T00:00:00Z', last_alerted_at: null }
  it('loading, error and empty states', () => {
    expect(renderToStaticMarkup(<SavedSearchesView status="loading" items={[]} onRename={noop} onDelete={noop} />)).toContain('Loading your saved searches')
    const err = renderToStaticMarkup(<SavedSearchesView status="error" items={[]} error="Could not load." onRetry={() => {}} onRename={noop} onDelete={noop} />)
    expect(err).toContain('role="alert"')
    expect(err).toContain('Try again')
    const empty = renderToStaticMarkup(<SavedSearchesView status="ready" items={[]} onRename={noop} onDelete={noop} />)
    expect(empty).toContain('data-testid="saved-searches-empty"')
    expect(empty).toContain('href="/conferences"')
  })
  it('lists each search with Open (to the directory), Rename and Delete, and the count out of 10', () => {
    const html = renderToStaticMarkup(<SavedSearchesView status="ready" items={[item]} onRename={noop} onDelete={noop} />)
    expect(html).toContain('Lung meetings')
    expect(html).toContain('href="/conferences?specialty=respiratory-medicine&amp;scope=uk"')
    expect(html).toContain('Rename')
    expect(html).toContain('Delete')
    expect(html).toContain('1 of 10 saved')
  })
})

describe('FollowedSocietiesView', () => {
  it('empty state points to the societies list; the list links each public society page', () => {
    const empty = renderToStaticMarkup(<FollowedSocietiesView status="ready" codes={[]} />)
    expect(empty).toContain('href="/societies"')
    const list = renderToStaticMarkup(<FollowedSocietiesView status="ready" codes={['ESMO', 'Resus Council UK']} />)
    expect(list).toContain('href="/societies/ESMO"')
    expect(list).toContain('href="/societies/Resus%20Council%20UK"')
  })
  it('loading and error states', () => {
    expect(renderToStaticMarkup(<FollowedSocietiesView status="loading" codes={[]} />)).toContain('Loading the societies you follow')
    expect(renderToStaticMarkup(<FollowedSocietiesView status="error" codes={[]} onRetry={() => {}} />)).toContain('Try again')
  })
})
