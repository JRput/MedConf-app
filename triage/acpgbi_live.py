import json, os, sys, types
os.environ.update(SUPABASE_URL="https://probe.invalid", SUPABASE_KEY="x", KIMI_API_KEY="x")
sys.path.insert(0, "medconf-scraper")
from extractors.acpgbi import ACPGBIExtractor
S = ACPGBIExtractor.list_shells_override(types.SimpleNamespace(browser=None))
for s in S: print("SHELL " + json.dumps({k: str(v) for k, v in s.items() if v}, ensure_ascii=False)[:400])
print("TOTAL", len(S))
