"""Masterlist v2 pilot, read-only: open the URLs in urls.txt once from a GitHub runner (robots.txt first, paced) and keep the
page markup so the readers can be built and tested. A refusal or human check is recorded and left alone. No database, no
secrets, no model calls.   python capture.py urls.txt pages/     A line may be "RENDER <url>" (needs a real browser)."""
import concurrent.futures as cf, gzip, hashlib, json, os, re, sys, time
from urllib.parse import urlparse
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "medconf-scraper"))
for k, v in {"SUPABASE_URL": "https://probe.invalid", "SUPABASE_KEY": "x", "KIMI_API_KEY": "x"}.items():
    os.environ.setdefault(k, v)
import httpx, robots_gate
from extractors.http_fetch import DEFAULT_HEADERS

src, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
idx_path = os.path.join(out, "index.json")
index = json.load(open(idx_path)) if os.path.exists(idx_path) else {}
todo = [l.split("#!")[0].strip() for l in open(src) if l.strip() and not l.startswith("#")]
todo = [u for u in todo if u.replace("RENDER ", "") not in index or u.startswith("RENDER ") and not index[u[7:]].get("rendered")]


def slim(h):
    h = re.sub(r"(?is)<script\b(?![^>]*(?:ld\+json|application/json|__NEXT_DATA__))[^>]*>.*?</script>|<style\b.*?</style>|<svg\b.*?</svg>", "", h)
    return re.sub(r"data:image/[^\"')]{400,}", "data:image/x", h)


def save(url, status, final, body, rendered=False):
    name = hashlib.md5(url.encode()).hexdigest()[:12] + ".gz"
    with gzip.GzipFile(os.path.join(out, name), "wb", mtime=0) as f:
        f.write(slim(body).encode())
    index[url] = {"file": name, "status": status, "final": final, "len": len(body), "rendered": rendered}


def host_batch(urls):
    cl = httpx.Client(headers=dict(DEFAULT_HEADERS), timeout=30, follow_redirects=True)
    for u in urls:
        if not robots_gate.allowed(u):
            index[u] = {"status": "robots_disallowed"}; continue
        robots_gate.pace(u); time.sleep(1.2)
        try:
            r = cl.get(u)
            if re.search("pdf|image", r.headers.get("content-type", "")):
                index[u] = {"status": r.status_code, "final": str(r.url), "ctype": r.headers["content-type"], "len": len(r.content)}
            else:
                save(u, r.status_code, str(r.url), r.text)
        except Exception as e:
            index[u] = {"status": type(e).__name__}


by = {}
for u in todo:
    if not u.startswith("RENDER "): by.setdefault(urlparse(u).netloc, []).append(u)
with cf.ThreadPoolExecutor(12) as ex: list(ex.map(host_batch, by.values()))
ren = [u[7:] for u in todo if u.startswith("RENDER ")]
if ren:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        for u in ren:
            if not robots_gate.allowed(u):
                index[u] = {"status": "robots_disallowed"}; continue
            pg = b.new_context().new_page()
            try:
                r = pg.goto(u, timeout=30000, wait_until="domcontentloaded"); pg.wait_for_timeout(4000)
                save(u, r.status if r else None, pg.url, pg.content(), True)
            except Exception as e: index[u] = {"status": type(e).__name__}
            pg.context.close()
        b.close()
json.dump(index, open(idx_path, "w"), indent=0, sort_keys=True)
for u in todo: print(index[u.replace("RENDER ", "")].get("status"), index[u.replace("RENDER ", "")].get("len"), u)
