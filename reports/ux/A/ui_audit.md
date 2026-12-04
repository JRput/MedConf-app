# Brief A §9 — UI audit (signed-out screens, production build)

Run 2026-12-04 against `npm run build && PORT=3002 npm run start`, Playwright/Chromium at 390x844 and 1366x900.
Dark theme was set both ways: `color_scheme="dark"` emulation and the site's own preference (`localStorage medconf-theme`, next-themes, class `dark` on `<html>` confirmed). No account was created or used.
Screenshots: `reports/ux/A/mobile/` and `reports/ux/A/desktop/` (7 screens x light/dark each, plus `focus-home-light.png`).

## Results
| Check | Home | Login | Signup | /conferences (signed out) | Event teaser | Terms | Privacy |
|---|---|---|---|---|---|---|---|
| No horizontal scroll at 390 px (scrollWidth 390) | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| Gate: redirect to `/auth/login?next=%2Fconferences` | - | - | - | PASS | - | - | - |
| Tap targets >= 44 px | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL |
| Focus visible, first 5 Tab stops | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| No clipped / hidden actions | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| UK English (no color/center/organiz*/favorite) | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| Dark contrast sane by eye | PASS | PASS | PASS | PASS | PASS | PASS | PASS |

Home content: hero reads "1,704 clinical events from 147 royal colleges, faculties and international societies"; first specialty chip is Oncology (clinical), then Medical Education, Anaesthetics, General Practice; society tiles and closing-soon list present; a line states 188 non-clinical events are hidden by default.

## Tap-target offenders (all outside this task's write set, deferred)
Measured at 390 px, identical on every screen unless noted:
- Footer links (`Directory`, `Societies`, `Submit an event`, `Saved events`, `Notifications`, `Privacy policy`, `Terms of service`, `Cookie policy`): 16 px high. Contact email link 20 px. `components/layout/Footer*`.
- Navbar logo link 32 px high; "Open menu" button 40x40. `components/layout/Navbar*`.
- Auth pages: inputs 40 px, "Sign in"/"Create account" 36 px, "Forgot password?" 16, "Create one"/"Sign in" text links 17, Terms/Privacy links 15. Auth pages are barred by the brief.
- Teaser: "Back to home" appears twice (top 20 px, bottom 17 px).
- Legal pages: inline links 19 px (prose links; acceptable by grouping).
Recommendation: one follow-up giving footer links `py-3` (or `min-h-11`) and the navbar toggle `size-11` on phones.

## Other findings
- React hydration error #418 appears intermittently (2 of 28 page loads: home, privacy, login on varying runs) in the production console. It did not change the rendered page. Likely a time- or storage-dependent value rendered differently on server and client (home "closes in N days" text or the navbar auth state). Not reproduced deterministically; deferred for investigation.
- Login page shows the MedConf wordmark twice (navbar and card); cosmetic.

## Static review of signed-in surfaces (not screenshotted)
Fixed directly (all inside the write set; vitest 592 pass, tsc clean, lint unchanged, build OK):
- `directory/FilterControls.tsx`: Date, Location and Price segment buttons were 36 px (`h-9`) -> `h-11` below `lg`; check rows and the Non-clinical switch row were about 32-36 px -> `min-h-11` below `lg`; the Location All/UK/International/Online group had no wrap, so with four-digit counts it could clip inside the 358 px sheet -> `flex-wrap` added.
- `directory/FilterSheet.tsx` trigger and `directory/SortMenu.tsx` trigger were 32 px -> `h-11` on phones (SortMenu `sm:h-8`). The five sort options themselves are standard 36 px+ menu items; fine.
- `dashboard/NamePrompt.tsx`: dismiss button was about 24 px -> about 44 px (negative margin keeps the layout); "Add your name" button `h-11` on phones.
- `app/onboarding/page.tsx`: step buttons were 36 px -> `size="lg"` (44 px); inline error paragraph now `role="alert"` so the name/step error is announced.
- `layout/NotificationBell.tsx`: bell 36 px -> 44 px on phones; popover was a fixed 360 px (no room for margins at 390 px) -> `min(360px, 100vw - 1rem)` with collision padding 8; All/Unread tabs were about 26 px -> `min-h-11` on phones.
No change needed: `domain/PriceLabel.tsx` ("approx. £X" is a `title` plus an optional printed line, flex-col end-aligned, no width risk; the unknown-state organiser link is 13 px text inside a row whose stretched link sits underneath, so mis-taps open the event, which is the intended trade-off).
Deferred (judgement, not defects): "Mark all read" in the bell is a `size="xs"` button (~24 px); the bell list rows rely on the title link as the tap target (title line only, about 20 px), with the whole row not clickable. Worth checking on a real phone via the driver screenshots.

## Signed-in screens: owner driver
Signed-in screens (directory filters closed/open, Location UK/International/Online, Non-clinical, `q=ESMO` + Relevance, Deadline soonest, a price band, sort menu, one full event page, Saved, Calendar, Dashboard name prompt, Notifications, Settings, Onboarding, bell popover) are DEFERRED to the owner. Run `reports/ux/A/capture_signed_in.py`: first `medconf-scraper/.venv/bin/python reports/ux/A/capture_signed_in.py --save-state ~/medconf-state.json` (opens `/auth/login` in a headed browser, you sign in by hand, it waits for `/dashboard` and saves cookies only), then start the production build on port 3002 and run the same script with the state file as its only argument. Screenshots land in `reports/ux/A/mobile/` and `reports/ux/A/desktop/` for both themes, and the script prints any 390 px page whose scrollWidth exceeds 390. It never reads or prints credentials; delete the state file afterwards.

## Fixed in FV2-ui (tap targets below `lg`, 2026-12-04)
Measured at 390 px on the production build (`next build && next start`, signed out). "Before" is the figure from the table above. Desktop (1280 px) re-measured: footer links 16/20, logo 32, inputs 40, submit 36 px, i.e. unchanged.

| Element | Before | After |
|---|---|---|
| Footer links (8 + Cookie settings button) | 16 px | 44 px (full-width rows; vertical list on phones, `lg:space-y-2.5` restores desktop spacing) |
| Footer contact email | 20 px | 44 px |
| Navbar logo link | 32 px | 44 px |
| Navbar "Open menu" button | 40x40 | 44x44 |
| Mobile menu links, Sign out, Create account | about 42 px | 44 px (`min-h-11`) |
| Auth card logo link | about 28 px | 44 px |
| Auth inputs | 40 px | 44 px |
| Submit buttons (login, signup, forgot, reset; also reset "Request a new link" and "Try again" buttons) | 36 px | 44 px |
| "Forgot password?", "Create one", "Sign in", "Back to sign in" (AuthCard footer / label action) | 16-17 px | 44 px |
| "Resend confirmation email" (login) | 16 px | 44 px |
| Terms of Use / Privacy Policy (inline in the consent sentence) | 15 px | 47.5 px (inline-block with equal negative margin; line spacing unchanged, hit areas may overlap adjacent lines) |
| Notifications: "Mark all as read" | about 32 px (`sm`) | 44 px |
| Notifications: All/Unread tabs, "Back to dashboard" | about 30 / 20 px | 44 px |
| Notifications: row | title/event links only | whole row opens the notification target (stretched link on the title); event-name links sit above it with `z-10` |

Notifications page is gated, so it was checked by reasoning and the test suite, not measured. Event-name links inside a row stay inline text (about 20 px high); the row itself is the 44 px+ target.
Not done (outside the write set): `components/auth/...` is covered, but `app/auth/verify/VerifyPanel.tsx` still has its "Resend" button at 36 px, and "Back to home" on the event teaser is untouched.
Screenshots re-captured: `mobile/home-light.png`, `mobile/login-light.png`, `mobile/signup-light.png`.
