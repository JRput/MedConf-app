# Google and LinkedIn sign-in: owner set-up guide (UX Brief E §4, E4.5)

Written 2026-12-14 with ticket E-S4. The code is already in place and **switched off**: the buttons appear only when the
Vercel flags `NEXT_PUBLIC_AUTH_GOOGLE` / `NEXT_PUBLIC_AUTH_LINKEDIN` are exactly `on`. Nothing in Supabase, Google,
LinkedIn or Vercel has been changed for you. Follow the steps in order.

**Values used throughout**

| What | Value |
|---|---|
| Supabase callback (the only redirect URI Google and LinkedIn need) | `https://zcpszfbmvfylicpxgsfc.supabase.co/auth/v1/callback` |
| Site | `https://medconf.vercel.app` |
| Privacy / terms pages | `https://medconf.vercel.app/privacy`, `https://medconf.vercel.app/terms` |
| Support email | `hellomedicon@gmail.com` |

**Secrets:** the client IDs and secrets go into the Supabase dashboard ONLY. Never into a file, the repo, Vercel, GitHub
or a chat message. (The site never needs them: Supabase does the exchange with Google and LinkedIn.)

**Order matters:** switch each provider on in Supabase (step 3) **before** turning its Vercel flag on (step 5). If a
flag is on while the provider is still off in Supabase, the button does not break: it shows "Sign-in with Google isn't
available right now. Use your email address instead." (the button checks Supabase's public settings first), but there
is no point showing it.

---

## 1. Google Cloud

1. Go to <https://console.cloud.google.com/>, sign in with the account that should own MedConf's Google app, and
   create a project (e.g. "MedConf").
2. **Google Auth Platform → Branding** (older consoles: *APIs & Services → OAuth consent screen*):
   - App name: `MedConf` (or the brand you want users to see); user support email: `hellomedicon@gmail.com`.
   - App logo: optional (adding one can trigger Google's brand review; you can skip it).
   - App home page `https://medconf.vercel.app`, privacy policy `https://medconf.vercel.app/privacy`, terms
     `https://medconf.vercel.app/terms`.
   - Authorised domains: `medconf.vercel.app`. If Google refuses the Supabase domain or asks for it, follow the prompt;
     the consent screen itself is served for the Supabase project address (see the note at the end).
   - Developer contact email: yours.
3. **Audience:** User type **External**. While the app is in *Testing*, only the test users you list can sign in.
   When you are ready for everyone, press **Publish app** (status *In production*). With only the three basic scopes
   below, Google does not require an app verification review.
4. **Data Access → Add or remove scopes:** tick exactly `openid`, `.../auth/userinfo.email` and
   `.../auth/userinfo.profile` (shown as *openid, email, profile*). Add nothing else.
5. **Clients → Create client** (older consoles: *Credentials → Create credentials → OAuth client ID*):
   - Application type: **Web application**; name e.g. "MedConf Supabase".
   - Authorised JavaScript origins: leave empty (not needed).
   - **Authorised redirect URIs:** `https://zcpszfbmvfylicpxgsfc.supabase.co/auth/v1/callback`
   - Create, then keep the **Client ID** and **Client secret** window open for step 3 (or download the JSON to a private
     place and delete it afterwards).

## 2. LinkedIn Developer app

1. Go to <https://www.linkedin.com/developers/apps> → **Create app**.
   - App name `MedConf`; **LinkedIn Page:** LinkedIn requires the app to be linked to a company page. If MedConf has
     none, create one first (LinkedIn → *For Business → Create a Company Page*), then pick it here. The page admin may
     have to approve the association (*Settings → Verify*).
   - Privacy policy URL `https://medconf.vercel.app/privacy`; app logo (required by LinkedIn).
2. **Products** tab → request **Sign In with LinkedIn using OpenID Connect** (approval is normally immediate). This
   grants the scopes `openid`, `profile`, `email`, which is all we use. Do not add other products.
3. **Auth** tab → *OAuth 2.0 settings* → **Authorized redirect URLs for your app** → add
   `https://zcpszfbmvfylicpxgsfc.supabase.co/auth/v1/callback`.
4. On the same tab, keep the **Client ID** and **Primary Client Secret** for step 3.

## 3. Supabase dashboard (project `zcpszfbmvfylicpxgsfc`)

1. **Authentication → Sign In / Providers** (older dashboards: *Authentication → Providers*).
2. **Google:** switch on; paste the Client ID (into *Client IDs*) and the Client secret. Leave *Skip nonce checks* off
   and *Allow users without an email* off. The callback URL shown there must equal the one above.
3. **LinkedIn (OIDC):** switch on; paste the LinkedIn Client ID and Primary Client Secret. (Use **LinkedIn (OIDC)**, not
   the deprecated plain "LinkedIn" provider; the site calls the `linkedin_oidc` provider.)
4. Save each.

### Identity linking: what to check (E4.4)

Supabase links sign-in methods by email automatically; there is no switch for this
(<https://supabase.com/docs/guides/auth/identities>, "How Auth links identities"):

- A Google or LinkedIn sign-in with the same email as an existing MedConf account joins that account (same saved events,
  CPD log, settings). When this happens, Supabase removes any *unconfirmed* sign-in method on that account (it protects
  against someone pre-registering your address); a confirmed email + password keeps working.
- If the provider does not vouch for the email address, Supabase sends a confirmation email and the site says
  "We need to confirm your email address first…".
- Email sign-up with an address that already has an account (including a Google/LinkedIn-only account) sends **no**
  email (anti-enumeration). The "Check your email" page now explains this and points to *Sign in* and to
  *Forgot password*, which lets a Google/LinkedIn-only user add a password.

In the dashboard, check (do not change anything else):

| Setting | Where | Should be | Why |
|---|---|---|---|
| Confirm email | Authentication → Sign In / Providers → Email | **On** (it is today) | automatic linking relies on confirmed emails |
| Allow new users to sign up | Authentication → Sign In / Providers → User Signups | **On** | otherwise new Google/LinkedIn users get "New accounts can't be created right now" |
| Allow manual linking | Authentication → Sign In / Providers → User Signups | **Off** (leave as is) | the site does not offer "link another account"; automatic linking does not need it |
| Allow anonymous sign-ins | same place | Off | unrelated, leave off |

## 4. URL configuration (check only; set 2026-10-26)

**Authentication → URL Configuration:**

- Site URL: `https://medconf.vercel.app`
- Redirect URLs must include `https://medconf.vercel.app/**` (and, for preview builds,
  `https://medconf-*-jaikishrajput-gmailcoms-projects.vercel.app/**`). The sign-in round trip comes back to
  `https://medconf.vercel.app/auth/callback?via=google&from=login&next=…`, which `/**` covers. If this pattern is
  missing, Supabase silently sends users to the Site URL instead and `next` is lost.

## 5. Vercel: switch the buttons on

> **2026-12-22:** Google and LinkedIn are both live. LinkedIn is on by default in `medconf-website/next.config.ts`, so it
> needs no Vercel variable; set `NEXT_PUBLIC_AUTH_LINKEDIN` = `off` in Vercel and push a build to hide it.

1. Vercel → project `medconf` → **Settings → Environment Variables** → add, for **Production** only:
   - `NEXT_PUBLIC_AUTH_GOOGLE` = `on`
   - `NEXT_PUBLIC_AUTH_LINKEDIN` = `on`
   (Exactly `on`, lower case. Any other value or no variable = button hidden. You can switch on one provider at a time.)
2. **Rebuild with a Git push**, not the Redeploy button: these values are baked in at build time, and a plain redeploy
   reused the cached build before (the Google Analytics switch-on, 31 Oct 2026). An empty commit is enough:
   `git commit --allow-empty -m "chore: rebuild for social sign-in flags" && git push`.
3. To switch a button off again: delete the variable (or set it to `off`) and push again.

## 6. Reviewer test steps (E4.2, E4.3, E4.4)

Run on `https://medconf.vercel.app` after step 5, in a private window, with the reviewer's own Google and LinkedIn
accounts (each test creates a real MedConf account; delete it afterwards in *Settings → Delete account*).

1. **Buttons:** `/auth/login` and `/auth/signup` show *Continue with Google* / *Continue with LinkedIn* above the email
   form, with the terms notice directly under them; both work with the keyboard (Tab, Enter) and in dark mode.
2. **Google, new account (E4.2):** `/auth/signup` → Continue with Google → choose the account → you land on
   *Set up your profile* with **your Google name already filled in** → finish specialty and grade → dashboard.
3. **LinkedIn, new account (E4.2):** the same with LinkedIn (a different email address from step 2).
4. **`next` survives (E4.3):** sign out → open an event page, press its sign-in prompt (or open
   `/auth/login?next=/calendar`) → Continue with Google → you land on that event page / `/calendar`, not the dashboard.
   For a brand-new account: onboarding first, then that page.
5. **Linking order A (email first):** create an account with email + password using address X and confirm it; sign out;
   Continue with Google using the Google account whose address is X → you are signed into the SAME account (same saved
   events). Email + password still works.
6. **Linking order B (Google first):** with a Google-only account (address Y, from step 2) sign out → `/auth/signup`
   with Y and a password → "Check your email" page; no email arrives, and the page explains *Already have an account…
   sign in instead. Forgot password lets you add a password*. On `/auth/login`, Y + any password → "Email or password
   is incorrect." plus *Created your account with Google or LinkedIn? Use the button above, or set a password with Forgot
   password.* Forgot password → link → set a password → Y + password now signs in to the same account.
7. **Cancel:** Continue with Google → press *Cancel* on Google's screen → back on the page you started from with
   "Sign-in with Google was cancelled. Try again, or use your email address below."
8. **No raw errors:** at no point should a Supabase or provider message (English or JSON) appear on a MedConf page.

## Notes

- **Consent screen address:** without a custom domain, Google's consent screen says *"to continue to
  zcpszfbmvfylicpxgsfc.supabase.co"* (LinkedIn shows the app name). It changes only with a Supabase custom domain
  (paid add-on), after which the redirect URIs in steps 1 and 2 must be updated to the new callback address.
- **What MedConf receives:** email address, name, the provider's account ID and whether the email is verified. The site
  uses only the name (to prefill the required name step) and the email. Supabase Auth itself keeps the identity details
  the provider sends with the sign-in record, including a profile-picture link; the site never reads, shows or copies it
  (privacy.md §2 says so). No contacts, no posting permission.
- **Brand:** the buttons use Google's standard "G" mark and LinkedIn's "in" mark as inline images on a neutral button,
  per both companies' sign-in button guidance; no Google or LinkedIn script is loaded.
- **Removing it:** flags off + push hides the buttons; switching a provider off in Supabase stops sign-ins with it
  (existing users can still sign in by email after *Forgot password*).
