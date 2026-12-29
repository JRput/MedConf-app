"""One-off, read-only check of society sites (no database, no secrets, no site changes).

Per site: robots.txt first; stop if it bars our reader or names AI crawlers as barred
for the whole site; then the home page, a terms page, and up to 4 event pages.
A refusal or a "verify you are human" page ends the visit: nothing is retried in another
guise. A page that is only an empty script shell is rendered once in a plain browser."""
import asyncio, datetime, json, logging, os, re, sys, types
from urllib.parse import urljoin, urlparse
import httpx
from bs4 import BeautifulSoup
sys.path.insert(0, "medconf-scraper")
sys.modules["logger"] = types.SimpleNamespace(logger=logging.getLogger("check"))  # the real one opens the database
from robots_gate import _Rules

UA = "Mozilla/5.0 (compatible; MedConfBot)"
US = ["MedConfBot", UA]
if os.environ.get("CHECK_UA"):      # the scraper's normal agent, used from the start (never swapped after a refusal)
    UA = os.environ["CHECK_UA"]
    US.append(UA)
VIA_BROWSER = os.environ.get("CHECK_BROWSER") == "1"   # open each page once in a plain browser
AI = ["ClaudeBot", "anthropic-ai", "Claude-Web", "GPTBot", "CCBot"]
CHAL = re.compile(r"just a moment|verify (that )?you are (a )?human|checking your browser|attention required|enable javascript and cookies|cf-chl|captcha-delivery|_incapsula_|sgcaptcha|access denied", re.I)
EV = re.compile(r"event|conferenc|congress|meeting|course|calendar|symposi|annual|\basm\b|agenda|kongress|2027", re.I)
BAD = re.compile(r"\.(pdf|docx?|jpe?g|png|zip|ics|mp4)(\?|$)|login|sign-?in|register|cart|privacy|cookie|past|previous|archive|mailto:|tel:|/20(1\d|2[0-5])/", re.I)
TERMS = re.compile(r"terms|conditions of use|legal notice|website use", re.I)
BAN = re.compile(r"[^.]{0,120}\b(scrap(e|ing)|spiders?|robots?|crawlers?|automated (means|tools?|systems?|process)|data[- ]mining|text and data mining|machine learning|artificial intelligence)\b[^.]{0,160}", re.I)
M = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*"
DATE = re.compile(rf"\b(?:\d{{1,2}}(?:st|nd|rd|th)?[\s,\-–to]*)?(?:\d{{1,2}}(?:st|nd|rd|th)?\s*(?:of\s+)?)?{M}\.?\s*(?:\d{{1,2}}(?:st|nd|rd|th)?)?[^\w]{{0,4}}(?:\d{{1,2}}(?:st|nd|rd|th)?)?,?\s*20(?:27|28)\b|\b\d{{1,2}}[./]\d{{1,2}}[./]20(?:27|28)\b|\b20(?:27|28)-\d\d-\d\d\b", re.I)

RSEM = asyncio.Semaphore(8)

class Stop(Exception):
    pass

class Site:
    def __init__(self, c, client, browser):
        self.c, self.cl, self.b, self.rules, self.delay = c, client, browser, {}, 1.5
    async def robots(self, url):
        p = urlparse(url); o = f"{p.scheme}://{p.netloc}"
        if o not in self.rules:
            try:
                r = await self.cl.get(o + "/robots.txt", follow_redirects=True)
            except Exception as e:
                raise Stop("unreachable", f"{type(e).__name__}: {str(e)[:90]}")
            t = r.text[:500_000]
            if r.status_code in (401, 403, 429, 202) or (r.status_code == 200 and CHAL.search(t[:20000]) and "user-agent" not in t.lower()):
                raise Stop("blocked", f"robots.txt {r.status_code}")
            if r.status_code >= 500:
                raise Stop("unreachable", f"robots.txt {r.status_code}")
            is_txt = r.status_code == 200 and "user-agent" in t.lower() and "<html" not in t[:500].lower()
            self.rules[o] = _Rules(t) if is_txt else None
            if is_txt:
                self.delay = max(self.delay, self.rules[o].crawl_delay(US) or 0)
            await asyncio.sleep(1)
        ru = self.rules[o]
        if ru:
            if not ru.can_fetch(US, url):
                raise Stop("robots_bars_us", urlparse(url).path or "/")
            named = [a for a in AI if any(a.lower() == x for g in ru.groups for x in g[0]) and not ru.can_fetch([a], url)]
            if named:
                raise Stop("robots_bars_ai", ", ".join(named))
        if self.delay > 30:
            raise Stop("slow_crawl_delay", str(self.delay))
    async def get_browser(self, url):
        await self.robots(url)
        ctx = await self.b.new_context(user_agent=UA, locale="en-GB")
        try:
            pg = await ctx.new_page()
            r = await pg.goto(url, timeout=30000, wait_until="domcontentloaded")
            await pg.wait_for_timeout(4000)
            html, final, code = await pg.content(), pg.url, r.status if r else 0
        except Exception as e:
            raise Stop("unreachable", f"{type(e).__name__}: {str(e)[:90]}")
        finally:
            await ctx.close()
        await asyncio.sleep(self.delay)
        await self.robots(final)
        if code in (401, 403, 429, 202, 503) or (CHAL.search(html[:20000]) and len(text(html)) < 1500):
            raise Stop("blocked", f"page {code}")
        if code >= 400:
            raise Stop("http_error", str(code))
        return final, html, True
    async def get(self, url):
        if VIA_BROWSER:
            return await self.get_browser(url)
        for _ in range(6):
            await self.robots(url)
            try:
                r = await self.cl.get(url)
            except Exception as e:
                raise Stop("unreachable", f"{type(e).__name__}: {str(e)[:90]}")
            await asyncio.sleep(self.delay)
            if r.is_redirect:
                url = urljoin(url, r.headers.get("location", "")); continue
            break
        else:
            raise Stop("unreachable", "redirect loop")
        if r.status_code in (401, 403, 429, 202, 503) or (CHAL.search(r.text[:20000]) and len(text(r.text)) < 1500):
            raise Stop("blocked", f"{r.status_code}")
        if r.status_code >= 400:
            raise Stop("http_error", str(r.status_code))
        html, rendered = r.text, False
        if len(text(html)) < 400 and "<script" in html.lower():
            async with RSEM:
                html, rendered = await self.render(url) or html, True
            if CHAL.search(html[:20000]) and len(text(html)) < 1500:
                raise Stop("blocked", "challenge page")
        return url, html, rendered
    async def render(self, url):
        ctx = await self.b.new_context(user_agent=UA)
        try:
            pg = await ctx.new_page()
            await pg.goto(url, timeout=30000, wait_until="domcontentloaded")
            await pg.wait_for_timeout(5000)
            return await pg.content()
        except Exception:
            return None
        finally:
            await ctx.close()

def text(html):
    s = BeautifulSoup(html, "html.parser")
    for t in s(["script", "style", "noscript"]):
        t.decompose()
    return re.sub(r"\s+", " ", s.get_text(" "))

def base(u):
    h = (urlparse(u).hostname or "").removeprefix("www.").split(".")
    return ".".join(h[-3:] if len(h) > 2 and len(h[-2]) <= 3 else h[-2:])

def dates(t):
    out = []
    for m in DATE.finditer(t):
        s = re.sub(r"\S+@\S+", "[email]", t[max(0, m.start() - 110):m.end() + 60]).strip()
        out.append({"date": m.group(0).strip(), "context": s})
        if len(out) >= 6: break
    return out

async def check(c, client, browser):
    s = Site(c, client, browser)
    o = {"id": c["id"], "name": c["name"], "url": c["url"], "status": "ok", "pages": [], "terms": None, "offsite": []}
    try:
        try:
            u, h, rend = await s.get(c["url"])
        except Stop as e:
            root = "{0.scheme}://{0.netloc}/".format(urlparse(c["url"]))
            if e.args[0] != "http_error" or root == c["url"]: raise
            o["first_url_error"] = e.args[1]
            u, h, rend = await s.get(root)
        o["final_url"] = u
        t = text(h); o["title"] = (re.search(r"<title[^>]*>(.*?)</title>", h, re.S | re.I) or [0, ""])[1].strip()[:120]
        o["pages"].append({"url": u, "chars": len(t), "rendered": rend, "dates": dates(t)})
        links, tl = {}, None
        for a in BeautifulSoup(h, "html.parser")("a", href=True):
            try: L = urljoin(u, a["href"]).split("#")[0]
            except ValueError: continue
            lab = a.get_text(" ", strip=True)[:100]
            if not L.startswith("http"): continue
            if base(L) == base(u):
                if tl is None and TERMS.search(lab + " " + urlparse(L).path): tl = L
                hit = lab + " " + urlparse(L).path
                if EV.search(hit) and not BAD.search(hit) and L.rstrip("/") != u.rstrip("/"):
                    sc = 3 * ("2027" in hit) + 2 * bool(re.search(r"upcoming|events?\b|calendar", hit, re.I)) + bool(re.search(r"annual|congress|conference", hit, re.I))
                    links[L] = max(sc, links.get(L, 0))
            elif "2027" in lab + L and len(o["offsite"]) < 5:
                o["offsite"].append({"url": L, "label": lab})
        if tl:
            try:
                _, th, _ = await s.get(tl)
                m = [x.group(0).strip()[:300] for x in BAN.finditer(text(th))][:3]
                o["terms"] = {"url": tl, "mentions": m}
                if any(re.search(r"\b(not|prohibit\w*|without|forbid\w*|may not|must not)\b", x, re.I) for x in m):
                    raise Stop("terms_to_check", tl)
            except Stop as e:
                if e.args[0] in ("terms_to_check", "blocked"): raise
                o["terms"] = {"url": tl, "error": list(e.args)}
        for L in sorted(links, key=lambda k: (-links[k], len(k)))[:4]:
            try:
                pu, ph, pr = await s.get(L)
                pt = text(ph); o["pages"].append({"url": pu, "chars": len(pt), "rendered": pr, "dates": dates(pt)})
            except Stop as e:
                o["pages"].append({"url": L, "error": list(e.args)})
                if e.args[0] in ("blocked", "unreachable", "robots_bars_ai"): break
        o["result"] = "dates_found" if any(p.get("dates") for p in o["pages"]) else "no_2027_dates"
    except Stop as e:
        o["status"], o["reason"] = e.args[0], e.args[1]
    except Exception as e:
        o["status"], o["reason"] = "check_error", type(e).__name__
    return o

def variants(u):
    """The same address with and without www, then plain http: ordinary spelling differences, not a disguise."""
    p = urlparse(u); h = p.netloc
    alt = h[4:] if h.startswith("www.") else "www." + h
    return [f"https://{alt}/", f"http://{h}/", f"http://{alt}/"]

async def check_all(c, cl, b):
    r = await check(c, cl, b)
    tried = []
    if r["status"] == "unreachable" and os.environ.get("CHECK_VARIANTS"):
        for v in variants(c["url"]):
            tried.append([v, r["reason"]])
            r = {**await check({**c, "url": v}, cl, b), "tried": tried}
            if r["status"] != "unreachable": break
    return r

async def run(inp, outp):
    from playwright.async_api import async_playwright
    C = json.load(open(inp)); res = []; sem = asyncio.Semaphore(30)
    async with async_playwright() as p, httpx.AsyncClient(timeout=20, headers={"User-Agent": UA, "Accept": "text/html,*/*;q=0.8", "Accept-Language": "en-GB,en;q=0.9"}) as cl:
        b = await p.chromium.launch(executable_path=os.environ.get("CHROME") or None)
        async def one(c):
            async with sem:
                try: r = await asyncio.wait_for(check_all(c, cl, b), 240)
                except asyncio.TimeoutError: r = {**c, "status": "check_error", "reason": "time limit"}
                res.append(r); print("RESULT " + json.dumps(r, ensure_ascii=False), flush=True)
        await asyncio.gather(*map(one, C))
        await b.close()
    json.dump({"at": datetime.datetime.utcnow().isoformat(), "results": res}, open(outp, "w"), ensure_ascii=False, indent=1)
    import collections
    print(collections.Counter((r["status"], r.get("result")) for r in res))
if __name__ == "__main__":
    asyncio.run(run(*sys.argv[1:3]))
