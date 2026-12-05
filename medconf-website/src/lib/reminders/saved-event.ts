// In-page broadcast: a save/unsave finished (database trigger has run). Lets the event page's
// ReminderPanel follow the Save button without a reload. No storage, no network.
export const SAVED_CHANGED_EVENT = 'medconf:saved-changed'
export type SavedChangedDetail = { conferenceId: number; saved: boolean }

export function announceSavedChange(conferenceId: number, saved: boolean): void {
  if (typeof window === 'undefined') return
  window.dispatchEvent(new CustomEvent<SavedChangedDetail>(SAVED_CHANGED_EVENT, { detail: { conferenceId, saved } }))
}

/** Subscribe for one conference; returns the unsubscribe function. */
export function onSavedChange(conferenceId: number, cb: (saved: boolean) => void): () => void {
  if (typeof window === 'undefined') return () => {}
  const handler = (e: Event) => {
    const d = (e as CustomEvent<SavedChangedDetail>).detail
    if (d && d.conferenceId === conferenceId) cb(d.saved)
  }
  window.addEventListener(SAVED_CHANGED_EVENT, handler)
  return () => window.removeEventListener(SAVED_CHANGED_EVENT, handler)
}
