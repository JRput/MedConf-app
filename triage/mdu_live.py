import os, re, sys, types
os.environ.update(SUPABASE_URL="https://probe.supabase.co", SUPABASE_KEY="eyJhbGciOiJIUzI1NiJ9.eyJyb2xlIjoieCJ9.c2ln", KIMI_API_KEY="x")
sys.path.insert(0, "medconf-scraper")
from browser import BrowserController
from extractors import sam as m
b = BrowserController(); b.launch()
x = m.SamExtractor.__new__(m.SamExtractor); x.browser = b
for p in m._LISTINGS:
    for n in (1, 2):
        try: r = b.page.goto(m._ROOT + p, wait_until="load", timeout=30000); st = r.status if r else None
        except Exception as e: st = type(e).__name__
        h = b.page.content(); links = list(dict.fromkeys(m._EVENT_HREF_RE.findall(h)))
        t = " ".join(b.page.inner_text("body").split())
        print("LIST", p, "try", n, "status", st, "url", b.page.url, "chars", len(h), "events", len(links), "| title", b.page.title())
        if n == 1:
            for u in links: print("   EV", u.split("/")[-2])
            print("   PAGERS", sorted(set(re.findall(r'href="([^"]*(?:pno=|/page/\d|paged=|page=)[^"]*)"', h)))[:8])
            print("   CATS", sorted(set(re.findall(r'href="([^"]*/events/categories/[^"]*)"', h)))[:12])
            print("   TEXT", t[:200], "...", t[-900:-500])
        b.page.wait_for_timeout(3000)
