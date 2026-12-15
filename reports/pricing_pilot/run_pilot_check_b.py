"""Round 2 of the pricing-map pilot check, offline: draft maps x saved pages -> read_prices output.

    cd medconf-scraper && SUPABASE_URL=http://127.0.0.1:9 SUPABASE_KEY=offline \
        python ../reports/pricing_pilot/run_pilot_check_b.py

`fetch` returns (final_url, html) from test_fixtures/pricing_pilot/<source_id>/ (the pages' live fetches were not
redirected), None for a page that was not saved. No network, no DB.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
from extractors.pricing_maps_draft import PRICING_MAPS  # noqa: E402
from extractors.pricing_step import read_prices  # noqa: E402

FIX = Path("test_fixtures/pricing_pilot")
FICM = "https://www.ficm.ac.uk/events"
RCP = "https://www.rcpath.org/event"
RCPE = "https://www.rcpe.ac.uk/events"
ALSG = "https://www.alsg.org/coursedates/courseview.php?coursetype="
RCS = "https://www.rcseng.ac.uk/news-and-events/events/calendar"

CASES = [
    (41, "FICM EEG in the ICU", f"{FICM}/eeg-in-the-icu-0", "eeg.html", {}),
    (41, "FICM FFICM OSCE/SOE online course", f"{FICM}/fficm-oscesoe-exam-online-course-spring-2027", "osce.html", {}),
    (41, "FICM First consultant job webinar (free)", f"{FICM}/preparing-for-your-first-icm-consultant-job-a-practical-guide-to-job-planning", "consultant.html", {}),
    (41, "FICM Clinical Leads Meeting 2027", f"{FICM}/college-of-icm-clinical-leads-meeting-2027", "clinleads.html", {}),
    (51, "EANM ESMIT onsite course: Breast Cancer", "https://eanm.org/stec_event/esmit-onsite-course-breast-cancer/", "ev_breast.html", {}),
    (51, "EANM Trinational Congress 2027 (third party)", "https://eanm.org/stec_event/2027-trinational-congress-of-nuclear-medicine/", "ev_trinational.html", {}),
    (26, "RCPath Medical Examiner Virtual Training", f"{RCP}/medical-examiner-virtual-training-2.html", "mevt.html", {}),
    (26, "RCPath Medical Examiners Officer training", f"{RCP}/medical-examiners-officer-virtual-training-2.html", "meo.html", {}),
    (26, "RCPath Autopsy webinar (College, no fee shown)", f"{RCP}/autopsy-webinar-series-anaphylaxis.html", "autopsy.html", {}),
    (26, "RCPath 52nd Topics in Infection (external)", f"{RCP}/52nd-topics-in-infection.html", "topics.html", {}),
    (24, "ALSG APLS 2 Day", f"{ALSG}APLS%202%20Day", "apls.html", {}),
    (2, "RCSEng SAS Conference 2027", f"{RCS}/sas-conference-2027/", "sas27.html", {}),
    (2, "RCSEng IWD reception 2027", f"{RCS}/international-womens-day-reception-2027/", "iwd.html", {}),
    (30, "RCPE Public Health: Health and Obesity", f"{RCPE}/public-health-health-and-obesity", "obesity.html", {}),
    (30, "RCPE Acute Dermatology course", f"{RCPE}/acute-dermatology", "derm.html", {}),
    (30, "RCPE Medical Trainees Conference 2027", f"{RCPE}/medical-trainees-conference-2027", "trainees.html", {}),
    (30, "RCPE Medicine of Older People", f"{RCPE}/medicine-older-people-1", "olderpeople.html", {}),
    (21, "ESGO 2027 Congress London", "https://congress.esgo.org/", "congress.html",
     {"https://congress.esgo.org/attend/registration/": "congress_registration.html"}),
]


def _fetcher(sid, mapping):
    def fetch(url):
        name = mapping.get(url)
        if not name:
            print(f"      (fetch asked for an unsaved URL: {url})", file=sys.stderr)
            return None
        return url, (FIX / str(sid) / name).read_text()
    return fetch


def main():
    out = []
    for sid, name, url, page, mapping in CASES:
        res = read_prices(PRICING_MAPS[sid], (FIX / str(sid) / page).read_text(), url, fetch=_fetcher(sid, mapping))
        out.append({"source": sid, "case": name, "complete": res.complete, "notes": res.notes,
                    "tiers": [(t["tier_label"], t["price_gbp"], t["currency"], t.get("is_early_bird"),
                               t.get("early_bird_deadline")) for t in res.tiers]})
    print(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
