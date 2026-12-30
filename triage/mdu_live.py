import json, os, sys
os.environ.update(SUPABASE_URL="https://probe.supabase.co", SUPABASE_KEY="eyJhbGciOiJIUzI1NiJ9.eyJyb2xlIjoieCJ9.c2ln", KIMI_API_KEY="x")
sys.path.insert(0, "medconf-scraper")
from browser import BrowserController
from extractors import themdu as m
b = BrowserController(); b.launch()
x = m.MDUExtractor.__new__(m.MDUExtractor); x.browser = b
S = x.list_shells_override() or []
for s in S: print("SHELL", s["start_date"], s["title"], s["booking_url"])
print("TOTAL", len(S))
for n, s in enumerate(S):
    b.navigate(s["booking_url"]); d = x.extract_detail(b.page, s, lambda p: None)
    d["description"] = (d.get("description") or "")[:90]
    print("DETAIL " + json.dumps(d, ensure_ascii=False))
    h = b.page.evaluate("()=>[...document.querySelectorAll('.course-booking-section')].map(e=>e.outerHTML.replace(/\\s+/g,' ').slice(0,1100))")
    L = b.page.evaluate("()=>{const e=document.querySelector('.location-price');return e?e.innerText:''}")
    print("SUMMARY", L.replace("\n", " "), "| SECTIONS", len(h))
    if "in-person" in L.lower(): print("HTML", h[:1])
