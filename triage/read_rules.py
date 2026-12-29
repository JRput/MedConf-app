"""Reads robots.txt only (no pages) and prints what it says to AI crawlers and to everyone."""
import logging, sys, types
from concurrent.futures import ThreadPoolExecutor
import httpx
sys.path.insert(0, "medconf-scraper")
sys.modules["logger"] = types.SimpleNamespace(logger=logging.getLogger("check"))
from robots_gate import _Rules
UA = "Mozilla/5.0 (compatible; MedConfBot)"
AI = ["ClaudeBot", "anthropic-ai", "GPTBot", "CCBot"]
S = ["https://abcd.care/events", "https://bts.org.uk/events-meetings/upcoming-bts-events/", "https://www.apagbi.org.uk/events/listing",
     "https://www.oaa-anaes.ac.uk/events/overview", "https://www.som.org.uk/events", "https://www.asme.org.uk/events/", "https://iaem.ie/professional/asm2027/",
     "https://www.bnms.org.uk/events", "https://www.baoms.org.uk/education/events_and_courses", "https://britishendodonticsociety.org.uk/events/",
     "https://www.medicaleducators.org/", "https://www.spoms.org.uk/", "https://medtribe.com/courses",
     "https://www.iasociety.org/events", "https://www.acog.org/", "https://www.bsped.org.uk/", "https://www.arvo.org/", "https://professional.heart.org/en/meetings",
     "https://www.uscap.org/", "https://baskonline.com/", "https://www.endocrinology.org/events/", "https://www.biasp.org/", "https://www.aao.org/annual-meeting"]
def one(u):
    o = "/".join(u.split("/")[:3])
    try:
        r = httpx.get(o + "/robots.txt", headers={"User-Agent": UA}, follow_redirects=True, timeout=20)
    except Exception as e:
        return f"== {u}\n  unreachable {type(e).__name__}"
    t = r.text
    if r.status_code != 200 or "user-agent" not in t.lower():
        return f"== {u}\n  status {r.status_code}, no rules file seen"
    ru = _Rules(t)
    named = [a for a in AI if any(a.lower() == x for g in ru.groups for x in g[0])]
    notes = [l.strip()[:220] for l in t.splitlines() if l.lstrip().startswith("#") or l.lower().startswith("content-signal")][:12]
    return (f"== {u}\n  size {len(t)}  ordinary reader allowed: {ru.can_fetch(['MedConfBot', UA], u)}\n"
            f"  named AI crawlers: {named}  barred here: {[a for a in named if not ru.can_fetch([a], u)]}\n  notes: {notes}")
with ThreadPoolExecutor(12) as ex:
    print("\n".join(ex.map(one, S)))
