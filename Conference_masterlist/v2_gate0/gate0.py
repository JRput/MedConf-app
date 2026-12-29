"""Masterlist v2 gate 0, read-only: from a GitHub runner, check robots.txt, plain access, page content and terms wording
for each candidate. No database, no model calls, no bot-challenge workarounds: a challenge is recorded and left alone.

  python gate0.py candidates.json results.json
"""
import concurrent.futures as cf, datetime as D, json, os, re, sys, time
from html import unescape
from urllib.parse import urljoin, urlparse
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "medconf-scraper"))
for k, v in {"SUPABASE_URL": "https://probe.invalid", "SUPABASE_KEY": "x", "KIMI_API_KEY": "x"}.items():
    os.environ.setdefault(k, v)
import httpx
import robots_gate
from extractors.http_fetch import DEFAULT_HEADERS

CHAL = re.compile(r"just a moment|attention required|verify(?:ing)? (?:that )?you are (?:a )?human|security verification|cf-chl|cdn-cgi/challenge|captcha-delivery|bot verification|request is being verified|access denied|incapsula|awswaf", re.I)
MONEY = re.compile(r"(?:£|€|US\$|A\$|NZ\$|C\$|\$|\b(?:GBP|EUR|USD|AUD|CAD|CHF|NZD|SGD)\b)\s?\d[\d,.]*|\b\d[\d,.]*\s?(?:£|€|GBP|EUR|USD|AUD|CAD|CHF)\b")
AI = ["ClaudeBot", "anthropic-ai", "GPTBot", "CCBot", "Google-Extended"]
TERMS_L = re.compile(r"terms|legal|conditions of use|website use|copyright|disclaimer|acceptable use", re.I)
TERMS_K = re.compile(r"[^.]{0,160}\b(?:scrap(?:e|ing|er)|crawl(?:er|ing)?|spiders?|robots?|bots?|data[- ]mining|machine learning|artificial intelligence|automated (?:means|system|tool|access|process)|harvest(?:ing)?)\b[^.]{0,160}", re.I)
PLAT = {"wordpress": "wp-content", "tribe_events": "tribe-events", "wix": "wixstatic", "squarespace": "squarespace", "drupal": "drupal", "wild_apricot": "wildapricot", "eventsair": "eventsair", "cvent": "cvent", "eventscribe": "eventscribe", "kenes": "kenes", "yourmembership": "yourmembership", "imis": "imis", "lightmedia": "lmsitestarter", "webflow": "webflow", "next": "__NEXT_DATA__", "hubspot": "hs-scripts", "elementor": "elementor", "eventbrite": "eventbrite.", "joomla": "joomla", "umbraco": "umbraco", "typo3": "typo3", "oxford_abstracts": "oxfordabstracts", "membershipworks":"membershipworks"}
MON = "January February March April May June July August September October November December".split()


def text_of(h):
    h = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1>", " ", h)
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", h))).strip()


def robots(url):
    o = robots_gate._origin(url)
    try:
        r = httpx.get(o + "/robots.txt", headers={"User-Agent": robots_gate._BROWSER_UA}, timeout=12, follow_redirects=True)
        st, body = r.status_code, r.text
    except Exception as e:
        return {"status": type(e).__name__, "allowed": None, "ai_block": []}
    if st != 200:
        return {"status": st, "allowed": True if st in (404, 410) else None, "ai_block": []}
    if "<html" in body[:600].lower():
        return {"status": "html", "allowed": True if "user-agent" not in body.lower() and not CHAL.search(body) else None, "ai_block": []}
    try:
        rules = robots_gate._Rules(body)
        return {"status": 200, "allowed": rules.can_fetch(robots_gate._user_agents(), url),
                "ai_block": [a for a in AI if any(a.lower() == x for g in rules.groups for x in g[0]) and not rules.can_fetch([a], url)]}
    except Exception as e:
        return {"status": "parse:" + type(e).__name__, "allowed": None, "ai_block": []}


def date_seen(t, iso):
    if not re.match(r"\d{4}-\d\d-\d\d$", iso or ""):
        return None
    d = D.date.fromisoformat(iso); m = MON[d.month - 1]
    ms = rf"(?:{m}|{m[:3]})\.?"
    rx = rf"\b0?{d.day}(?:st|nd|rd|th)?\b.{{0,28}}?\b{ms}.{{0,16}}?{d.year}|\b{ms}\s*0?{d.day}\b.{{0,28}}?{d.year}|{iso}|\b0?{d.day}[./]0?{d.month}[./]{d.year}|\b0?{d.month}/0?{d.day}/{d.year}"
    return bool(re.search(rx, t, re.I))


def describe(h, url, c):
    t = text_of(h); low = h.lower()
    ld = []
    for m in re.finditer(r'(?is)<script[^>]+ld\+json[^>]*>(.*?)</script>', h):
        ld += re.findall(r'"@type"\s*:\s*"?\[?"?(\w*Event)"', m[1])
    links = re.findall(r'(?is)<a\b[^>]*href=["\']([^"\'#]+)["\'][^>]*>(.*?)</a>', h)
    lt = [(urljoin(url, a), text_of(b)[:80]) for a, b in links]
    return {"len": len(h), "text": len(t), "title": text_of((re.search(r"(?is)<title[^>]*>(.*?)</title>", h) or [0, ""])[1])[:100],
            "challenge": bool(CHAL.search(h[:6000])) and len(t) < 3000, "shell": len(t) < 600,
            "money": len(MONEY.findall(t)), "money_ex": list(dict.fromkeys(m.group(0) for m in MONEY.finditer(t)))[:8], "tables": low.count("<table"),
            "money_tables": sum(1 for x in re.findall(r"(?is)<table.*?</table>", h) if MONEY.search(text_of(x))),
            "ld_events": len(ld), "platform": [k for k, v in PLAT.items() if v.lower() in low],
            "date_seen": date_seen(t, c.get("start")), "city_seen": (c["city"].split(",")[0].lower() in t.lower()) if c.get("city") else None,
            "years": {y: t.count(y) for y in ("2026", "2027", "2028")},
            "ics": bool(re.search(r"\.ics|ical=1|webcal:", low)), "rss": "application/rss+xml" in low,
            "fee_links": [x for x in dict.fromkeys(a for a, b in lt if re.search(r"\b(fees?|registration|register|rates?|tickets?|pricing)\b", b, re.I))][:6],
            "pdf_fee": [a for a, b in lt if ".pdf" in a.lower() and re.search(r"fee|rate|price|regist", a + b, re.I)][:3],
            }, [(a, b) for a, b in lt if TERMS_L.search(b) and a.startswith("http")]


def one(c):
    out = {"id": c["id"], "pages": {}}
    cl = httpx.Client(headers=dict(DEFAULT_HEADERS), timeout=25, follow_redirects=True)
    rob, terms, last = {}, [], {}
    for kind, urls in (("listing", [c["listing"]]), ("sample", c["sample"]), ("fees", c["fees"]), ("abstract", c["abstract"])):
        for u in urls:
            if u in last:
                out["pages"][kind] = {"same_as": last[u]}; continue
            last[u] = kind
            o = robots_gate._origin(u)
            r = robots(u)
            rob[o] = r
            p = {"url": u, "robots": r}
            out["pages"][kind] = p
            if r["allowed"] is False:
                p["fetch"] = "robots_disallowed"; continue
            time.sleep(1.5)
            try:
                resp = cl.get(u)
                p["fetch"], p["final"] = resp.status_code, str(resp.url)
                if "html" in resp.headers.get("content-type", "html"):
                    d, tl = describe(resp.text, p["final"], c)
                    p.update(d)
                    if kind == "listing": terms = tl
                else:
                    p["ctype"] = resp.headers.get("content-type")
                if resp.status_code in (401, 403, 429, 503): p["blocked"] = True
            except Exception as e:
                p["fetch"] = type(e).__name__
    host = urlparse(c["listing"]).netloc.replace("www.", "")
    terms = [t for t in terms if host.split(".")[-2] in urlparse(t[0]).netloc] or terms
    terms.sort(key=lambda t: 0 if re.search(r"terms|conditions", t[1], re.I) else 1)
    out["terms"] = []
    for u, label in list(dict.fromkeys(terms))[:2]:
        if ".pdf" in u.lower() or robots(u)["allowed"] is False:
            out["terms"].append({"url": u, "label": label, "read": False}); continue
        time.sleep(1.5)
        try:
            resp = cl.get(u); t = text_of(resp.text)
            out["terms"].append({"url": u, "label": label, "read": resp.status_code == 200, "len": len(t), "hits": [m.group(0).strip()[:320] for m in TERMS_K.finditer(t)][:5]})
        except Exception as e:
            out["terms"].append({"url": u, "label": label, "read": False, "err": type(e).__name__})
    li = out["pages"]["listing"]
    if "wordpress" in li.get("platform", []) and not li.get("blocked"):
        for name, path in (("tribe_api", "/wp-json/tribe/events/v1/events?per_page=1"),):
            o = robots_gate._origin(li["final"])
            if robots_gate.allowed(o + path):
                try:
                    r = cl.get(o + path); j = r.json() if r.status_code == 200 else {}
                    li[name] = j.get("total")
                except Exception: pass
    return out


def render(results, cands):
    """Second look with an ordinary headless browser, only for allowed pages whose plain copy was refused or near-empty."""
    from playwright.sync_api import sync_playwright
    by = {c["id"]: c for c in cands}
    with sync_playwright() as pw:
        b = pw.chromium.launch(); 
        for r in results:
            for kind, p in r["pages"].items():
                if "url" not in p or p["robots"]["allowed"] is False: continue
                if not (p.get("blocked") or p.get("shell") or p.get("challenge") or not isinstance(p.get("fetch"), int) or (kind == "fees" and not p.get("money"))
                        or (kind == "listing" and p.get("date_seen") is False)): continue
                ctx = b.new_context(); pg = ctx.new_page()
                try:
                    resp = pg.goto(p["url"], timeout=30000, wait_until="domcontentloaded"); pg.wait_for_timeout(5000)
                    d, _ = describe(pg.content(), pg.url, by[r["id"]])
                    p["browser"] = {"status": resp.status if resp else None, **{k: d[k] for k in ("title", "text", "challenge", "money", "money_ex", "money_tables", "date_seen", "city_seen", "years", "ld_events")}}
                except Exception as e:
                    p["browser"] = {"error": type(e).__name__}
                finally:
                    ctx.close()
        b.close()


if __name__ == "__main__":
    cands = json.load(open(sys.argv[1]))
    with cf.ThreadPoolExecutor(12) as ex:
        res = list(ex.map(one, cands))
    json.dump(res, open(sys.argv[2], "w"), ensure_ascii=False, indent=0)
    try: render(res, cands)
    finally: json.dump(res, open(sys.argv[2], "w"), ensure_ascii=False, indent=0)
    print(len(res), "candidates done")
