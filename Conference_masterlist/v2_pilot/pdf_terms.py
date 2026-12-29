"""Prints the lines of a site's terms PDF that speak about automated reading, copying or linking."""
import re, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "medconf-scraper"))
for k, v in {"SUPABASE_URL": "https://probe.invalid", "SUPABASE_KEY": "x", "KIMI_API_KEY": "x"}.items():
    os.environ.setdefault(k, v)
from extractors import discovery
for u in sys.argv[1:]:
    d = discovery._fetch_bytes(u, 20.0)
    t = re.sub(r"\s+", " ", discovery._pdf_text(d) if d else "")
    print(u, len(t))
    for m in re.finditer(r"(?i)[^.]{0,250}\b(?:scrap|crawl|robot|spider|bots?\b|data.?mining|artificial|machine learning|automated|systematic|database|commercial|link to|reproduc|personal use)[^.]{0,250}\.", t):
        print(" -", m.group(0).strip())
