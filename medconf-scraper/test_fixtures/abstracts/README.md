# Abstract deadline fixtures (22 December 2026)

Test evidence for the abstract deadline reader. Nothing here is used by the live scraper.

- `key.json`: 67 events with the values we stored and the hand-read truth, with the exact line and page each date came from.
- `pages/ID_main.html.gz`, `pages/ID_sub1.html.gz` ...: the event page and linked pages, fetched through the production fetch path (browser render only when that gave no readable page).
- `pages_index.json`: address, final address, HTTP status, link text, fetch method and parent file for each page, including the few that could not be fetched.
- `holdout_*`: events for a blind test. Their answers are deliberately not in this repository.

Script and style bodies are removed (JSON-LD and Next/Nuxt page data are kept), and e-mail addresses, tokens and keys are redacted. PDFs are not saved.
Events 3143 (AUA) and 3031 (DDW) are left out because those sites refuse automated reading.
