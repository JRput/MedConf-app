import json, os, re, sys
os.environ.update(SUPABASE_URL="https://probe.supabase.co", SUPABASE_KEY="eyJhbGciOiJIUzI1NiJ9.eyJyb2xlIjoieCJ9.c2ln", KIMI_API_KEY="x")
sys.path.insert(0, "medconf-scraper")
from urllib.parse import urljoin
from browser import BrowserController
from extractors import themdu as m
b = BrowserController()
for f in ("start", "launch", "__enter__"):
    if getattr(b, "page", None) is None and hasattr(b, f): getattr(b, f)()
x = m.MDUExtractor.__new__(m.MDUExtractor)
p = x._fetch_search_payload(b) or {}
C = [r for r in p.get("results", []) if (r.get("parent") or "").lower() == "course"]
print("TOP", {k: (v if not isinstance(v, (list, dict)) else type(v).__name__) for k, v in p.items()})
for r in C: print("COURSE " + json.dumps({k: str(v)[:160] for k, v in r.items()}, ensure_ascii=False))
for r in C[:4]:
    b.navigate(urljoin(m.BASE, r.get("url") or "")); b.page.wait_for_timeout(4000)
    t = " ".join((b.page.inner_text("body") or "").split())
    i = [q.start() for q in re.finditer(r"20(26|27)|[Nn]o dates|[Bb]ook", t)]
    print("PAGE", r.get("url"), "|", " ## ".join(t[max(0, k-90):k+110] for k in i[:7]))
