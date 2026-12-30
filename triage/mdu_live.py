import os, sys
os.environ.update(SUPABASE_URL="https://probe.supabase.co", SUPABASE_KEY="eyJhbGciOiJIUzI1NiJ9.eyJyb2xlIjoieCJ9.c2ln", KIMI_API_KEY="x")
sys.path.insert(0, "medconf-scraper")
from browser import BrowserController
from extractors import sam as m
b = BrowserController(); b.launch()
# one visit each, half a minute apart, stop at the first refusal
for p in ["/events/categories/famus/", "/events/categories/other-events/", "/sam-events/"]:
    r = b.page.goto(m._ROOT + p, wait_until="load", timeout=30000); h = b.page.content()
    print("LIST", p, r.status, "retry-after", r.headers.get("retry-after"), "events", len(set(m._EVENT_HREF_RE.findall(h))), b.page.title())
    if r.status != 200: break
    b.page.wait_for_timeout(30000)
