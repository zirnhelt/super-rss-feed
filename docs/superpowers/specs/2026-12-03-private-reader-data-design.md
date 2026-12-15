# Private reader data — design

Date: 2026-12-03. Spans `super-rss-feed` and `curated-podcast-generator`; `Personal-Podcasts` is already clean (no history findings, no personal data stored).

## Intent

The three repos are going to be shared as a showcase. Someone browsing the code, the deployed sites, or the git history should find no personal data: not the producer's ratings or reading behaviour, not listeners' emails. The pipelines keep running exactly as they do now.

## Goals

- The producer's ratings, and everything that reveals them, live in a private repo, not in the public ones.
- The ingested email queue (listener feedback, corrections, newsletters) lives in the same private repo.
- Git history of both public repos (`main` and `gh-pages`) no longer contains either, nor the producer's email address.
- Small identity cleanups: "Erich's" out of feed and OPML titles; the producer's Gmail in tests replaced by a placeholder.

## Non-goals

- Removing the location. Williams Lake, Horsefly and Cariboo are scoring keywords and the show's public identity.
- Changing what the pipelines compute. Same ratings, same trainer, same audit; only where the files live.
- Personal-Podcasts: nothing to do.

## Anti-goals (a failure even if it works)

- A nightly or the 08:05 podcast read breaks or silently degrades (missing ratings default to "no ratings", which looks like it works).
- A cross-repo contract moves on one side only.
- A rewrite loses ratings: the private repo must hold every rating before history is rewritten.
- A token with write access to the public repos ends up wider than today.

## Approaches considered

| | Picked? | Why |
|---|---|---|
| **A. Private data repo** (`zirnhelt/curator-data`) | **Yes** | Readable, history kept privately, mostly a path change. |
| B. Encrypt in place | No | Crypto in every reader plus the browser; merging encrypted blobs; key loss = data loss. |
| C. Strip notes, keep ratings public | No | The producer counts ratings themselves as personal. |
| **1. Rewrite history** | **Yes** | Listener emails and ratings sit in hundreds of past commits; a showcase invites browsing them. |
| 2. Forward-only | No | History tab still shows everything. |

## Design

### Private repo `zirnhelt/curator-data`

```
feedback/            ← moved from super-rss-feed/feedback/ (ratings, archive/, rollup, reviewed_urls,
                       standing_proposals, clicks/)
email/email_queue.json  ← moved from curated-podcast-generator/podcasts/email_queue.json
```

One fine-grained PAT, `CURATOR_DATA_TOKEN`, contents read/write on `curator-data` only, stored as a secret in both public repos. The review page uses the producer's own token, which gains access to `curator-data`.

### super-rss-feed

- `review.html`: `saveFeedbackEntries` writes to `repos/zirnhelt/curator-data/contents/feedback/…`; add that origin's path to nothing (same `api.github.com`, CSP unchanged). `proposals/` stays in this repo (not personal; the roadmap fixer reads it here).
- Python: one module-level `FEEDBACK_DIR` resolved from env `FEEDBACK_DIR` (default `feedback`, so tests and local runs are unchanged). Replace the hardcoded `Path('feedback')` / `'feedback'` in `super_rss_curator_json.py`, `article_review_audit.py`, `feedback_archive.py`, `feedback_trainer.py`, `standing_preferences.py`.
- Workflows (`generate-feed.yml`, `weekly-maintenance.yml`, and any other job that reads ratings): `actions/checkout` of `curator-data` into `_data/` with `CURATOR_DATA_TOKEN`, set `FEEDBACK_DIR=_data/feedback`; jobs that write (`feedback/clicks`, archive, `standing_proposals.json`) commit and push in `_data/`, not in the public repo. Remove `feedback/` from the public repo's `git add` lines.
- `.gitignore`: `feedback/` and `_data/`, so nothing re-enters the public repo.
- Derived files that reveal ratings (see Open questions): moved or made generic per the producer's answer.

### curated-podcast-generator

- `email_ingest.py`, `podcast_generator.py`, `standing_notes.py`: queue path from env `EMAIL_QUEUE_FILE` (default `podcasts/email_queue.json`).
- `ingest-emails.yml`, `daily-podcast.yml`: check out `curator-data` into `_data/`, point the env at it, commit the queue there; drop `podcasts/email_queue.json` from the public commit lists.
- `review_scripts.py`: `FEEDBACK_REPO = "zirnhelt/curator-data"`, authenticated with `CURATOR_DATA_TOKEN` (it reads ratings through the API today, unauthenticated).
- gh-pages deploy: exclude `podcasts/email_queue.json` explicitly (it is on gh-pages today despite the workflow comment).

### Cross-repo contract

New row in both CLAUDE.md contract tables: "`curator-data` holds ratings and the email queue; `CURATOR_DATA_TOKEN` in both repos". The `feedback/` mention in podcast `CLAUDE.md`/`podcast_generator.py:12681` updated.

### Identity cleanups

- `config/feeds.json` author, `index.html` title, `feeds.opml`/`curated-feeds.opml` titles, `super_rss_curator_json.py:6703`, `generate_weekly_report.py:1653`: "Erich's" → neutral ("Super RSS Feed", "Curated Feeds").
- Podcast `config/blocklist.json` and tests: producer Gmail → read the producer address from a secret/env at runtime (`is_producer_sender` already takes the auth config); tests use `producer@example.test`.

### History rewrite (runbook, run by the producer)

A cloud session can't force-push `main`, so this is a runbook in `docs/`, executed by hand after the code above has merged and one nightly has passed on the private repo.

1. Pause the bots: disable the workflows in both repos (and the Cloudflare scheduler's trigger) for the window.
2. Verify `curator-data` holds every rating file and the latest queue (count files; diff against the public copies).
3. Fresh `--mirror` clones; `git filter-repo --invert-paths --path feedback/ --path podcasts/email_queue.json` (plus derived files per the answer below) and `--replace-text` for the producer's Gmail. Same on `gh-pages`.
4. Force-push all branches; delete stale branches; re-enable workflows; watch one nightly and the 08:05 podcast run.
5. Ask GitHub Support to purge cached views of the old commits (they stay reachable by SHA otherwise). No forks exist today, so no other copies.

The podcast repo is ~5.9 GB; the mirror clone and rewrite take a while and need the disk, so run it on a desktop, not a cloud session.

### Derived data (producer's answer: all of it goes private)

Also moves to `curator-data`, with the same env-var pattern and history removal:

| Public today | Private path | Public replacement |
|---|---|---|
| `config/feedback_examples.txt` | `config/feedback_examples.txt` | `config/examples/feedback_examples.example.txt` |
| `config/standing_preferences.txt` | `config/standing_preferences.txt` | `config/examples/standing_preferences.example.txt` |
| `config/news_interests.txt` | `config/news_interests.txt` | `config/examples/news_interests.example.txt` |
| `FEEDBACK_TRAINING_LOG.md` | `logs/FEEDBACK_TRAINING_LOG.md` | none |
| `reports/ARTICLE_REVIEW_AUDIT_*.md`, `article_review_audit_summary.json`, `reports/weekly_metrics.jsonl` | `reports/` | none |
| `feedback/clicks/` | `feedback/clicks/` | none |

`config_loader.py` reads these three config files from `PRIVATE_CONFIG_DIR` when set, else the example files, so a fresh clone and the test suite run on the examples. `standing_preferences.py` opens its proposal PR against `curator-data`, not the public repo.

Builder must check before moving each, because these are cross-repo contracts or public pages:
- `weekly-state-article.json` (`_verdict`, `_actions` come from the rating audit; read by the podcast's Meta Moment and roadmap fixer). Keep it public but confirm it carries counts and actions, not rated titles or notes; if it carries titles, move it and point both podcast readers at `curator-data`.
- Weekly report HTML in `reports/` and anything on gh-pages built from the audit: strip rated titles/notes or move.
- Podcast `config/standing_notes.txt` (written from listener correction emails): read it; if it quotes or names listeners, move it with the queue.

## Calls I made (check these)

- Repo name `curator-data`; one token shared by both repos rather than one per repo.
- `proposals/` stays public (roadmap queue and decisions, not personal).
- Env vars with today's paths as defaults, so local runs and tests don't change.
- History rewrite is a hand-run runbook, after one green nightly on the new layout.
- Generic example configs ship publicly so the showcase still shows how tuning works.

## Left to the builder

Exact workflow step layout, the commit helper used in `_data/`, test changes to cover the env-var paths, the wording of example configs.
