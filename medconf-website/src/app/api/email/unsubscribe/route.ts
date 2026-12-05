// POST /api/email/unsubscribe?t=<uuid>&k=<digest|reminders|all>
//
// The target of the unsubscribe page's button AND the one-click POST named in
// the List-Unsubscribe header. Works signed out. Calls the SECURITY DEFINER
// RPC `email_unsubscribe` with the public anon key: no cookies, no service key.
// GET never unsubscribes (link scanners fetch GET): it redirects to the page.
import { NextResponse } from 'next/server'
import { createClient } from '@supabase/supabase-js'
import { callUnsubscribe, isOneClickBody, parseUnsubscribe } from '@/lib/email/unsubscribe'

const NO_STORE = { 'Cache-Control': 'no-store' }

export async function POST(request: Request) {
  const url = new URL(request.url)
  const parsed = parseUnsubscribe(url.searchParams.get('t'), url.searchParams.get('k'))
  let body = ''
  try {
    body = await request.text()
  } catch {
    body = ''
  }
  const oneClick = isOneClickBody(body)

  let ok = false
  if (parsed) {
    const client = createClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!, {
      auth: { persistSession: false, autoRefreshToken: false },
    })
    ok = await callUnsubscribe(client, parsed.token, parsed.kind)
  }

  if (oneClick) return new NextResponse(null, { status: ok ? 200 : 400, headers: NO_STORE })

  const dest = new URL('/email/unsubscribe/done', url.origin)
  if (ok && parsed) dest.searchParams.set('k', parsed.kind)
  else dest.searchParams.set('r', 'invalid')
  return NextResponse.redirect(dest, { status: 303, headers: NO_STORE })
}

export async function GET(request: Request) {
  const url = new URL(request.url)
  const dest = new URL('/email/unsubscribe', url.origin)
  for (const key of ['t', 'k']) {
    const v = url.searchParams.get(key)
    if (v) dest.searchParams.set(key, v)
  }
  return NextResponse.redirect(dest, { status: 303, headers: NO_STORE })
}
