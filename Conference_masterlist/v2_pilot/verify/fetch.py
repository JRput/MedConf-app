"""Independent accuracy check, read-only: opens every public page in urls.txt in a real browser (robots.txt first, one page at a
time per site) and keeps the markup, so stored values can be compared with the page without using the scraper's readers."""
import asyncio, gzip, hashlib, json, os, re, sys, time
from urllib.parse import urlparse
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(H, "..", "..", "..", "medconf-scraper"))
for k, v in {"SUPABASE_URL": "https://probe.invalid", "SUPABASE_KEY": "x", "KIMI_API_KEY": "x"}.items(): os.environ.setdefault(k, v)
import robots_gate
from extractors import http_fetch
from playwright.async_api import async_playwright
index, out = json.load(open(os.path.join(H, "index.json"))) if os.path.exists(os.path.join(H, "index.json")) else {}, os.path.join(H, "pages"); os.makedirs(out, exist_ok=True)

RAW = os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), "RAW"))          # keep the ordinary request's pages whole
def slim(h): return re.sub(r"(?is)<script\b(?![^>]*json)[^>]*>.*?</script>|<style\b.*?</style>|<svg\b.*?</svg>|data:image/[^\"')]{400,}", "", h)

async def plain_only(u):                                          # the browser is refused: what the ordinary request gets
    code, body = await asyncio.to_thread(http_fetch._fetch_httpx, u, dict(http_fetch.DEFAULT_HEADERS), 30)
    if u.endswith(".pdf"):                                        # a PDF: its text
        import io, urllib.request, pypdf
        raw = await asyncio.to_thread(lambda: urllib.request.urlopen(urllib.request.Request(u, headers=dict(http_fetch.DEFAULT_HEADERS, **{"Accept-Encoding": "identity"})), timeout=30).read())
        body = "".join(f"<p>{ln}</p>\n" for pg in pypdf.PdfReader(io.BytesIO(raw)).pages for ln in (pg.extract_text() or "").split("\n"))
    if u.endswith(".docx"):                                       # a Word file: its text
        import io, urllib.request, zipfile
        raw = await asyncio.to_thread(lambda: urllib.request.urlopen(urllib.request.Request(u, headers=dict(http_fetch.DEFAULT_HEADERS, **{"Accept-Encoding": "identity"})), timeout=30).read())
        body = re.sub(r"(?!</p>)<[^>]+>", "", zipfile.ZipFile(io.BytesIO(raw)).read("word/document.xml").decode().replace("</w:p>", "</p>\n"))
    index[u]["plain"] = [code, len(body or ""), bool(http_fetch.looks_like_challenge(body))]
    if body:
        n = index[u]["file"] = hashlib.md5(u.encode()).hexdigest()[:12]
        for end in (".gz", ".plain.gz"):
            with gzip.GzipFile(os.path.join(out, n + end), "wb", mtime=0) as f: f.write((body if RAW else slim(body)).encode())

GATE = asyncio.Semaphore(14)                                        # more pages at once and the browser times out on most

async def site(b, urls):
    for u in urls: await one(b, u)

async def one(b, u):
    async with GATE:
      for u in [u]:
        try:
            if not await asyncio.to_thread(robots_gate.allowed, u): index[u] = {"status": "robots_disallowed"}; print(index[u], u); continue
            await asyncio.to_thread(robots_gate.pace, u)
            if re.search(r"(?i)\.(?:png|jpe?g|webp)$", u):         # a fee table published as a picture
                import urllib.request
                raw = await asyncio.to_thread(lambda: urllib.request.urlopen(urllib.request.Request(u, headers=dict(http_fetch.DEFAULT_HEADERS, **{"Accept-Encoding": "identity"})), timeout=30).read())
                n = hashlib.md5(u.encode()).hexdigest()[:12] + u[u.rindex("."):]; open(os.path.join(out, n), "wb").write(raw); index[u] = {"status": 200, "file": n}; print(index[u], u); continue
            c = await b.new_context(viewport={"width": 1300, "height": 1000}); p = await c.new_page()
            r = await p.goto(u.split("||")[0], timeout=40000, wait_until="domcontentloaded"); await p.wait_for_timeout(4500)
            marks = [t for t in u.split("||")[1:] if t.startswith("@")]          # @scroll: to the bottom, embedded frames kept; @raw: scripts kept
            if "@scroll" in marks:
                for _ in range(14): await p.mouse.wheel(0, 700); await p.wait_for_timeout(500)
                await p.wait_for_timeout(3000)
            for t in [t for t in u.split("||")[1:] if not t.startswith("@")]: await p.get_by_text(t.replace("+", " ")).first.click(timeout=9000); await p.wait_for_timeout(4500)   # "address||View+Details"
            n = hashlib.md5(u.encode()).hexdigest()[:12]
            with gzip.GzipFile(os.path.join(out, n + ".gz"), "wb", mtime=0) as f: 
                h = await p.content()
                if "@scroll" in marks:
                    for fr in p.frames[1:]: h += f"\n<!--FRAME {fr.url}-->\n" + await fr.content()
                f.write((h if "@raw" in marks else slim(h)).encode())
            with gzip.GzipFile(os.path.join(out, n + ".txt.gz"), "wb", mtime=0) as f: f.write((await p.inner_text("body")).encode())
            index[u] = {"status": r.status if r else None, "final": p.url, "file": n, "at": time.strftime("%FT%TZ", time.gmtime())}; await c.close()
            if "||" not in u:                                    # what the scraper's ordinary request gets: no scripts run
                code, body = await asyncio.to_thread(http_fetch._fetch_httpx, u, dict(http_fetch.DEFAULT_HEADERS), 30)
                index[u]["plain"] = [code, len(body or ""), bool(http_fetch.looks_like_challenge(body))]
                if index[u]["plain"][2]:                         # the site asks for a browser check: nothing of it is kept, however the browser got in
                    for end in (".gz", ".txt.gz"): os.path.exists(os.path.join(out, n + end)) and os.remove(os.path.join(out, n + end))
                    index[u].update(status="browser_check"); index[u].pop("file", None)
                elif body:
                    with gzip.GzipFile(os.path.join(out, n + ".plain.gz"), "wb", mtime=0) as f: f.write((body if RAW else slim(body)).encode())
            elif r and r.status in (403, 503):                     # does the scraper's ordinary page request get an answer?
                code, body = await asyncio.to_thread(http_fetch._fetch_httpx, u, dict(http_fetch.DEFAULT_HEADERS), 30)
                index[u]["plain"] = [code, len(body or ""), bool(http_fetch.looks_like_challenge(body))]
                if code == 200 and not index[u]["plain"][2]:
                    with gzip.GzipFile(os.path.join(out, n + ".plain.gz"), "wb", mtime=0) as f: f.write((body if RAW else slim(body)).encode())
        except Exception as e: index[u] = {"status": type(e).__name__, "why": str(e)[:160]}; await plain_only(u)
        print(index[u].get("status"), u, flush=True)

async def main():
    by = {}
    for u in open(os.path.join(H, "urls.txt")).read().split(): by.setdefault(urlparse(u).netloc.removeprefix("www."), []).append(u)
    async with async_playwright() as pw:
        b = await pw.chromium.launch(); await asyncio.gather(*(site(b, v) for v in by.values())); await b.close()
    json.dump(index, open(os.path.join(H, "index.json"), "w"), indent=0, sort_keys=True)
asyncio.run(main())
