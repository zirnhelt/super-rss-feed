# Reader signals in the weekly review: design (approved 2026-12-15)

## Intent
The self-hosted reader (`cariboo-signals-reader`, on the Mint box behind Tailscale) records what the
reader does with each article: `seen` (scrolled past), `snippet` (opened the headline, level 1) and
`click_through` (went to the original, level 2). Later it will also take ratings like the review
page's. Fold those signals into the Saturday rating audit so they reach the roadmap the same way
ratings do today: audit → `weekly-state-article.json` `_actions` → the daily roadmap fixer, whose
Monday run is the first after the audit. A short plain-text summary also lands in Google Drive on
Mondays for the producer (and NotebookLM) to read.

Why: the audit has never had a denominator. Ratings say what the reader judged; `seen` events say
what was shown and ignored, which is the missing half of "is the score ranking what gets read".

## Goals
- Reader events reach `curator-data` (private) nightly, with no inbound access to the Mint box.
- The audit gains a "Reader engagement" section and machine summary, and can raise findings that
  become `_actions` rows.
- Future reader ratings flow through the existing rating path unchanged.
- A Monday Drive doc summarises the reader's week in plain text.

## Non-goals / anti-goals
- **Clicks never retune anything on their own.** No change to scoring weights, `feedback_trainer`,
  `news_interests.txt`, standing preferences or the gate. Taste questions are `owner: "reader"`
  rows; changing the reader's interests stays a proposal (evolution policy hard stop 2).
- No absence-as-signal: zero clicks in a week says nothing. Every rate needs a minimum `n`.
- No reader data in this repo, in `proposals/queue.json`, in PR text or in public reports.
- No new paid API, no new Python dependency in either pipeline, no Google credential in Actions.
- No double counting with the click Worker's `feed:` clicks (the audit already skips those).

## Constraints
- The reader is LAN/Tailscale only: it must push. GitHub Actions cannot pull from it.
- `curator-data` is the single real copy (private; already checked out as `_data/` by
  `weekly-maintenance` and attached to the fixer). Drive gets a derived summary only.
- Audit code reads private files only through `config_loader.private_path()`.
- Writes in the audit go through `cache.atomic_write_json` / `atomic_write_text`.
- The reader's stored `url` keeps the click-tracker redirect, but its `article_id` is the feed
  item id, which the curator sets to the original article link (`"id": article.link`). Ratings
  dedupe by that same URL (`load_ratings`), so events join to ratings on `article_id == url`.

## Approaches considered
1. **Chosen: reader pushes to `curator-data` via the GitHub contents API**, nightly, from inside
   the reader app, with a fine-grained token limited to `curator-data` contents write. Testable
   with the reader's pytest suite; no host setup beyond one env var.
2. Host cron on the Mint box: `sqlite3` dump + `git pull/commit/push` in a clone of
   `curator-data`. Less code, but untested shell, and a second place that can break silently.
   Fallback if the token approach is refused.
3. Google Drive as the store. Easy to write from Mint, but the audit would need a Google
   credential and client library in Actions (a new dependency and a hard stop), and the fixer
   and triage have no Drive access. Rejected as the store; kept as a Monday summary target.

## Design

### 1. Export (reader repo)
- New module `app/export.py`, run once a day from the existing poll loop (first poll after
  03:00 `America/Vancouver`) and on demand via `POST /api/export` (same `X-Requested-With`
  guard as other state-changing calls).
- Disabled unless `CURATOR_DATA_TOKEN` is set (env, in `docker-compose.yml`'s env file, never
  committed). Settings: `CURATOR_DATA_REPO` (default `zirnhelt/curator-data`),
  `EXPORT_HOUR` (default 3).
- Writes `feedback/reader/YYYY-MM-DD.jsonl`: read the file (contents API, keep its `sha`), append
  every event with `id > last_exported_id`, PUT it back. Commit message
  `reader: events <date> [skip ci]`. On a 409/422 sha conflict, re-read and retry up to 3 times.
- Progress is kept in a new table `export_state(key TEXT PRIMARY KEY, value TEXT)`
  (`last_event_id`, `last_run_at`, `last_error`), so a failed night is caught up the next night
  and nothing is sent twice. A day boundary (UTC) splits events by their own `at`.
- One line per event:
  `{"at", "article_id", "event", "feed", "publisher", "score", "local_score", "content_type",
  "cluster_id", "published_at"}`. `score` is the stored score at export time. `article_id` is
  already the article URL; no title or body, so the file stays small.
- `/api/status` reports the last export time and error.

### 2. Reader ratings (later; shape fixed now)
When the reader grows rating buttons, it writes rows into `feedback/<YYYY-MM-DD>.json` in the
exact schema `review.html` saves, plus `"source": "reader"`, with `url` set to the article's
`id` (the original URL, not the tracker link). The trainer, the
archive and the audit then read them unchanged. Out of scope for the first build beyond
documenting the shape.

### 3. Audit (super-rss-feed, `article_review_audit.py`)
- `READER_EVENTS_DIR = config_loader.private_path('feedback/reader')`;
  `load_reader_events()` reads every `????-??-??.jsonl`, skipping bad lines.
- `reader_engagement(events, today)` over the last 7 days, with 28-day rates beside them:
  - per article: shown = any event; opened = `snippet` or `click_through`; clicked =
    `click_through`. A story cluster counts once (by `cluster_id` when set).
  - open rate and click rate by feed, by publisher (n ≥ 5 shown), and by score band
    (the same bands as `band_precision`).
  - **ignored high scorers**: score ≥ 80, shown, never opened (count + top publishers).
  - **opened low scorers**: score < 60, opened (count + top publishers).
  - **agreement with ratings**: for articles both rated and shown, open rate among `good`
    vs `bad` ratings.
  - `recorded: False` and no section text until at least one event exists in the window.
- Wired into `run_audit` (`'reader_engagement'`), `build_summary`, `build_report`
  (`_reader_engagement_lines`), and the week record (`reader_open_pct_7d`,
  `reader_click_pct_7d`, `reader_shown_7d`) so `weekly_metrics.jsonl` carries a trend.
- Two findings via `blind_spots`, each in `FINDING_PLAYBOOK`:
  - `reader-score-inversion` (owner `fixer`): over 28 days, with ≥ 30 shown in each band, the
    80-100 band's open rate is below the 60-79 band's, three audits running. The score ranks
    against what gets read: a defect to root-cause, not a taste call.
  - `reader-ignored-source:<publisher>` (owner `reader`): ≥ 10 shown at score ≥ 75 in 28 days
    and an open rate under 10%. A question for the producer ("demote or keep?"), never built.
- These flow into `_actions` through the existing `get_week_actions`; no change to the
  fixer's prompt is needed, since it already takes `fixer` rows and lists `reader` rows.
- Outlet names stay private (producer, 2026-12-16): the weekly report loads the summary through
  `redact_reader_sources()`, so `_actions`, `_verdict` and the article carry one unnamed
  `reader-ignored-source` row and no `reader_engagement` block.

### 4. Monday Drive summary
A new scheduled Claude task, "Reader week summary", Mondays 07:40 `America/Vancouver`, with the
GitHub (read-only use) and Google Drive connectors. It reads the newest
`reports/ARTICLE_REVIEW_AUDIT_<date>.md` "Reader engagement" section and
`article_review_audit_summary.json` from `curator-data`, and rewrites one Google Doc,
"Cariboo Signals Reader_Week", in the AI Memory folder, in place: a one-line TL;DR, the week's
rates against the 28-day rates, ignored high scorers and opened low scorers by publisher, and
any reader-owned questions from `_actions`. Plain text, no article titles beyond publishers,
never shared. It writes nothing anywhere else. If the section is missing, it writes one line
saying so.

## Calls made by the designer (check these)
- "Monday roadmap process" read as the fixer's first run after the Saturday audit; the Drive
  summary is the only new Monday step.
- Events exported raw (one line each), not pre-aggregated: the audit owns the maths, so a
  change of thresholds needs no reader release.
- Thresholds (n ≥ 5 per publisher, bands, 80/60/75 cut-offs, 10%, three audits) are first
  guesses, set as module constants, not tunables.
- No title or body in the event file; the id (the article URL) is the join key.

## Left to the builder
Exact function boundaries, table layout of the report section, test fixtures, and the token
setup instructions in the reader README.
