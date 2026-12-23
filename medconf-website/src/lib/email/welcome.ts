// The one-off welcome email (owner request, 23 Dec 2026). Server only; sent from /auth/callback, so every sign-up route
// (email link, Google, LinkedIn) reaches it.
//
// Switch: it sends only when RESEND_API_KEY is set on the server (Vercel, Production). WELCOME_EMAIL=off stops it.
//
// Once per person, without a database table: Resend refuses a repeated Idempotency-Key for 24 hours, and `isNewUser` lets a
// Google / LinkedIn / code sign-in through only while the account is younger than 23 hours. A sign-up confirmation link works once.
import type { User } from '@supabase/supabase-js'
import { providerFullName } from '@/lib/auth/oauth'
import { firstNameOf } from '@/lib/profile/greeting'
import { CONTACT_EMAIL, SITE_NAME, SITE_URL } from '@/lib/site'

const RESEND_URL = 'https://api.resend.com/emails'
const SENDER = `${SITE_NAME} <updates@mail.medi-con.co.uk>`
const NEW_ACCOUNT_MS = 23 * 60 * 60 * 1000
const TIMEOUT_MS = 8000

/** `linkType` is the email link's type, or null for a `code` sign-in (Google, LinkedIn). */
export function isNewUser(user: Pick<User, 'created_at'>, linkType: string | null, now: number = Date.now()): boolean {
  if (linkType === 'signup' || linkType === 'email' || linkType === 'invite') return true
  if (linkType !== null) return false
  const age = now - Date.parse(user.created_at)
  return age < NEW_ACCOUNT_MS // false for an unreadable date (NaN)
}

const escapeHtml = (s: string) =>
  s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')

const STEPS: readonly { title: string; body: string; path: string }[] = [
  { title: 'Find events', body: 'Search conferences, courses and CPD by specialty, place, date or price.', path: '/conferences' },
  { title: 'Save the ones you like', body: 'We set reminders on the site for abstract deadlines, early-bird prices and start dates.', path: '/saved' },
  { title: 'Keep your CPD log', body: 'Record what you attended and download it for your appraisal.', path: '/cpd' },
]

const FONT = "font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif;"

export function buildWelcomeEmail(fullName: string): { subject: string; html: string; text: string } {
  const first = firstNameOf(fullName)
  const subject = `Welcome to ${SITE_NAME}`
  const hello = first ? `Hi ${first},` : 'Hi,'
  const intro = `Your ${SITE_NAME} account is ready. Here's what you can do with it:`
  const help = `Questions or a missing event? Just reply to this email.`
  const why = `You're getting this one-off email because you created a ${SITE_NAME} account. If that wasn't you, reply and tell us.`

  const p = (text: string, size = 16, color = '#1f1d19', cls = 'mc-txt', margin = '0 0 16px') =>
    `<p class="${cls}" style="margin:${margin};${FONT}font-size:${size}px;line-height:1.6;color:${color};">${text}</p>`
  const steps = STEPS.map(
    (s) =>
      `<tr><td style="padding:0 0 16px;"><a class="mc-link" href="${SITE_URL}${s.path}" style="${FONT}font-size:16px;line-height:1.5;font-weight:600;color:#0c5e58;">${s.title}</a>${p(s.body, 15, '#5f5a50', 'mc-muted', '2px 0 0')}</td></tr>`
  ).join('')

  const html = `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="color-scheme" content="light dark">
<meta name="supported-color-schemes" content="light dark">
<title>${subject}</title>
<style>
@media (prefers-color-scheme: dark) {
  .mc-body { background-color:#131211 !important; }
  .mc-card { background-color:#201e1b !important; border-color:#38352f !important; }
  .mc-txt { color:#efece5 !important; }
  .mc-muted { color:#a8a294 !important; }
  .mc-link { color:#67bdb2 !important; }
}
</style>
</head>
<body class="mc-body" style="margin:0;padding:0;background-color:#F6F1E7;">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" class="mc-body" style="background-color:#F6F1E7;">
<tr><td align="center" style="padding:32px 16px;">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" class="mc-card" style="max-width:560px;background-color:#ffffff;border:1px solid #e5e1d8;border-radius:8px;">
<tr><td style="padding:32px;">
<p class="mc-link" style="margin:0 0 24px;${FONT}font-size:18px;font-weight:700;color:#0f766e;">${SITE_NAME}</p>
<h1 class="mc-txt" style="margin:0 0 16px;${FONT}font-size:22px;line-height:1.3;font-weight:700;color:#121110;">${subject}</h1>
${p(escapeHtml(hello))}
${p(intro)}
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">${steps}</table>
<table role="presentation" cellspacing="0" cellpadding="0" border="0" style="margin:8px 0 24px;"><tr><td bgcolor="#0f766e" style="background-color:#0f766e;border-radius:6px;"><a href="${SITE_URL}/conferences" style="display:inline-block;padding:12px 24px;${FONT}font-size:16px;font-weight:600;line-height:1.2;color:#ffffff;text-decoration:none;border-radius:6px;">Browse events</a></td></tr></table>
${p(help, 16, '#1f1d19', 'mc-txt', '0')}
</td></tr>
</table>
<p class="mc-muted" style="margin:16px auto 0;max-width:560px;${FONT}font-size:12px;line-height:1.5;color:#6a6458;text-align:center;">${why} <a class="mc-link" href="${SITE_URL}/privacy" style="color:#0c5e58;">Privacy</a></p>
</td></tr>
</table>
</body>
</html>`

  const text = [
    hello,
    intro,
    ...STEPS.map((s) => `${s.title}\n${s.body}\n${SITE_URL}${s.path}`),
    help,
    `--\n${why}\n${SITE_URL}/privacy`,
  ].join('\n\n')
  return { subject, html, text }
}

/** Never throws and never logs an address: a failed welcome email must not affect the sign-in. */
export async function sendWelcomeEmail(user: Pick<User, 'id' | 'email' | 'user_metadata'>): Promise<void> {
  const key = process.env.RESEND_API_KEY?.trim()
  if (!key || process.env.WELCOME_EMAIL?.trim().toLowerCase() === 'off' || !user.email) return
  const request = {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${key}`,
      'Content-Type': 'application/json',
      'Idempotency-Key': `welcome-${user.id}`,
    },
    body: JSON.stringify({
      from: SENDER,
      to: [user.email],
      reply_to: CONTACT_EMAIL,
      ...buildWelcomeEmail(providerFullName(user.user_metadata)),
    }),
  }
  // One retry for a network error, rate limit or Resend outage; the key keeps a retry from sending twice.
  for (let attempt = 1; attempt <= 2; attempt++) {
    let problem: string
    try {
      const res = await fetch(RESEND_URL, { ...request, signal: AbortSignal.timeout(TIMEOUT_MS) })
      if (res.ok || res.status === 409) return // 409: this person's welcome email was already sent
      problem = `http ${res.status}`
      if (res.status !== 429 && res.status < 500) attempt = 2
    } catch (e) {
      problem = e instanceof Error ? e.name : 'network'
    }
    if (attempt === 2) console.error('[welcome-email] not sent:', problem)
  }
}
