// Server-safe visibility rules for the "I attended" control (no 'use client'): the event page is a SERVER component and
// may only call plain functions from modules like this one. Calling a function exported from a 'use client' module on the
// server throws at render time ("Attempted to call showAttendControl() from the server …", production 2026-12-13).

import { canLogAttendance } from '@/lib/cpd/from-event'

/** The page renders the button only for a signed-in visitor once the event has started (D3). */
export function showAttendButton(conf: { start_date: string | null; is_on_demand?: boolean }, today: string, signedIn: boolean): boolean {
  return signedIn && canLogAttendance(conf, today)
}

/**
 * Whether the event page renders the attend control at all. A course hub stores start_date = its NEXT session, so a
 * course is offered the control whenever the visitor is signed in (the control itself then looks for past sessions
 * and renders nothing when there are none and the course has not started).
 */
export function showAttendControl(conf: { start_date: string | null; is_on_demand?: boolean; event_type?: string | null }, today: string, signedIn: boolean): boolean {
  return signedIn && (canLogAttendance(conf, today) || (conf.event_type === 'course' && !conf.is_on_demand))
}
