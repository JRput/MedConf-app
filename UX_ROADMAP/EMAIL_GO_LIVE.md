# Email go-live checklist (UX Brief C)

**LIVE since 23 December 2026** (Rai's go-ahead): `EMAIL_MODE=live`, sender `MediCon <updates@mail.medi-con.co.uk>`. Both emails are on by default (migration `20261223000002_email_default_on`); users turn them off in Settings or with the unsubscribe link. Before public launch, check the digest against UK marketing-email rules (PECR).
To go back to testers only, set `EMAIL_MODE` to `test`; to stop everything, set it to `off`. The list below is the record of how it was done.
Settings live in GitHub: repo Settings, Secrets and variables, Actions. Variables are `EMAIL_MODE`, `EMAIL_FROM`, `EMAIL_DAILY_CAP`. Secrets are `RESEND_API_KEY`, `EMAIL_TEST_RECIPIENTS`.

## Blocker found on 5 December 2026 — RESOLVED the same day

The first real test digests were refused by Resend with
`403 validation_error: The mediguide.co.uk domain is not verified`.
Cause: the sender used `mediguide.co.uk`, but the domain verified in the MedConf key's Resend team is **`medi-guide.co.uk`** (with a hyphen).
Fix: the variable `EMAIL_FROM` is `MedConf test <medconf-test@medi-guide.co.uk>`, and `medi-guide.co.uk` is in `TEST_ONLY_DOMAINS` (`medconf-scraper/email_config.py`), so live mode refuses it and every subdomain of it.
The two queued week-2026-W49 test digests were then sent with `EMAIL_MODE=test` (run id recorded on `MISSION_BOARD_UX_C.md`).

## Test mode now

1. Make sure the secrets `RESEND_API_KEY` and `EMAIL_TEST_RECIPIENTS` exist, and the variable `EMAIL_FROM` is `MedConf test <medconf-test@medi-guide.co.uk>`.
2. Set the repo variable `EMAIL_MODE` to `test`. Leave it unset (or `off`) to send nothing. Each tester must have a MedConf account using the same address as the list.
3. Trigger a digest by hand: Actions, "Send weekly digest", Run workflow. Tick `dry_run` to build previews without queueing or sending. Fill `only_user_id` to build for one user only. It takes a user id (a UUID), never an email address, because workflow inputs are printed in the public run log. Find your own id in the Supabase dashboard: Authentication, Users, then copy the User UID of your account. The scheduled run is Mondays 06:23 UTC. Reminder emails go out with the daily 07:07 UTC reminders run.
4. Read the result. This repository is public, so the run log is readable by signed-in GitHub users. It holds row ids, kinds, counts, the first 8 characters of a user id and short error classes. It never holds an email address, a subject, an event title or a full user id. Previews are in the run's artifact `email-previews-<run id>` (kept 3 days): one digest and one reminder per kind, rendered from a made-up sample profile ("Sample Clinician", Oncology, a fake token) with real upcoming public events, never from a real user.
5. In test mode only listed testers receive anything (subject starts `[TEST]`, with a banner). A tester who clicks Unsubscribe keeps receiving test emails while on the list, because the list is their consent; the banner says so. Everyone else appears as a "would send" line. A listed address with no MedConf account is counted and skipped.
6. The daily cap `EMAIL_DAILY_CAP` (default 60, so 40 of the free plan's 100 a day stay free for sign-up, password reset and welcome emails) is shared with Mediguide's own sending on the same Resend account. Reminders go first, then digests, oldest first. Only real sends use the cap: skipped rows do not. The remainder waits for the next UTC day, except a reminder older than 2 days, which is dropped as stale so it never arrives late.

## Go-live, in order

1. Buy the MedConf domain.
2. Add the domain to the Vercel project (Settings, Domains) and wait until it resolves.
3. In Resend, add a sending subdomain such as `mail.<domain>` (Domains, Add Domain). Pick the same region as the existing domain.
4. Add the DNS records Resend lists (SPF, DKIM, and the return-path record). If Vercel hosts the DNS, add them in Vercel, Domains, DNS records.
5. Wait until Resend shows the domain as "verified". Do not continue before then.
6. Nothing to do for `EMAIL_TEST_RECIPIENTS`: since 23 December 2026 the workflows pass that secret only when `EMAIL_MODE` is `test`, so it can stay for later testing. (Live mode still refuses to run if a job receives it.)
7. Set the variable `EMAIL_FROM` to `MedConf <updates@mail.<domain>>`. Live mode refuses a `resend.dev`, `mediguide.co.uk` or `medi-guide.co.uk` sender (and their subdomains).
8. Optional: create a new Resend API key restricted to the MedConf domain and replace the `RESEND_API_KEY` secret.
9. Check the Resend plan allows the extra domain. The free plan has a domain limit and 100 emails a day.
10. Set the repo variable `EMAIL_MODE` to `live`. Do not do this before steps 5 to 7.
11. The Settings switches are open to everyone by default (`medconf-website/next.config.ts`). To lock them, set `NEXT_PUBLIC_EMAIL_STATUS=coming_soon` in Vercel (Production) and push a new build.
12. Send one digest to yourself: run "Send weekly digest" with `only_user_id` set to your own user id (Supabase dashboard, Authentication, Users). Check the inbox, the unsubscribe link, and that the one-click unsubscribe works.
13. Switch Supabase Auth mail from Gmail to Resend: run `scripts/supabase_auth_setup.py` with the new SMTP settings (see CLAUDE.md, Custom SMTP; use the `SSL_CERT_FILE` form given there).
14. Replace `hellomedicon@gmail.com` and `medconf.vercel.app` everywhere (CONTACT_EMAIL and SITE_URL in `medconf-website/src/lib/site.ts`, the legal pages, the footer, the auth sender, the Supabase Auth Site URL and redirect allowlist, and the `SITE_URL` used by the email jobs). See CLAUDE.md section 5a.
15. Plan for volume: if more than about 100 users opt in, the free plan's daily limit will delay sends. Move to a paid Resend plan, or raise `EMAIL_DAILY_CAP` to match it.

## Still owed on the site

UK e-commerce rules require the operator's legal name and a postal address on the site. Decide what to publish and add it (CLAUDE.md section 5a). Solicitor review is also required before any paid feature launches.
