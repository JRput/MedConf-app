# Email go-live checklist (UX Brief C)

Real users receive nothing until you complete this list. Until then the system runs in `off` or `test` mode.
Settings live in GitHub: repo Settings, Secrets and variables, Actions. Variables are `EMAIL_MODE`, `EMAIL_FROM`, `EMAIL_DAILY_CAP`. Secrets are `RESEND_API_KEY`, `EMAIL_TEST_RECIPIENTS`.

## Test mode now

1. Make sure the secrets `RESEND_API_KEY` and `EMAIL_TEST_RECIPIENTS` exist, and the variable `EMAIL_FROM` is `MedConf test <medconf-test@mediguide.co.uk>`.
2. Set the repo variable `EMAIL_MODE` to `test`. Leave it unset (or `off`) to send nothing. Each tester must have a MedConf account using the same address as the list.
3. Trigger a digest by hand: Actions, "Send weekly digest", Run workflow. Tick `dry_run` to build previews without queueing or sending. Fill `only_user_email` to build for one user only. The scheduled run is Mondays 06:23 UTC. Reminder emails go out with the daily 07:07 UTC reminders run.
4. Read the result: the run summary lists row ids, kinds and counts only, never addresses. Rendered HTML previews are in the run's artifact `email-previews-<run id>` (up to 5 per kind, addresses removed).
5. In test mode only listed testers receive anything (subject starts `[TEST]`, with a banner). Everyone else appears as a "would send" line. A listed address with no MedConf account is counted and skipped.
6. The daily cap `EMAIL_DAILY_CAP` (default 100) is shared with Mediguide's own sending on the same Resend account. Reminders go first, then digests, oldest first. The remainder waits for the next UTC day.

## Go-live, in order

1. Buy the MedConf domain.
2. Add the domain to the Vercel project (Settings, Domains) and wait until it resolves.
3. In Resend, add a sending subdomain such as `mail.<domain>` (Domains, Add Domain). Pick the same region as the existing domain.
4. Add the DNS records Resend lists (SPF, DKIM, and the return-path record). If Vercel hosts the DNS, add them in Vercel, Domains, DNS records.
5. Wait until Resend shows the domain as "verified". Do not continue before then.
6. Delete the `EMAIL_TEST_RECIPIENTS` secret. Live mode refuses to run while it exists.
7. Set the variable `EMAIL_FROM` to `MedConf <updates@mail.<domain>>`. Live mode refuses a `resend.dev` or `mediguide.co.uk` sender.
8. Optional: create a new Resend API key restricted to the MedConf domain and replace the `RESEND_API_KEY` secret.
9. Check the Resend plan allows the extra domain. The free plan has a domain limit and 100 emails a day.
10. Set the repo variable `EMAIL_MODE` to `live`. Do not do this before steps 5 to 7.
11. In Vercel, set `NEXT_PUBLIC_EMAIL_STATUS=live` (Production) and redeploy with a Git push. A plain `vercel redeploy` reuses the cached build and does not pick the value up.
12. Send one digest to yourself: run "Send weekly digest" with `only_user_email` set to your account address. Check the inbox, the unsubscribe link, and that the one-click unsubscribe works.
13. Switch Supabase Auth mail from Gmail to Resend: run `scripts/supabase_auth_setup.py` with the new SMTP settings (see CLAUDE.md, Custom SMTP; use the `SSL_CERT_FILE` form given there).
14. Replace `hellomedicon@gmail.com` and `medconf.vercel.app` everywhere (CONTACT_EMAIL and SITE_URL in `medconf-website/src/lib/site.ts`, the legal pages, the footer, the auth sender, the Supabase Auth Site URL and redirect allowlist, and the `SITE_URL` used by the email jobs). See CLAUDE.md section 5a.
15. Plan for volume: if more than about 100 users opt in, the free plan's daily limit will delay sends. Move to a paid Resend plan, or raise `EMAIL_DAILY_CAP` to match it.

## Still owed on the site

UK e-commerce rules require the operator's legal name and a postal address on the site. Decide what to publish and add it (CLAUDE.md section 5a). Solicitor review is also required before any paid feature launches.
