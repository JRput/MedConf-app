"""
fetch_fx_rates.py

Weekly job (refresh-fx-rates.yml). Downloads the ECB daily euro reference rates and upserts
GBP-per-unit rates into public.fx_rates for every ECB currency plus GBP = 1.

    rate_to_gbp[X] = (1 / EUR_to_X) / (1 / EUR_to_GBP)      EUR = 1 / EUR_to_GBP GBP

Validates before writing (GBP present, all rates > 0, USD/GBP in 0.4-1.5, EUR/GBP in 0.6-1.2); on any failure exits
non-zero WITHOUT writing. `--dry-run` prints the table and writes nothing.
"""
import argparse
import os
import sys
import urllib.request
import xml.etree.ElementTree as ET
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, Tuple

ECB_URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
USD_SANITY = (Decimal("0.4"), Decimal("1.5"))
EUR_SANITY = (Decimal("0.6"), Decimal("1.2"))      # GBP per 1 EUR
MAX_BYTES = 1_000_000                              # the ECB daily file is ~2 KB
_Q = Decimal("0.00000001")


def fetch_xml(url: str = ECB_URL) -> bytes:
    # no custom User-Agent: any change of identity toward a third party is an owner decision (urllib's default is used)
    with urllib.request.urlopen(url, timeout=30) as r:
        return r.read(MAX_BYTES)


def parse_ecb(xml_bytes: bytes) -> Tuple[str, Dict[str, Decimal]]:
    """Return (date, {currency: units of currency per 1 EUR}) with EUR = 1 included."""
    root = ET.fromstring(xml_bytes)
    cubes = [e for e in root.iter() if e.tag.endswith("Cube") and "time" in e.attrib]
    if not cubes:
        raise ValueError("no dated Cube in ECB XML")
    day = cubes[0].attrib["time"]
    eur_to: Dict[str, Decimal] = {"EUR": Decimal(1)}
    for c in cubes[0]:
        if "currency" in c.attrib and "rate" in c.attrib:
            eur_to[c.attrib["currency"]] = Decimal(c.attrib["rate"])
    return day, eur_to


def to_gbp_rates(eur_to: Dict[str, Decimal]) -> Dict[str, Decimal]:
    if "GBP" not in eur_to:
        raise ValueError("GBP missing from ECB rates")
    for cur, r in eur_to.items():
        if r <= 0:
            raise ValueError(f"non-positive ECB rate for {cur}")
    gbp = eur_to["GBP"]
    out = {cur: ((Decimal(1) / r) / (Decimal(1) / gbp)).quantize(_Q, ROUND_HALF_UP)
           for cur, r in eur_to.items()}
    out["GBP"] = Decimal(1)
    return out


def validate(rates: Dict[str, Decimal]) -> None:
    if rates.get("GBP") != 1:
        raise ValueError("GBP must be 1")
    bad = [c for c, r in rates.items() if r <= 0]
    if bad:
        raise ValueError(f"non-positive rates after rounding: {bad}")
    usd = rates.get("USD")
    if usd is None or not (USD_SANITY[0] <= usd <= USD_SANITY[1]):
        raise ValueError(f"USD/GBP {usd} outside sanity band {USD_SANITY}")
    eur = rates.get("EUR")
    if eur is None or not (EUR_SANITY[0] <= eur <= EUR_SANITY[1]):
        raise ValueError(f"EUR/GBP {eur} outside sanity band {EUR_SANITY}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="print the table, write nothing")
    args = ap.parse_args(argv)
    try:
        day, eur_to = parse_ecb(fetch_xml())
        rates = to_gbp_rates(eur_to)
        validate(rates)
    except Exception as exc:  # noqa: BLE001 — any failure aborts without writing
        print(f"FX refresh aborted, nothing written: {exc}", file=sys.stderr)
        return 1

    source = f"ECB {day}"
    print(f"{source}: {len(rates)} currencies (GBP per 1 unit)")
    for cur in sorted(rates):
        print(f"  {cur}  {rates[cur]}")
    if args.dry_run:
        print("dry-run: nothing written")
        return 0

    try:
        from dotenv import load_dotenv
        from supabase import create_client
        from datetime import datetime, timezone
        load_dotenv()
        ts = datetime.now(timezone.utc).isoformat()
        sb = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])
        rows = [{"currency": c, "rate_to_gbp": str(r), "source": source,
                 "fetched_at": ts} for c, r in rates.items()]
        sb.table("fx_rates").upsert(rows, on_conflict="currency").execute()
    except Exception as exc:  # noqa: BLE001
        print(f"FX upsert failed: {exc}", file=sys.stderr)
        return 1
    print(f"upserted {len(rows)} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
