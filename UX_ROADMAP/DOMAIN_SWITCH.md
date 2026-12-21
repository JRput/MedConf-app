# Domain switch — future plan (run once MedConf has its own domain)

Status: **IN PROGRESS since 2026-12-21** — domain `medi-con.co.uk` (Hostinger DNS). Main address `https://www.medi-con.co.uk` (apex 308 → www); `medconf.vercel.app` is KEPT for testing (owner's wish, never redirect it). Code defaults switched in PR 21. Resend sending domain `mail.medi-con.co.uk` verified (EU); `EMAIL_FROM` = `MedConf test <test@mail.medi-con.co.uk>`, `EMAIL_MODE` still `test`. Supabase Auth SMTP stays on Gmail for now (owner's choice). Open: contact inbox, GA/Search Console, Supabase SMTP → Resend, go-live of email. (Originally on hold, noted 2026-12-04.) Decide the final site name first (UI says "MedConf", legal pages say "MediCon"; both render from `SITE_NAME` in `medconf-website/src/lib/site.ts`) so everything switches once.

When ready, paste into Claude Code:
```
Read UX_ROADMAP/DOMAIN_SWITCH.md and run the domain switch as an HQ mission. The owner has bought <domain> and done the owner steps marked DONE below.
```

## Temporary set-ups that MUST be replaced at the switch
| Temporary (2026-12-04) | Where | Replace with |
|---|---|---|
| Test emails sent from `MedConf test <medconf-test@mediguide.co.uk>` — the owner's **Mediguide** domain on the shared Resend account | GitHub Actions variable `EMAIL_FROM` | An address on MedConf's own verified domain, e.g. `MedConf <updates@mail.<domain>>` |
| Shared tester list | GitHub Actions secret `EMAIL_TEST_RECIPIENTS` | **Delete it** (the email jobs refuse to go live while it exists — Brief C §1) |
| Email mode `test` | GitHub Actions variable `EMAIL_MODE` | `live` |
| Website email switches "Coming soon" | Vercel env `NEXT_PUBLIC_EMAIL_STATUS` | `live` |
| Resend API key "MediCon email" (all domains) | GitHub secret `RESEND_API_KEY` | Optional: new key restricted to the MedConf domain, then delete the old one |
| Supabase Auth emails sent through Gmail SMTP (`hellomedicon@gmail.com`) | Supabase Auth SMTP settings | Resend SMTP on the MedConf domain (`scripts/supabase_auth_setup.py`) |
| Contact email `hellomedicon@gmail.com` | `site.ts` `CONTACT_EMAIL`, `legal/terms.md`, `privacy.md`, `cookies.md`, footer, `lib/__tests__/legal.test.ts`, `EMAIL_TEMPLATES.md`, `legal/CLAUDE_CODE_BRIEF.md`, `CLAUDE.md` | e.g. `hello@<domain>` (needs a real inbox) |
| Site address `https://medconf.vercel.app` | Vercel env `NEXT_PUBLIC_SITE_URL` (read by `site.ts` `SITE_URL`); hard-coded defaults in `src/app/robots.ts`, `src/app/sitemap.ts`, `src/app/layout.tsx`, `lib/__tests__/analytics.test.ts`, `tests/e2e/e2e_signin_live.py`, `EMAIL_TEMPLATES.md` | `https://<domain>` |

## Owner steps (dashboards only the owner can reach) — tick when done
- [x] Buy the domain (ideally through Vercel so DNS is automatic).
- [x] Vercel → project `medconf` → Domains: add it, set as primary (medconf.vercel.app then redirects).
- [ ] Vercel → Environment Variables (Production): `NEXT_PUBLIC_SITE_URL=https://<domain>`.
- [x] Supabase → Authentication → URL Configuration: Site URL = `https://<domain>`; add `https://<domain>/**` to redirect URLs (keep `https://medconf-*-jaikishrajput-gmailcoms-projects.vercel.app/**` for previews).
- [x] Resend → Domains: add `mail.<domain>` (sending subdomain); copy its DNS records into Vercel DNS; add a DMARC record; wait for "Verified". Check the Resend plan allows this extra domain alongside mediguide.co.uk, and note the free plan's 100 emails/day is shared with Mediguide.
- [ ] GitHub → Settings → Secrets and variables → Actions: change `EMAIL_FROM`; delete `EMAIL_TEST_RECIPIENTS`; set `EMAIL_MODE=live`. Vercel: `NEXT_PUBLIC_EMAIL_STATUS=live`.
- [ ] Inbox for `hello@<domain>` (Resend inbox, forwarding, or Google Workspace).
- [ ] Google Analytics: update the web data stream URL. Google Search Console: add the domain, submit `https://<domain>/sitemap.xml`.
- [ ] If Brief E sign-in is live: Google Cloud OAuth consent screen and LinkedIn app — update homepage/privacy/terms links (redirect URI stays the Supabase callback).

## Claude Code steps
1. Replace every `hellomedicon@gmail.com` and `medconf.vercel.app` reference listed above (grep the repo excluding node_modules/.git/reports to catch new ones); update tests.
2. Apply the final site name in `SITE_NAME` and the legal drafts if the owner has chosen one; add the operator's legal name and postal address to the legal pages if provided (still owed under UK e-commerce rules — CLAUDE.md §5a).
3. Switch Supabase Auth SMTP from Gmail to Resend with `scripts/supabase_auth_setup.py` (Management API token scoped to this project, revoked after use; secrets from the macOS Keychain); re-upload the six auth templates; update `EMAIL_TEMPLATES.md`.
4. `privacy.md` / `cookies.md`: new domain, contact address, Resend for auth emails (Gmail removed); bump `last_updated`.
5. Redeploy with a Git push (a plain `vercel redeploy` reused the cached build before).
6. Verify live: homepage, sign-up confirmation email, password reset email, sign-in redirect, `robots.txt`, `sitemap.xml`, one digest sent with `only_user_email` from the new sender, medconf.vercel.app redirects.
7. Update `CLAUDE.md` (DEPLOYED paragraph, §5a) and close the board.
