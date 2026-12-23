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
  { title: 'Find something you\'d love to go to', body: 'Search conferences, courses and CPD by specialty, place, date or price.', path: '/conferences' },
  { title: 'Save it, and let us keep watch', body: 'We\'ll remind you on the site before abstract deadlines, early-bird prices and start dates.', path: '/saved' },
  { title: 'Keep your CPD in one place', body: 'Log what you\'ve attended, then download it when your appraisal comes round.', path: '/cpd' },
]

// The live site's Linen theme (globals.css). Inter loads in Apple Mail; Gmail and Outlook ignore web fonts and use the
// fallbacks, so the logo and headline are one picture (scripts/render-welcome-header.mjs), readable in dark mode too.
const FONT = "font-family:Inter,-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif;"
const MONO = "font-family:'JetBrains Mono',ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;"
const ASSETS = `${SITE_URL}/brand/email`

export function buildWelcomeEmail(fullName: string): { subject: string; html: string; text: string } {
  const first = firstNameOf(fullName)
  const subject = first ? `Welcome to ${SITE_NAME}, ${first}` : `Welcome to ${SITE_NAME}`
  const hello = first ? `Hi ${first},` : 'Hello,'
  const thanks = `Thank you for joining ${SITE_NAME}. It's lovely to have you with us.`
  const story = `Finding the right conference often means trawling through Google and jumping from one society website to another, and it's easy to miss a deadline along the way. We built ${SITE_NAME} to take that job off your hands.`
  const start = 'Here are three good places to start:'
  const help = `Can't find an event, or spotted something we could do better? Just reply to this email. It comes straight to us, and we'd love to hear from you.`
  const bye = 'See you at the next one,'
  const team = `The ${SITE_NAME} team`
  const why = `You're getting this one-off email because you created a ${SITE_NAME} account. If that wasn't you, reply and let us know.`

  const p = (text: string, margin = '0 0 18px') =>
    `<p class="mc-txt" style="margin:${margin};${FONT}font-size:16px;line-height:1.6;color:#1f1d19;">${text}</p>`
  const steps = STEPS.map(
    (s, i) => `<tr>
<td width="40" valign="top" class="mc-link mc-rule" style="padding:19px 0 18px;border-top:1px solid #E0D8C8;${MONO}font-size:13px;line-height:1.5;color:#0c5e58;">0${i + 1}</td>
<td valign="top" class="mc-rule" style="padding:16px 0 18px;border-top:1px solid #E0D8C8;"><a class="mc-link" href="${SITE_URL}${s.path}" style="${FONT}font-size:16px;line-height:1.5;font-weight:600;color:#0c5e58;text-decoration:none;">${s.title}&nbsp;&rarr;</a>
<p class="mc-muted" style="margin:2px 0 0;${FONT}font-size:15px;line-height:1.55;color:#5f5a50;">${s.body}</p></td>
</tr>`
  ).join('\n')

  const html = `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="color-scheme" content="light dark">
<meta name="supported-color-schemes" content="light dark">
<title>${escapeHtml(subject)}</title>
<style>
@font-face { font-family:Inter; font-weight:100 900; src:url(${ASSETS}/inter-latin.woff2) format('woff2'); }
@media (prefers-color-scheme: dark) {
  .mc-body { background-color:#131211 !important; }
  .mc-card { background-color:#191816 !important; border-color:#2a2724 !important; }
  .mc-rule { border-color:#2a2724 !important; }
  .mc-txt { color:#efece5 !important; }
  .mc-muted { color:#a8a294 !important; }
  .mc-link { color:#67bdb2 !important; }
}
</style>
</head>
<body class="mc-body" style="margin:0;padding:0;background-color:#F6F1E7;">
<div style="display:none;max-height:0;overflow:hidden;">It's lovely to have you with us. Here are three good places to start.</div>
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" class="mc-body" bgcolor="#F6F1E7" style="background-color:#F6F1E7;">
<tr><td align="center" style="padding:24px 12px 32px;">
<!--[if mso]><table role="presentation" width="600" cellspacing="0" cellpadding="0" border="0"><tr><td><![endif]-->
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" class="mc-card" bgcolor="#FBF8F2" style="max-width:600px;background-color:#FBF8F2;border:1px solid #E0D8C8;border-radius:12px;overflow:hidden;">
<tr><td bgcolor="#F6F1E7" style="background-color:#F6F1E7;font-size:0;line-height:0;"><a href="${SITE_URL}" style="text-decoration:none;"><img src="${ASSETS}/welcome-header.png" width="600" alt="${SITE_NAME}. Welcome. Glad you're here." style="display:block;width:100%;max-width:600px;height:auto;border:0;${FONT}font-size:28px;line-height:1.3;font-weight:700;color:#0c5e58;"></a></td></tr>
<tr><td class="mc-rule" style="padding:32px;border-top:1px solid #E0D8C8;">
${p(escapeHtml(hello))}
${p(thanks)}
${p(story)}
${p(start)}
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">
${steps}
</table>
<table role="presentation" cellspacing="0" cellpadding="0" border="0" style="margin:10px 0 30px;"><tr><td bgcolor="#0f766e" style="background-color:#0f766e;border-radius:999px;"><a href="${SITE_URL}/conferences" style="display:inline-block;padding:15px 28px;${FONT}font-size:16px;font-weight:600;line-height:1.2;color:#ffffff;text-decoration:none;border-radius:999px;">Find your next event&nbsp;&rarr;</a></td></tr></table>
${p(help)}
${p(`${bye}<br><strong style="font-weight:600;">${team}</strong>`, '0')}
</td></tr>
</table>
<!--[if mso]></td></tr></table><![endif]-->
<p class="mc-muted" style="margin:20px auto 0;max-width:520px;${FONT}font-size:12px;line-height:1.6;color:#6a6458;text-align:center;">${why} <a class="mc-link" href="${SITE_URL}/privacy" style="color:#0c5e58;">Privacy</a></p>
</td></tr>
</table>
</body>
</html>`

  const text = [
    hello,
    thanks,
    story,
    start,
    ...STEPS.map((s) => `${s.title}\n${s.body}\n${SITE_URL}${s.path}`),
    help,
    `${bye}\n${team}`,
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
