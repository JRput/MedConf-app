"""Read-only: the terms pages of the usable societies, the 6 UK societies' event pages, and ACPGBI's listing with the fix."""
import asyncio, json, re, sys
from urllib.parse import urljoin, urlparse
import httpx
from bs4 import BeautifulSoup
sys.path.insert(0, "triage")
import check_sites as k
LINK = re.compile(r"\bterms|conditions of use|legal|disclaimer|copyright|website use|acceptable use|site policy|imprint", re.I)
SKIP = re.compile(r"privacy|cookie|\.(docx?|zip)(\?|$)|booking|refund|membership terms", re.I)
GUESS = ["/terms", "/terms-of-use", "/terms-and-conditions", "/disclaimer"]
KEY = re.compile(r"[^.]{0,260}\b(scrap\w*|spiders?|robots?|crawl\w*|bots?|automated|automatic(ally)?|data[- ]?mining|text and data|machine learning|artificial intelligence|\bAI\b|systematic\w*|databases?|reproduc\w*|republish\w*|commercial (use|purpose)\w*)\b[^.]{0,260}\.?", re.I)
UK = {"MC2-R049": ["https://actacc.org/education/meetings-calendar", "https://actacc.org/asm"], "MC2-R050": ["https://naccs.org.uk/event/naccs-annual-scientific-meeting-2027/", "https://naccs.org.uk/event/neurological-disease-and-anaesthesia-2027/"],
      "MC2-R055": ["https://www.bostaa.ac.uk/Upcoming"], "MC2-R032": ["https://www.pedsig.co.uk/pages/32-events"], "MC2-R033": ["https://www.pmha-uk.org/annual-conference"],
      "MC2-R064": ["https://intpros.org/news-calendar/events/pros-2027-conference/"]}
async def one(c, cl, b):
    s = k.Site(c, cl, b); o = {"id": c["id"], "name": c["name"], "terms": [], "events": []}
    try:
        u, h, _ = await s.get(c["url"])
        L = []
        for a in BeautifulSoup(h, "html.parser")("a", href=True):
            try: x = urljoin(u, a["href"]).split("#")[0]
            except ValueError: continue
            t = a.get_text(" ", strip=True)
            if x.startswith("http") and LINK.search(t + " " + urlparse(x).path) and not SKIP.search(t + " " + x) and len(t) < 60 and k.base(x) == k.base(u) and x not in L: L.append(x)
        root = "{0.scheme}://{0.netloc}".format(urlparse(u))
        o["linked"] = len(L)
        for x in (L[:4] or [root + g for g in GUESS]):
            try:
                tu, th, _ = await s.get(x); t = k.text(th)
                if tu.rstrip("/") == u.rstrip("/"): continue
                o["terms"].append({"url": tu, "chars": len(t), "hits": list(dict.fromkeys(m.group(0).strip()[:520] for m in KEY.finditer(t)))[:9]})
            except k.Stop as e: o["terms"].append({"url": x, "error": list(e.args)})
        for x in UK.get(c["id"], []):
            try:
                eu, eh, _ = await s.get(x); t = re.sub(r"\S+@\S+", "[email]", k.text(eh))
                i = max(0, (re.search("2027", t) or re.match("", t)).start() - 500); o["events"].append({"url": eu, "text": t[i:i + 2600]})
            except k.Stop as e: o["events"].append({"url": x, "error": list(e.args)})
    except k.Stop as e: o["stop"] = list(e.args)
    except Exception as e: o["stop"] = ["error", type(e).__name__]
    return o
async def main():
    from playwright.async_api import async_playwright
    C = json.load(open("triage/terms.json")); sem = asyncio.Semaphore(25)
    async with async_playwright() as p, httpx.AsyncClient(timeout=20, headers={"User-Agent": k.UA, "Accept": "text/html,*/*;q=0.8"}) as cl:
        b = await p.chromium.launch()
        async def go(c):
            async with sem:
                try: r = await asyncio.wait_for(one(c, cl, b), 150)
                except asyncio.TimeoutError: r = {"id": c["id"], "name": c["name"], "stop": ["time limit"]}
                print("RESULT " + json.dumps(r, ensure_ascii=False), flush=True)
        await asyncio.gather(*map(go, C)); await b.close()
asyncio.run(main())
