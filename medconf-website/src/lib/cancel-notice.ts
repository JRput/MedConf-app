// src/lib/cancel-notice.ts
//
// Cancellation notices (D3-T2, owner 2026-12-13): "a notice banner never archives. The event stays live, is
// flagged, and is listed in the nightly report for the owner. While flagged, its event page shows 'This event may
// have been cancelled — check the organiser's site' (and the directory card a small 'May be cancelled' tag)."
//
// Data: conferences.cancel_notice (text, NULL = no notice; written only by the scraper), exposed to lists as the
// boolean directory_events.may_be_cancelled and to the anonymous teaser as event_preview().may_be_cancelled
// (migration 20261213000006). Every reader tolerates the column being absent (undefined → no notice), so the
// website can deploy before or after the migration.
//
// Plain module (no 'use client'): safe to import from server components.

export const CANCEL_NOTICE_LEAD = 'This event may have been cancelled'
export const CANCEL_NOTICE_ACTION = "check the organiser's site"
/** The full sentence, as the owner worded it. */
export const CANCEL_NOTICE_TEXT = `${CANCEL_NOTICE_LEAD} — ${CANCEL_NOTICE_ACTION}`
export const MAY_BE_CANCELLED_TAG = 'May be cancelled'

/** True when a conferences.cancel_notice value is a real notice (non-blank string). undefined / null / '' → false. */
export function hasCancelNotice(value: unknown): boolean {
  return typeof value === 'string' && value.trim().length > 0
}

/** The organiser's own page for the notice link (organiser URL first, then booking URL); http(s) only, else null. */
export function cancelNoticeHref(c: { organiser_url?: string | null; booking_url?: string | null }): string | null {
  for (const raw of [c.organiser_url, c.booking_url]) {
    const v = typeof raw === 'string' ? raw.trim() : ''
    if (/^https?:\/\/[^\s]+$/i.test(v)) return v
  }
  return null
}
