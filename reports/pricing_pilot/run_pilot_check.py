"""Re-run the pricing-map pilot check offline: draft maps x saved pages -> read_prices output.

    cd medconf-scraper && SUPABASE_URL=http://127.0.0.1:9 SUPABASE_KEY=offline \
        python ../reports/pricing_pilot/run_pilot_check.py

Offline only: `fetch` reads the saved sub-page from test_fixtures/pricing_pilot/<source_id>/ (no network, no DB;
the dummy Supabase settings only satisfy the import of the extractors package). A saved sub-page whose live fetch
was redirected is returned as the redirected page, exactly as the default fetch (httpx, follow_redirects=True) would.
"""
import json
import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
from extractors.pricing_maps_draft import EVENT_FEE_PAGES, PRICING_MAPS  # noqa: E402
from extractors.pricing_step import read_prices  # noqa: E402

FIX = Path("test_fixtures/pricing_pilot")
EU = "https://euretina.org"
ESMO = "https://www.esmo.org/meeting-calendar"
ACEP = "https://www.acep.org"
ACPGBI = "https://www.acpgbi.org.uk/events"
RESUS = "https://www.resus.org.uk/training-courses"

# (source_id, case name, event url, saved event page, {fetched url: saved file or None (404/blocked)})
CASES = [
    (59, "ACEP Observation Medicine 2027 (calendar page)", f"{ACEP}/master-calendar/observation-medicine-science-and-solutions-2027", "mc_obsmed.html", {}),
    (59, "ACEP Reimbursement Conference 2027 (calendar page)", f"{ACEP}/master-calendar/acep-accelerate-reimbursement-conference---12527", "mc_reimb.html", {}),
    (59, "ACEP27 Scientific Assembly (calendar page)", f"{ACEP}/master-calendar/acep27-scientific-assembly", "mc_sa27.html", {}),
    (59, "ACEP Emergency Procedures 2-day (third party)", f"{ACEP}/master-calendar/emergency-procedures-two-day-course-2027", "mc_procedures.html", {}),
    (37, "ACPGBI Annual Meeting 2027", f"{ACPGBI}/1829/acpgbi_2027_annual_meeting_brighton", "annual27.html", {}),
    (37, "ACPGBI EYCN Career Day (internal /book)", f"{ACPGBI}/1928/eycn_annual_career_development_day", "eycn.html", {}),
    (37, "ACPGBI Spotlight course (Eventbrite)", f"{ACPGBI}/1898/spotlight_course", "spotlight.html", {}),
    (86, "EURETINA SFM 2027 Ljubljana", f"{EU}/sfm-2027/", "sfm27.html", {f"{EU}/sfm-2027/registration/": "sfm27_registration.html"}),
    (86, "EURETINA EuretinAI 2027 London", f"{EU}/euretinai-2027/", "ai27.html", {f"{EU}/euretinai-2027/registration/": "ai27_registration.html"}),
    (86, "EURETINA 27th Congress Copenhagen", f"{EU}/copenhagen-27/", "cph27.html", {f"{EU}/copenhagen-27/registration/": "cph27_registration.html"}),
    (17, "ESMO Targeted Anticancer Therapies 2027", f"{ESMO}/esmo-targeted-anticancer-therapies-congress-2027", "tat27.html",
     {f"{ESMO}/esmo-targeted-anticancer-therapies-congress-2027/registration": "tat27_registration.html"}),
    (17, "ESMO Sarcoma and Rare Cancers 2027", f"{ESMO}/esmo-sarcoma-and-rare-cancers-congress-2027", "sarc27.html",
     {f"{ESMO}/esmo-sarcoma-and-rare-cancers-congress-2027/registration": "sarc27_registration.html"}),
    (17, "ESMO Preceptorship on Sarcomas 2027", f"{ESMO}/esmo-preceptorship-on-sarcomas-2027-lugano", "precsarc.html",
     {f"{ESMO}/esmo-preceptorship-on-sarcomas-2027-lugano/registration": None}),
    (52, "SCCM Critical Care Congress 2027", "https://sccm.org/annual-congress/critical-care-conference", "congress.html", {}),
    (52, "SCCM MCCRC Adult in-person 2027", "https://sccm.org/education-center/educational-programming/multiprofessional-critical-care-review/critical-care-review-adult/mccrc-adult-in-person-course", "mccrc.html", {}),
    (29, "Resus BLSi course", f"{RESUS}/instructor-courses/basic-life-support-instructor-course", "blsi.html", {}),
    (29, "Resus Anaphylaxis essentials", f"{RESUS}/anaphylaxis-essentials", "anaphylaxis.html", {}),
    (29, "Resus ALS 2-day (centre-run)", f"{RESUS}/adult-life-support/als-2-day-course-advanced-life-support", "als2day.html", {}),
]

# What a per-event fee page would give (ACEP: read the fee page itself, under the event's heading; Resus: the event's
# own accordion heading). Shows whether the fee tables parse once the step is pointed at the right place.
EXTRA = [
    (59, "ACEP Observation Medicine: fee page read directly", "https://www.acep.org/accelerate/pricing/obsmed-pricing", "p_obsmed.html"),
    (59, "ACEP Reimbursement only: fee page, section", "https://www.acep.org/accelerate/pricing/rc-pricing", "p_rc.html"),
    (59, "ACEP EDDA Leadership Essentials: fee page, section", "https://www.acep.org/accelerate/pricing/edda-pricing", "p_edda.html"),
    (29, "Resus Anaphylaxis: own accordion heading", f"{RESUS}/anaphylaxis-essentials", "anaphylaxis.html"),
]
EXTRA_SECTION = {"p_rc.html": "Reimbursement Course ONLY", "p_edda.html": "Leadership Essentials",
                 "anaphylaxis.html": "How much does the Anaphylaxis essentials course cost?"}


def _fetcher(sid, mapping):
    def fetch(url):
        if url not in mapping:
            print(f"      (fetch asked for an unsaved URL: {url})")
            return None
        name = mapping[url]
        return (FIX / str(sid) / name).read_text() if name else None
    return fetch


def _show(res):
    out = {"complete": res.complete, "notes": res.notes,
           "tiers": [(t["tier_label"], t["price_gbp"], t["currency"], t.get("is_early_bird"), t.get("early_bird_deadline"))
                     for t in res.tiers]}
    return out


def main():
    results = []
    for sid, name, url, page, mapping in CASES:
        res = read_prices(PRICING_MAPS[sid], (FIX / str(sid) / page).read_text(), url, fetch=_fetcher(sid, mapping))
        results.append({"source": sid, "case": name, **_show(res)})
    for sid, name, url, page in EXTRA:
        pm = PRICING_MAPS[sid]
        sec = EXTRA_SECTION.get(page)
        pm = replace(pm, location="tab" if sec else "page", section=sec, link_texts=(), url_patterns=())
        res = read_prices(pm, (FIX / str(sid) / page).read_text(), url, fetch=lambda u: None)
        results.append({"source": sid, "case": name, **_show(res)})
    assert EVENT_FEE_PAGES  # referenced so the draft stays importable
    print(json.dumps(results, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
