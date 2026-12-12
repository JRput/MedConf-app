// GET /api/calendar/<token>.ics — the subscribable calendar feed (Brief D §2).
//
// The token is a per-user secret (public.calendar_feed_tokens); anyone holding the URL can read that
// user's saved events, so: the URL is never logged or sent to analytics here, the body carries dates,
// names and places only (never a price, user id or email), and an unknown token answers a bare 404.
//
// The rows come from public.calendar_feed_events(p_token) — SECURITY DEFINER, bounded to 500 rows,
// callable by anon — so this route needs only the public anon key.
//
// Empty feed: the function returns zero rows both for an unknown token and for a valid token whose
// owner has no saved, live events, and the two cannot be told apart without a second definer lookup
// (a schema change, out of scope). We answer 404 for both: an old link after "Reset link" must stop
// working visibly, and answering 200 for any well-formed uuid would make every guess look valid.
// Consequence (stated in the Subscribe panel): a link starts working once something is saved.
import { NextResponse } from 'next/server'
import { createSupabaseServerClient } from '@/lib/supabase-server'
import { generateIcsFeed } from '@/lib/ics'
import { SITE_URL } from '@/lib/site'
import { feedRowToEvent, type CalendarFeedRow } from '../feed'

const UUID_FILE = /^([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\.ics$/i

const notFound = () => new NextResponse(null, { status: 404, headers: { 'Cache-Control': 'private, no-store' } })

export async function GET(_request: Request, ctx: { params: Promise<{ file: string }> }) {
  const { file } = await ctx.params
  const match = UUID_FILE.exec(file)
  if (!match) return notFound()

  const supabase = createSupabaseServerClient()
  // POST (the rpc default) so the function may stamp last_used_at.
  const { data, error } = await supabase.rpc('calendar_feed_events', { p_token: match[1].toLowerCase() })
  if (error) {
    // Never echo the database error (or the token) to the caller or the logs.
    return new NextResponse(null, { status: 503, headers: { 'Cache-Control': 'private, no-store', 'Retry-After': '300' } })
  }
  const rows = (data ?? []) as CalendarFeedRow[]
  if (rows.length === 0) return notFound()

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
