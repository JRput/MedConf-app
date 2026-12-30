"""Read-only: for every new event stored WITHOUT prices, open its page, booking page and organiser page and every link there that
sounds like registration, tickets or fees, and note each line with an amount. Finds price pages that no map names. robots.txt and
human-check hosts are respected, one page at a time per site; nothing is saved to the database."""
import asyncio, json, os, re, sys, time
from urllib.parse import urljoin, urlparse
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(H, "..", "..", "..", "medconf-scraper"))
for k, v in {"SUPABASE_URL": "https://probe.invalid", "SUPABASE_KEY": "x", "KIMI_API_KEY": "x"}.items(): os.environ.setdefault(k, v)
import robots_gate
from extractors import http_fetch
from extractors.base import HUMAN_CHECK_HOSTS
from playwright.async_api import async_playwright
E = json.load(open(os.path.join(H, "survey_in.json")))
WORD = re.compile(r"(?i)regist|book(?:ing| now| here| your| a place| online)|\bbook\b|ticket|\bfees?\b|pric(?:e|ing)|\brates?\b|delegate|enrol|sign ?up|attend\b")
NOT = re.compile(r"(?i)mailto:|tel:|javascript:|facebook|twitter|//x\.com|linkedin|instagram|youtube|membership|/login|sign-?in|account|guidebook|handbook|hotel|accommod|facebook|sponsor|exhibit|privacy|cookie|register-of-charities|calendar\.google|outlook\.|\.(?:ics|jpg|png|zip)(?:$|\?)")
MONEY = re.compile(r"(?:[£€$]|\b(?:GBP|EUR|USD|AUD|CAD|CHF|SGD|HKD)\b) ?\d[\d.,]*|\d[\d.,]* ?(?:[£€]|\b(?:GBP|EUR|USD|AUD|CAD|CHF|SGD|HKD)\b)")
cache, locks, end = {}, {}, time.time() + 32 * 60

async def load(b, u):
    u = u.split("#")[0]; host = urlparse(u).netloc.removeprefix("www.")
    async with locks.setdefault(host, asyncio.Lock()):
        if u in cache: return cache[u]
        if any(host == h or host.endswith("." + h) for h in HUMAN_CHECK_HOSTS): cache[u] = {"why": "human check host"}; return cache[u]
        if time.time() > end: return {"why": "out of time"}
        try:
            if not await asyncio.to_thread(robots_gate.allowed, u): cache[u] = {"why": "robots"}; return cache[u]
            await asyncio.to_thread(robots_gate.pace, u)
            c = await b.new_context(user_agent=http_fetch.DEFAULT_USER_AGENT, viewport={"width": 1300, "height": 1000})
            try:
                p = await c.new_page(); r = await p.goto(u, timeout=35000, wait_until="domcontentloaded"); await p.wait_for_timeout(4000)
                h = await p.content()
                if http_fetch.looks_like_challenge(h): cache[u] = {"why": "human check"}; return cache[u]
                t = await p.evaluate("document.body ? document.body.textContent && document.body.innerText : ''")
                links = await p.evaluate("[...document.querySelectorAll('a[href]')].map(a => [(a.innerText || a.title || '').trim().slice(0, 90), a.href])")
                L = [x.strip() for x in t.split("\n") if x.strip()]
                money = [" | ".join(L[max(0, i - 1):i + 1])[:220] for i, x in enumerate(L) if MONEY.search(x)]
                cache[u] = {"status": r.status if r else None, "final": p.url, "money": money[:60], "links": links, "words": len(t.split()),
                            "abstract": [x[:200] for x in L if re.search(r"(?i)abstract|submission", x) and re.search(r"20(?:26|27)|January|February|March|April|closed|open", x)][:12]}
            finally: await c.close()
        except Exception as e: cache[u] = {"why": f"{type(e).__name__}: {str(e)[:100]}"}
        return cache[u]

async def event(b, sem, e):
    async with sem:
        seen, todo, out = set(), [(u.split("#")[0], 0, "own page") for u in dict.fromkeys(x for x in (e["u"], e["b"], e["o"]) if x and x.startswith("http"))], []
        while todo and len(seen) < 12:
            u, depth, label = todo.pop(0)
            if u in seen: continue
            seen.add(u); g = await load(b, u); out.append({"url": u, "via": label, **{k: v for k, v in g.items() if k != "links"}})
            if depth < 2 and g.get("links"):
                own = [(t, h.split("#")[0]) for t, h in g["links"] if h.startswith("http") and (WORD.search(t) or WORD.search(urlparse(h).path)) and not NOT.search(h) and not NOT.search(t)]
                for t, h in list(dict.fromkeys(own))[:8 if depth == 0 else 4]: todo.append((h, depth + 1, t[:60]))
        e["pages"] = out; print(e["s"], e["n"][:60], len(out), sum(len(x.get("money") or []) for x in out), flush=True)

async def main():
    async with async_playwright() as pw:
        b = await pw.chromium.launch(); sem = asyncio.Semaphore(14)
        await asyncio.gather(*(event(b, sem, e) for e in E)); await b.close()
    json.dump(E, open(os.path.join(H, "survey_out.json"), "w"), indent=0)
asyncio.run(main())
