# ERS (source 60) review evidence, 22 Dec 2026

Read-only snapshot. Nothing in the database was changed.

- `ers_rows.json`: every source-60 conference row (live and archived), with its pricing_tiers and contract_flags.
- `ers_db_logs.json`: scraper_logs for source 60 for the last 3 days, plus data_quarantine rows for source 60 from the last 10 days (no held changes are open).
- `ers_github_logs_3_nights.txt`: the source-60 section of the scrape-daily "Group G" job, runs 50594557997 (20 Dec), 50755185493 (21 Dec) and 51005270858 (22 Dec). HTTP request lines are removed.
- `ers_log_highlights.txt`: pricing_map, contract, quarantine, fee and abstract lines from the same logs.
- `pages/`: the rendered page (Playwright) of every live source-60 event, `ers_<conference_id>.html`.
  - `ers_<id>_subN_<link>.html`: same-site linked pages whose link text or path mentions registration, fees, abstracts or programme. Some of these are site-wide ERS Congress pages, not the event's own.
  - `pages_index.json`: maps every file to its URL and HTTP status.
  - E-mail addresses are replaced with email@example.com. Query-string tokens and nonces are redacted.
