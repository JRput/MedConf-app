# Brief E — Personalisation and growth

Goal: make the signed-in experience about the user (their specialty, grade, societies, area) and make it easier for new users to find MedConf and sign up (findings 4, 6, 7, 9; owner decisions 5, 6, 8). Five sections; each can be a separate ticket on the board.

Read first: `UX_ROADMAP/README.md`. Depends on A (non-clinical rule, UK/International) and C (email switches — saved-search/follow alerts join the digest when email is live).

## Current state (checked)
- Directory (`components/directory/DirectoryClient.tsx`, `/conferences`) never reads the profile; the dashboard does (single `user_profiles.specialty` slug).
- Profile: `full_name`, `role` (grade; values in `components/account/GradeSelect.tsx`: Medical Student, Foundation Doctor, Core Trainee, Registrar, Fellow, Consultant, GP, Nurse, Allied Health, Other), `specialty`. No location, no second interest, no follows.
- Specialty alerts: `fire_specialty_alerts.py`, one specialty per user, in-app.
- Sign-in: email + password only (`app/auth/login`, `app/auth/signup`); `/auth/callback` already handles the PKCE `?code=` flow and `token_hash` links.
- Signed-out visitors can only reach `/`, event teasers `/conferences/[id]` and legal pages; homepage specialty/society tiles open the sign-in gate; `/societies` and `/conferences` are gated (`src/lib/auth/gate.ts`). Anonymous data only via `home_preview()`, `event_preview(id)`, `sitemap_events()`.

## §1 "For you" tab + home region
- Directory gets two tabs: **All** (default, unchanged) and **For you** (URL param, remembered per session only).
- For you = events matching the user's specialty OR followed societies (§3) OR saved searches (§3), excluding non-clinical unless chosen, upcoming only; sort: user's home region/UK first (if set), then date. Show a one-line explanation ("Based on Oncology, 2 followed societies — edit") linking to Settings.
- Optional **home region** in Settings and as an optional field on the last onboarding step: "UK — <UK region>" or "Outside the UK — <country>". Stored in `user_profiles.home_region` / `home_country` (nullable). Never required.
- Also allow **additional specialties of interest** (max 3) in Settings (`user_profiles.extra_specialties text[]` of parent slugs); used by For you and alerts.
- Empty state when the profile has no specialty: prompt to complete it.
**Accept:** E1.1 tab switch keeps other filters; E1.2 For you results = union rule (tests); E1.3 home region ordering verified; E1.4 "All" remains the default on first load.

## §2 Your price (grade-aware)
- Map grade → tier-label signals in ONE module (`src/lib/grade-pricing.ts`) with tests: Medical Student → student/undergraduate; Foundation Doctor / Core Trainee / Registrar → trainee, in training, junior doctor, resident, registrar, SpR, FY; Fellow → fellow/trainee; Consultant / GP → consultant, GP, standard, full, "doctor" without trainee words; Nurse / Allied Health → nurse, AHP, allied, "healthcare professional". Member vs non-member: show both when both exist.
- Before coding, sample ≥ 300 real tier labels from `pricing_tiers` (all currencies, many societies), list the patterns on the board, and test the mapping on ≥ 30 events; precision matters more than coverage — when unsure, match nothing.
- Event page `PricingTable`: highlight matching rows with a "Your grade" badge and an explanation tooltip; never hide other rows.
- Directory rows/cards: when a confident match exists, show "from £X for <grade>" instead of the overall minimum; otherwise unchanged.
**Accept:** E2.1 mapping unit tests incl. 10 tricky real labels; E2.2 no highlight when ambiguous; E2.3 screenshots of 3 events (ESMO, RCP, a US congress).

## §3 Follow societies + saved searches
- `user_follows` (user_id, society_code, created_at; RLS owner-only; in `delete_my_account()`): Follow/Unfollow button on `/societies` rows, the society chip on event pages, and the public society page (§5, signed in).
- `saved_searches` (user_id, name, query — the normalised directory URL params, created_at, last_alerted_at; max 10 per user; RLS owner-only; in `delete_my_account()`): "Save this search" in the directory (name prefilled from filters), managed in Settings.
- Alerts: extend `fire_specialty_alerts.py` (or a sibling job in the same workflow) so new events matching follows/saved searches produce in-app notifications batched with the specialty alert (one notification per user per run, sections inside), writing `conference_ids` as introduced in Brief A. When email is live (Brief C) the digest gets "From societies you follow" and "Your saved searches" sections.
**Accept:** E3.1 follow → next alert run includes that society's new events; E3.2 saved search alert matches the same SQL as the directory query (shared query builder, test); E3.3 limits enforced with friendly messages.

## §4 Google and LinkedIn sign-in (owner decision 5)
- Buttons "Continue with Google" / "Continue with LinkedIn" on `/auth/login` and `/auth/signup`, above the email form; Supabase `signInWithOAuth` with providers `google` and `linkedin_oidc`, `redirectTo` = `/auth/callback?next=<safe next>` (reuse `safeNextPath` and the `mc_next` cookie behaviour).
- New OAuth users go through onboarding; the required name step (Brief A §3) is prefilled from the provider's name.
- Same email already registered with a password: confirm Supabase's identity-linking behaviour on this project and test both orders (email first then Google; Google first then email sign-up). Show a clear message, never a raw Supabase error.
- The sign-up terms notice (see `components/auth/__tests__/AuthTerms.test.ts`) must be shown for the OAuth buttons too.
- Do not store provider avatars or extra profile data.
- Write `UX_ROADMAP/SOCIAL_SIGNIN_SETUP.md` for the owner: Google Cloud (OAuth consent screen — External, scopes email/profile/openid; OAuth client type Web; authorised redirect URI = the Supabase project's `/auth/v1/callback`), LinkedIn Developer app (product "Sign In with LinkedIn using OpenID Connect"; may require linking a LinkedIn company page; redirect URL = same Supabase callback), then Supabase dashboard → Authentication → Providers → Google / LinkedIn (OIDC) (paste client id + secret), and check the Site URL + redirect allow-list. Note that without a custom domain Google's consent screen shows the Supabase project address.
- Ship behind a flag: buttons render only when `NEXT_PUBLIC_AUTH_GOOGLE=on` / `NEXT_PUBLIC_AUTH_LINKEDIN=on` so the code can deploy before the owner finishes set-up.
- `privacy.md`: Google and LinkedIn as sign-in providers (what we receive: email, name; what we don't); bump `last_updated`.
**Accept:** E4.1 buttons hidden with flags off; E4.2 with flags on (owner's test project config), Google and LinkedIn sign-in reach onboarding then the dashboard on a production build; E4.3 `next` survives the round trip; E4.4 linking cases tested and messages mapped; E4.5 setup guide written.

## §5 Public specialty and society pages (owner decision 6)
- Routes (public, NOT gated): `/specialties/[slug]` (taxonomy parent slugs) and `/societies/[code]` (society codes). Keep `/societies` (the full list) and `/conferences` gated; make sure `isGatedPath` treats `/societies/<code>` as public and `/societies` as gated — tests. Note: `src/lib/auth/gate.ts` currently gates by prefix (`path === p || path.startsWith(p + '/')`), so `/societies/<code>` is gated today and needs an explicit exception.
- Data: new bounded SECURITY DEFINER function `public.landing_events(p_kind text, p_key text)` (EXECUTE to anon): upcoming non-archived events for the next 12 months, max 200 rows, non-clinical excluded unless the page is `leadership-management`; returns ONLY id, name, start/end date, city, country, format, event type, society. No fees, CPD points or deadlines (owner decision 6).
- Page: H1 like "Oncology conferences, courses and CPD events 2026–27", a short factual intro generated from counts, list grouped by month linking to the event teaser pages, sign-up call to action ("Create a free account to see fees, CPD points and abstract deadlines"), society pages show the society's full name/kind/country from `societies.ts` and (signed in) a Follow button.
- SEO: unique title/description, canonical URL, Open Graph, JSON-LD `ItemList` of `Event`s, added to `sitemap.ts`; pages with fewer than 3 upcoming events get `noindex`.
- Internal links: event teaser breadcrumb specialty/society → these pages; homepage tiles for signed-out visitors go to these pages instead of opening the sign-in gate (signed-in users keep going to the filtered directory).
**Accept:** E5.1 signed-out request returns 200 with names/dates and no fee/deadline/CPD fields in the HTML or JSON (test the function output); E5.2 gate tests for `/societies` vs `/societies/<code>`; E5.3 sitemap includes the pages; E5.4 Lighthouse SEO ≥ 90 on one page of each kind; E5.5 homepage tiles route correctly signed out vs signed in.

## Out of scope
Organiser self-service / claiming listings, sponsored listings (need solicitor review), Apple sign-in (owner: no).
