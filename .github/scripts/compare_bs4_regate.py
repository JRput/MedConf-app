"""Test branch only: print every event whose save-gate decision differs with / without beautifulsoup4."""
import json, os, sys
from collections import Counter

root = sys.argv[1]


def load(path):
    out = {}
    if os.path.exists(path):
        for line in open(path):
            r = json.loads(line)
            out[r["id"]] = r
    return out


def amounts(ts):
    return "; ".join(f"{(t[0] or '')[:40]} {t[1]} {t[2]}" for t in ts or []) or "-"


total = Counter()
for run in ("50769654053", "52116944628", "52126016361"):
    a = load(os.path.join(root, f"regate-{run}-without_bs4", "results.jsonl"))
    b = load(os.path.join(root, f"regate-{run}-with_bs4", "results.jsonl"))
    orig = load(os.path.join(root, f"regate-{run}-with_bs4", "original.jsonl"))
    print(f"\n## run {run}: {len(a)} answers without bs4, {len(b)} with bs4")
    print("without:", dict(Counter(r.get('decision') for r in a.values())))
    print("with:   ", dict(Counter(r.get('decision') for r in b.values())))
    for i in sorted(set(a) & set(b)):
        da, db = a[i].get("decision"), b[i].get("decision")
        if da == db:
            continue
        total[(da, db)] += 1
        o = orig.get(i, {})
        print(f"- {i} [{b[i].get('source_id')}] {str(b[i].get('name'))[:60]}: original {o.get('decision')} | "
              f"without {da} -> with {db}")
        print(f"    stored then: {amounts(b[i].get('stored'))}")
        if db in ("would_save", "would_replace"):
            print(f"    with bs4 would save: {amounts(b[i].get('would_save'))}")
        print(f"    notes with bs4: {' / '.join(str(n)[:160] for n in (b[i].get('notes') or [])[:3])}")
print("\n## all runs: decision changes (without -> with)")
for (da, db), n in total.most_common():
    print(f"{n:4d}  {da} -> {db}")
