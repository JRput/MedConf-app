# Step-1 evidence (18 Dec 2026, read-only)

Pages saved on 18 Dec 2026. `*_event_render.html` is the event page in a browser, and `*_event_fetch.html` is the same page from a plain fetch. `*_followedN_*` are the pages the live map followed. E-mail addresses are replaced with redacted@example.invalid. The reads below use MAPS from main c806b6e with the live AI reader.

## RCPE 30, 6062 "Liver for the Generalist" (30/6062_liver_generalist_*)
- read_prices(MAPS[30]): complete, 6 tiers. Standard Fee £145, RCPE Fellow/Collegiate/Associate £95, AHP £95, Retired Fellow/Foundation £45, LMIC Fellow £0, Student £0. Note: "read 6 price(s) from tab".
- The database has the same 6 rows, written 18 Dec 07:15. **Nothing is missing.** My RUN2_CHECK said the £145 standard fee was missing; that was my mistake (my listing showed only the first 5 rows).
- One small label flaw from the page: "low or lower-middle income countr y" (the page's own broken word).

## BSH 58, 4311 "ST3 Mini Induction Workshop" (58/4311_st3_induction_*)
- The page shows one price: "Event Availability · Delegate £0.00 per Attendee". There are no tables and no booking page (the map found no Eventbrite link).
- read_prices(MAPS[58]): complete, 2 tiers, "Delegate · Member · Standard" £0 and "Delegate · Non-Member · Standard" £0. Notes: "ai reader: 2 price(s) kept, 0 dropped by the on-page checks".
- **These come from the AI reader.** It invents a member/non-member split and adds "Standard". The on-page checks pass because £0.00 and "Delegate" are on the page, and "member" appears elsewhere on it.

## ESMO 17, 4 events of the 42 "no prices parsed at the fee subpage" (17/*)
- 1683 ESMO Congress 2028 (congress), 4198 Advanced Course on AI 2027 Lugano (course), 1668 Preceptorship on Breast Cancer 2027 Milan (preceptorship), 5960 Therapeutic Landscapes Webinar (virtual).
- For all 4 the mapped subpage `{url}/registration` returns **404**: the plain fetch is empty and the browser shows the 404 page (`*_followed1_render.html`).
- The event pages have **no fees at all**, in the plain fetch, the browser render and the page payload.
  - The congress page gives only dates and place.
  - The course and preceptorship pages say "Application deadline: Coming soon".
  - The webinar says it is open to all oncology professionals with an ESMO membership or a free ESMO account.
- MedConf stores no prices for any of the 4.
- **So these reads are correct to stop: the fees are not published yet.** For the webinar, "free with an ESMO account" could be read as free.

## EANM 51, 3 events (51/*)
- 2341 ESMIT Onsite Course "Radioguided Surgery" (Valencia), 2316 ESMIT Live Webinar "Updates on FAPI", 3818 2027 Trinational Congress of Nuclear Medicine (an outside congress listed in EANM's calendar).
- The event pages have no fees, only date, place and a "Read more" button.
- On the ESMIT events that button links to **https://esmit.eanm.org/**, the school's home page, not a page for the event. The home page has no prices (0 euro amounts) and lists courses without dates in the heading, so it never names one event.
- The Trinational page has no link to its own site at all.
- MedConf stores no prices for any of the 3.
- **So the refusals are correct: the map's booking target is a generic home page that never carries fees.** The fees, where published, would be on ESMIT's own course or registration pages, which these event pages do not link to.
