// GET /api/calendar/<token>.ics — the subscribable calendar feed (Brief D §2).
//
// The token is a per-user secret (public.calendar_feed_tokens); anyone holding the URL can read that
// user's saved events, so: the URL is never logged or sent to analytics here, the body carries dates,
// names and places only (never a price, user id or email), and an unknown token answers a bare 404.
//
// Saved events stay in the feed for 12 months after they end (migration 20261213000004), then drop off.
//
// Saved events stay in the feed for 12 months after they end (migration 20261213000004), then drop off.
//
// The rows come from public.calendar_feed_events(p_token) — SECURITY DEFINER, bounded to 500 rows,
// callable by anon — so this route needs only the public anon key.
//
// Empty feed (D-FX1 M1): the function returns zero rows both for an unknown token and for a valid token
// whose owner has no saved events in the 12-month window (live, or ended within 12 months). Only then the route asks public.calendar_feed_token_exists
// (SECURITY DEFINER, boolean only, anon EXECUTE; migration 20261213000001): a valid token answers 200
// with an empty, valid VCALENDAR (calendar apps accept the subscription and fill it later), an unknown
// or reset token answers a bare 404, and a failed lookup answers 503 — never a 200 for a guess.
import { NextResponse } from 'next/server'
import { createSupabaseServerClient } from '@/lib/supabase-server'
import { generateIcsFeed } from '@/lib/ics'
import { SITE_URL } from '@/lib/site'
import { feedRowToEvent, type CalendarFeedRow } from '../feed'

const UUID_FILE = /^([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\.ics$/i

const notFound = () => new NextResponse(null, { status: 404, headers: { 'Cache-Control': 'private, no-store' } })
const unavailable = () =>
  new NextResponse(null, { status: 503, headers: { 'Cache-Control': 'private, no-store', 'Retry-After': '300' } })

export async function GET(_request: Request, ctx: { params: Promise<{ file: string }> }) {
  const { file } = await ctx.params
  const match = UUID_FILE.exec(file)
  if (!match) return notFound()

  const supabase = createSupabaseServerClient()
  // POST (the rpc default) so the function may stamp last_used_at.
  const { data, error } = await supabase.rpc('calendar_feed_events', { p_token: match[1].toLowerCase() })
  // Never echo the database error (or the token) to the caller or the logs.
  if (error) return unavailable()
  const rows = (data ?? []) as CalendarFeedRow[]
  if (rows.length === 0) {
    const exists = await supabase.rpc('calendar_feed_token_exists', { p_token: match[1].toLowerCase() })
    if (exists.error) return unavailable()
    if (exists.data !== true) return notFound()
  }

  const body = generateIcsFeed(rows.map(feedRowToEvent), 'MedConf — saved events', { siteUrl: SITE_URL })
  return new NextResponse(body + '\r\n', {
    status: 200,
    headers: {
      'Content-Type': 'text/calendar; charset=utf-8',
      'Cache-Control': 'private, max-age=3600',
      'Content-Disposition': 'inline; filename="medconf.ics"',
    },
  })
}
