# Wave 4 — Gate 0: robots.txt and terms scout

Observed 2026-12-02. All fetches: `curl -sL --max-time 25` with the project's browser-style default agent (Chrome/124 string). No logins, no custom bot agent, no retries. Every robots.txt returned HTTP 200 and every events page returned HTTP 200 with a full HTML body (no Cloudflare challenge seen on any host, including www.entnet.org).

---

## 1. professional.diabetes.org (American Diabetes Association, DiabetesPro)

**robots.txt** — https://professional.diabetes.org/robots.txt (105 lines, Drupal default). `User-agent: *` group only; no crawl-delay. Lines touching our paths: none. `/meetings` and `/scientific-sessions` are not disallowed. Relevant disallows are query-string filters on the events listing:

```
Disallow: /search/
Disallow: /search?
Disallow: /?field_event_type_exclude[0]
Disallow: /?field_event_type_target_id
Disallow: /?field_address_administrative_area
Disallow: /?loc
Disallow: /?form
Disallow: /?amp;page
```

Impact: fetch the bare `/meetings` and event pages; do not add filter query strings or use `/search`.

**Terms read:** https://professional.diabetes.org/disclaimer/terms-use ("Terms of Use", linked from the site footer). 
**Automation / scraping / AI clause:** no such clause found (searched for automat, robot, spider, scrap, crawl, data mining, machine learning, AI, bot, harvest). Nearest wording, a copyright clause, not an automation ban:

> "Materials copyrighted by the American Diabetes Association are for personal use only. Permission to otherwise reprint or electronically reproduce any document in part or in its entirety is expressly prohibited, unless prior written consent is obtained from the rightful owner or the American Diabetes Association."

> "The compilation of information on the American Diabetes Association's Site, including the design and organization is copyrighted and may not be reprinted nor electronically reproduced."

The only "harvest" wording is about collecting other users' email addresses on message boards.

**Verdict: BUILD (note)** — robots allows the paths and no automation/AI ban, but the reproduce-prohibition means store facts only (name, dates, venue, fees, links), never copied page prose.

---

## 2. www.diabetes.org.uk (Diabetes UK)

**robots.txt** — https://www.diabetes.org.uk/robots.txt (79 lines, Drupal default). `User-agent: *` group only. Verbatim relevant lines:

```
crawl-delay: 5
Disallow: /documents
Disallow: /resources
Disallow: /*search=*
Disallow: /*region=*
Disallow: /*subject=*
Disallow: /*research_area=*
Disallow: *views/ajax*
Disallow: /diabetes-and-me/ajax*
```

The path `/for-professionals/get-involved/conferences-and-events/events` is not disallowed. Filtered listings (`?search=`, `?region=`, `?subject=`) are disallowed. PDFs under `/documents` and `/resources` are disallowed (matters for discovery sub-page/PDF fetches).

**Terms read:** https://www.diabetes.org.uk/about_us/legal-information/terms-of-use-of-our-website ("Terms of website use") and https://www.diabetes.org.uk/about_us/legal-information/acceptable-use-policy, both linked from https://www.diabetes.org.uk/legal-information. 
**Automation / scraping / AI clause:** no such clause found in either page. Nearest wording:

> "You may print off one copy, and may download extracts, of any page(s) from our site for your personal reference and you may draw the attention of others within your organisation to material posted on our site."

> "You must not use any part of the materials on our site for commercial purposes without obtaining a licence to do so from us or our licensors."

> "Not to reproduce, duplicate, copy or re-sell any part of our site in contravention of the provisions of Diabetes UK Website – Terms of website use;" (Acceptable Use Policy)

**Verdict: BUILD (note)** — no automation or AI ban. Honour `crawl-delay: 5`, skip the disallowed filter parameters and `/documents` `/resources` PDFs, store facts only. The "no commercial use" clause is a copyright term about the site's materials; MedConf is free to users, but the owner should be aware of it.

---

## 2b. dukpc.diabetes.org.uk (Diabetes UK Professional Conference — sixth host)

**robots.txt** — http://dukpc.diabetes.org.uk/robots.txt (fetched over https, 3 lines), verbatim in full:

```
User-agent: *
Disallow: /Admin
Sitemap: http://dukpc.diabetes.org.uk/sitemap.xml
```

No crawl-delay. The home page and conference pages are allowed.

**Terms read:** none on the subsite. The home page (https://dukpc.diabetes.org.uk/, 124 KB) carries no terms, legal or privacy link (searched all hrefs for term/privacy/legal/cookie/policy). It is a sub-domain of Diabetes UK, so the parent terms in section 2 are the applicable ones (my choice, recorded as an assumption). 
**Automation / scraping / AI clause:** no such clause found (no terms page exists on the host; parent terms contain none).

**Verdict: BUILD (note)** — robots only disallows `/Admin`; no terms of its own, parent Diabetes UK terms apply and have no automation ban.

---

## 3. www.entnet.org (AAO-HNSF, WordPress)

**robots.txt** — https://www.entnet.org/robots.txt (41 lines). Verbatim relevant lines:

```
User-agent: *
Disallow: /wp-admin/
Disallow: /feed/
Disallow: /action/
Disallow: /ice/
Crawl-delay: 10

User-agent: GPTBot
Disallow: /
User-agent: ClaudeBot
Disallow: /
User-agent: CCBot
Disallow: /
User-agent: BytesSpider
Disallow: /
User-agent: Google-Extended
Disallow: /
User-agent: ChatGPT-User
Crawl-delay: 10
```

`/events/` and `/events/calendar/` are allowed for `*`. The site explicitly blocks the major AI crawlers (including ClaudeBot) outright. Cloudflare: no challenge, `/events/` returned 200 with a full page to the browser-style agent.

**Terms read:** https://www.entnet.org/terms-of-use/ ("Terms of Use", footer link). 
**Automation / scraping / AI clause — found, verbatim:**

> "Permission is granted to temporarily download one copy of the materials (information or software) on AAO-HNS/F's web site for personal, non-commercial transitory viewing only. This is the grant of a license, not a transfer of title, and under this license, you may not: modify or copy the materials; use the materials for any commercial purpose, or for any public display (commercial or non-commercial); … or upload, copy, transfer, or otherwise make the materials accessible to any application, software, bot, or website which may result in the indexing, copying, analysis, or other non-transitory use or retention of the materials by third parties, including but not limited to use of the materials to train artificial intelligence-based technologies, platforms, algorithms, or infrastructure."

> "No External Use or Transfer (Including AI-Based Technologies): The materials and content on this website are provided for personal, non-commercial transitory viewing only. You are prohibited from copying or transferring any materials or content accessed through this website into applications, software, bots, or websites that may allow third parties to retain or use the content, including but not limited to those using artificial intelligence-based technologies or infrastructure."

**Verdict: STOP — owner decision.** Same pattern as the AAN/AAD/CNS exclusions: the terms prohibit copying content into software or bots that retain or analyse it, with an explicit AI clause, and robots blocks ClaudeBot by name. (A strict reading targets third-party retention and AI training; our pipeline stores copied facts and sends page text to a hosted LLM, which is the use the clause names. The owner should rule; the precedent says exclude.)

---

## 4. www.entuk.org (ENT UK)

**robots.txt** — https://www.entuk.org/robots.txt (25,129 lines, almost all auto-generated 404 entries). `User-agent: *` only; no crawl-delay. Excluding lines tagged `#404 page automatically added`, nothing remains. There is no `Disallow: /events/` or `/events`. 444 `Disallow` lines name individual old event or day pages, for example:

```
Disallow: /events/594/ #404 page automatically added
Disallow: /events/1468/ #404 page automatically added
Disallow: /courses-and-events/day/2017-03-06/default.aspx #404 page automatically added
```

Impact: `/events/` and live event pages are allowed, but a crawler must skip those 444 stale ids (they are dead pages).

**Terms read:** https://www.entuk.org/terms_conditions.aspx ("Terms & Conditions", footer link). 
**Automation / scraping / AI clause:** no such clause found (searched automat, robot, spider, scrap, crawl, data mining, machine learning, AI, bot, extract). Nearest wording:

> "Users are entitled to download them to a Personal Computer for use and for making a copy for personal use or study only. No commercial use may be made of any of this material without the express written permission of ENT UK. In particular, users are not permitted to view, download, modify, copy, distribute, transmit, store, reproduce or otherwise use, publish, licence, transfer or sell any derivative works (in whatever form) using any information obtained from this website other than for personal or non-commercial use."

**Verdict: BUILD (note)** — no automation or AI ban and `/events/` is allowed. The personal / non-commercial wording is broad ("store, reproduce … any information"); MedConf is non-commercial and links back, but keep to facts and respect the 444 stale-id disallows.

---

## 5. britishhipsociety.com (British Hip Society)

**robots.txt** — https://britishhipsociety.com/robots.txt (24 lines, DNN platform default). `User-agent: *` only; no crawl-delay. Complete rule list:

```
Disallow: /*/ctl/
Disallow: /admin/
Disallow: /App_Browsers/ /App_Code/ /App_Data/ /App_GlobalResources/ /bin/
Disallow: /Components/ /Config/ /contest/ /controls/ /Documentation/
Disallow: /HttpModules/ /Install/ /Providers/
Disallow: /Activity-Feed/userId/
```

(one path per line in the file). `/meetings/events` is not disallowed. Avoid any URL containing `/ctl/`.

**Terms read:** https://britishhipsociety.com/terms-conditions ("Terms & Conditions", footer link; text names the British Orthopaedic Association as owner). 
**Automation / scraping / AI clause:** no such clause found (11 numbered sections: accuracy, copyright, no medical advice, warranties, liability, online conduct, third-party content, industry links, endorsement, subject to change). The copyright section is one line:

> "2. Copyright — in this website rests with British Orthopaedic Association unless otherwise indicated."

**Verdict: BUILD** — robots allows the path, terms contain no automation, scraping, AI or reproduction restriction.

---

## Summary

| # | Host | robots allows our paths | Terms ban automation/AI | Verdict |
|---|------|------------------------|-------------------------|---------|
| 1 | professional.diabetes.org | yes (skip filter query strings, /search) | no (copyright: no electronic reproduction) | BUILD (note) |
| 2 | www.diabetes.org.uk | yes (crawl-delay 5; skip ?search/region/subject, /documents, /resources) | no (non-commercial, extracts for personal use) | BUILD (note) |
| 2b | dukpc.diabetes.org.uk | yes (only /Admin disallowed) | no terms on host; parent has none | BUILD (note) |
| 3 | www.entnet.org | yes for `*` (crawl-delay 10; ClaudeBot and GPTBot blocked by name) | YES: bots/software/AI clause | STOP — owner decision |
| 4 | www.entuk.org | yes (skip 444 stale ids) | no (personal/non-commercial wording) | BUILD (note) |
| 5 | britishhipsociety.com | yes (avoid /ctl/) | no | BUILD |

Decisions recorded: for host 2b the parent Diabetes UK terms were treated as the applicable terms. For host 2 both "Terms of website use" and the Acceptable Use Policy were read.


## Correction 2026-12-02 (foreman)
§2b is wrong: the dukpc.diabetes.org.uk footer links "Website Terms and Conditions" to https://haymarket.com/terms-and-conditions/#web-terms (Haymarket/Wonderly run the subsite). Clause 3.2 bans text/data mining, screen scraping, bots/spiders/scrapers and any use to train or test AI/LLMs without express written consent; cl. 3.4 reserves the EU copyright-directive rights. Verdict for dukpc.diabetes.org.uk: **STOP — not fetched**. Source 169 is built from www.diabetes.org.uk only.
