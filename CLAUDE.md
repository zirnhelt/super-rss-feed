# Super RSS Feed Curator

An AI-powered RSS aggregator: ~150 feeds plus Kagi News clusters → fetch, filter, dedup, score, categorize → 12 category JSON feeds plus 7 themed daily podcast feeds on GitHub Pages, nightly on GitHub Actions. The audience is one reader in Williams Lake, BC (Cariboo); the podcast feeds are read by the sibling repo `curated-podcast-generator`, whose show is public. Live site `https://zirnhelt.github.io/super-rss-feed/`.

The values behind both curators are in the podcast repo's [`docs/MANIFESTO.md`](https://github.com/zirnhelt/curated-podcast-generator/blob/main/docs/MANIFESTO.md): read it before changing scoring, the gate, or what a feed admits.

**Style:** direct and technical, no fluff. Clean PEP 8 Python with type hints and descriptive names; minimal dependencies; idempotent scripts. Explain the "why" of an architectural decision briefly before the code. Refactor an existing function rather than adding a file. End with a summary that names new dependencies, breaking changes and cost impact. Ask when a request is unclear.

**Detail lives in `.claude/rules/`** (loaded when you touch the files they cover) and the incidents behind each rule in [`docs/decisions/`](docs/decisions/). Read the linked decision file before changing the code it describes. A new rule goes in the matching rule file as a line or two; its story goes in the decision file.

PR descriptions auto-populate from `.github/pull_request_template.md`; `git config commit.template .gitmessage` loads the matching commit template.

## NEVER

- Run a paid or state-writing script to "try" a change (table below). Stub the API in a test instead. The `spend` hook asks first; say why the task needs a live run.
- Merge a PR before its `pytest` check has finished green on the current head. The `merge` hook denies it. Eight PRs here merged before CI finished; bot-opened PRs have no check at all.
- Commit regenerated caches, logs, `reports/` or `feedback/` from a session unless the task is about them. The Stop hook points them out; restore with `git checkout -- <file>`.
- Edit `feedback/*.json` (the reader's ratings; denied in settings), `proposals/decisions.json` (the producer's calls on the roadmap fixer's proposals; denied) or `config/standing_preferences.txt` (the reader's rules; asks first).
- Rename or drop a key in `PODCAST_FEED_CONTRACT`, the `generate-feed.yml` / `refresh-editorial.yml` file names, the `run_slot` input, or `_changes` / `date_published` in `weekly-state-article.json` without the matching change in `curated-podcast-generator` (see Cross-repo contracts).
- Remove the `0 10 * * *` backstop cron, gate on `github.event.schedule`, or add a `paths:` filter to `tests.yml`'s `pull_request` trigger (see the CI rule).
- Put scoring weights, the world lane or the podcast local lane into `calibration_bounds.json` (the weights live in `evolution/tunables.yaml`, with `w_local` pinned); zero `w_local`.
- Edit `evolution/tunables.yaml`, `evolution_policy.py` or the evolution workflows as part of an auto-tune change, or flip `mode: live` without the producer's say-so (see Evolution policy).
- Skip, disable or loosen a test to get green.

## Evolution policy

Tuning changes inside a defined envelope merge on their own, are measured, and revert themselves; everything else is a proposal for the producer. Design: [`docs/superpowers/specs/2026-12-04-evolution-policy-design.md`](docs/superpowers/specs/2026-12-04-evolution-policy-design.md); operations: [`docs/runbooks/evolution.md`](docs/runbooks/evolution.md). Every session follows it.

- **The envelope is `evolution/tunables.yaml`.** It lists every knob the system may change on its own, with hard bounds, `max_step` per change and a `drift_budget` from the enable-time `baseline`. Anything not listed is out of bounds. `evolution_policy.py validate_change` reads the PR's diff, not the proposer's intent: one entry, in bounds, nothing else touched, or it is a proposal.
- **One change at a time.** One live auto-tune change per repo, and one *grade-measured* change across **both** repos (the episode grade depends on both). Run-health-only podcast changes may run beside it. A failed revert leaves the change `stuck`, holding the lock and keeping `evolution.yml` red until the producer clears it. An open `auto-tune` PR in either repo, or a failed PR query, holds the lock too. Live, the change is reserved (`merging`, pushed to main) before its CI wait and both ledgers are re-read before the merge; a reservation left over 2 hours turns `evolution.yml` red.
- **Auto-merge path:** the weekly calibration agent proposes at most one change → `auto-tune/*` branch → PR labelled `auto-tune` with hypothesis and metric → `tests.yml` dispatched on that branch → merge only when `pytest` is green on the current head.
- **Evidence and rollback:** `evolution.yml` (daily) measures against a 7-day baseline on two signals only: the podcast's per-episode grade (`podcasts/grades.jsonl`, compared per weekday) and run health (failure rate, time to repair, cost per episode). Grade drop beyond `max(0.3, 2 × grader SD)` over 3 consecutive episodes, or a health regression, reverts and records why. No keep without evidence: 7 graded nights and 7 health rows by day 14, against 5+ baseline nights from the same grader model and rubric, else `inconclusive`, which reverts too. A night with zero runs or no health row is failed, 2+ nights repaired by a later rung (above the baseline's share, over 2× max(baseline, 30 min)) revert, and past day 10 with no data the change reverts (`no data:`, never on a day the fetch failed). A reverted knob+direction is blocked 14 days.
- **Ledger:** every change, with hypothesis, diff, before/after metrics and outcome, goes to `evolution/ledger.jsonl` (public: aggregates only, never ratings, notes or verdict text). The podcast's episode review carries a weekly summary of both ledgers.
- **Hard stops, always a proposal, never auto-merged:** (1) TRACE enforcement and attribution rules; (2) the show's mission, Casey and Riley's personas and voices, and any prompt text that shapes tone or editorial judgment; (3) new dependencies, new paid APIs, or projected spend above **$35/month**; (4) secrets, workflow permissions, and the evolution machinery itself, including `tunables.yaml` bounds; (5) anything that disables a check or loosens a guardrail. Moving a quality floor inside its bounds is not loosening (producer, 2026-12-04); changing a bound is.
- **Cross-repo:** either repo may open a draft PR labelled `cross-repo-proposal` in the other. Cross-repo changes are never auto-merged.
- **Approved exceptions:** the feedback trainer (writes `config/feedback_examples.txt`) and the roadmap fixer (opens and merges `claude/roadmap-*` PRs) keep working as before; their commits during a measurement window, and discovery's and feed health's, are recorded as confounders.
- **Shadow first.** `mode: shadow` runs every step but records `would_merge` / `would_revert` instead of merging or reverting (every shadow outcome is a `would_*`); calibration changes do not reach main that week, and `change_history.json` records them as not applied. Only the producer sets `mode: live`.

## Running and testing

Cloud sessions: the SessionStart hook builds `venv/` (Python 3.11, from `requirements-lock.txt`, plus pytest) and puts it on `PATH`. **Use 3.11**: the container's default 3.13 can't import the pinned `feedparser` 6.0.10 (it needs `cgi`), and CI runs 3.11. The hook also exports `USE_SEARCH_APIS=false`; the code defaults it to `true`.

```bash
python config_loader.py          # validate config/ (exits non-zero on errors)
python -m pytest tests/ -q       # ~450 tests, ~3 s, no API keys needed
```

Locally: `python3.11 -m venv venv && venv/bin/pip install -r requirements-lock.txt pytest`.

**What each entry point costs.** Everything below spends money or rewrites committed state, so none of it is a test:

| Command | Spends | Writes |
|---|---|---|
| `super_rss_curator_json.py feeds.opml` | Haiku, Cohere; Brave/Kagi when `USE_SEARCH_APIS` isn't `false` | Every root cache, `output/` |
| `super_rss_curator_json.py --bootstrap-feeds` | Re-scores the pool (Haiku/Cohere) | Feed files |
| `--refresh-hot` / `--refresh-editorial` | Gate only / nothing | Feed files |
| `feed_discovery.py` | 27 Brave queries + Haiku | Discovery report and cache |
| `integrate_discoveries.py --heal` / `--auto-add-threshold` | — | `feeds.opml` (`--dry-run` doesn't) |
| `calibration_agent.py` | A Claude call | `config/` only if `CALIBRATION_DRY_RUN=false` (default `true`); always its logs |
| `feedback_archive.py` | Haiku distil (`--no-distil` skips) | `feedback/` (`--dry-run` doesn't) |
| `feedback_trainer.py`, `standing_preferences.py`, `generate_weekly_report.py`, `score_scrub_report.py` | A Claude call each | Config, ledger, `weekly-state-article.json`, reports |
| `tools/review_filter_priority.py` | Cohere | Its review file |

## API cost management

Keep API costs as low as possible at all times. This is a hard constraint.

- **Prefer small models** (`api_usage.HAIKU_MODEL`, Haiku 5.5) for classification, extraction, summarization and short-form generation; a larger model only when the task needs it.
- **Use prompt caching**: long, stable context (system prompts, documents, tool definitions) first.
- **Minimize tokens**: concise prompts, no redundant instructions. **Batch** where the API supports it.
- **Short-circuit early**: a keyword filter, regex or small model before a larger one.
- **Never call the API speculatively.** Ask: "Can I do this with fewer tokens or a cheaper model?"
- **Brave Search is shared with the podcast.** One Search key serves both repos, and its monthly cap is also the podcast's research budget. Read Brave's per-key usage export before trusting any estimate; `api_usage` prices Brave at $0.005 a call. The curator stops at `system.json` → `brave.max_calls_per_run` (25; late-October nights used 0-3), and every Brave call in this repo is counted in `api_usage`.

**Anthropic prices** (USD per million tokens, first-party API, checked 2026-11-21 at platform.claude.com/docs/en/about-claude/pricing; refresh from that page before any cost decision):

| Model | Input | Output | Cache read |
|-------|-------|--------|------------|
| Haiku 5.5 (prompt ≤ 100K tokens) | $0.10 | $0.50 | $0.01 |
| Haiku 5.5 (prompt > 100K) | $0.50 | $2.50 | $0.05 |
| Haiku 4.5 | $1 | $5 | $0.10 |
| Sonnet 5 | $2 | $10 | $0.20 |
| Sonnet 5.5 | $2 | $10 | $0.10 |
| Sonnet 4.5 | $3 | $15 | $0.30 |
| Opus 5.5 | $4 | $20 | $0.20 |
| Opus 5 | $5 | $25 | $0.50 |

Cache reads are 0.1x input, except Sonnet 5.5 and Opus 5.5 (0.05x). Sonnet 5's $2/$10 is its standard price now; the increase to $3/$15 planned for 2026-09-01 did not happen. Cache writes are 1.25x input (5-minute TTL) or 2x (1-hour TTL). The Batch API halves every line, cache included. A cancelled batch still bills the requests that finished before the cancel. Baseline for September 2026 was $31.21 billed (list price, no discounts) across both keys: `cariboosignals` $21.0 (Sonnet 5 script and polish about 3/4 of it), `superfeed` $10.2 (Haiku scoring $9.2).

## Codebase

| File | Purpose |
|------|---------|
| `super_rss_curator_json.py` | **Main pipeline**, ~8k lines (~95k tokens: read it by function, never whole). Fetch → filter → dedup → score → categorize → merge → output. See the pipeline rule. |
| `config_loader.py` | Loads and validates `config/`. Use its functions, never open config JSON directly. |
| `cache.py` | `Cache` (TTL JSON dict), `FeedHTTPCache`, `atomic_write_json` / `atomic_write_text`. |
| `sanitize.py` | Makes third-party content inert: `safe_url`, `plain_text`, `sanitize_html`, `sanitize_feed`; `is_public_http_url` and `get_public` for the pipeline's own fetches. |
| `api_usage.py` | Thread-safe tracker: Claude tokens by stage, Cohere/Brave/Kagi calls, cost estimate. |
| `cohere_integration.py` | Rerank + Embed; active when `COHERE_API_KEY` is set, every public function a no-op otherwise. |
| `fetch_images.py` | Open Graph images (favicon fallback); harvests `apple.news` IDs from the same fetch. |
| `calibration_agent.py` | Weekly. Bounded adjustments to whitelisted config knobs (Haiku 5.5, thinking off, effort `high`). |
| `feedback_trainer.py` / `feedback_archive.py` | Weekly. Ratings → `config/feedback_examples.txt`; distil, compress and ledger old ratings (`--dry-run`, `--no-distil`). |
| `standing_preferences.py` | Weekly. Notes on "bad" ratings → a proposal PR for `config/standing_preferences.txt`. Merge adopts, close declines (`feedback/standing_proposals.json`). |
| `feed_discovery.py` / `integrate_discoveries.py` | Weekly. Find and score candidate feeds; reconcile `feeds.opml` (`--auto-add-threshold`, `--heal`), writing `FEED_HEALTH_LOG.md`. |
| `article_review_audit.py` | Weekly, stdlib-only. Ratings vs pipeline scores → `reports/ARTICLE_REVIEW_AUDIT_<date>.md`, `article_review_audit_summary.json`, `reports/weekly_metrics.jsonl`. Holds `fit_reader_model()` (nightly review-batch order). Reads this file's price-table date. |
| `corpus_alignment_report.py`, `score_scrub_report.py`, `generate_weekly_report.py` | Weekly reports into `reports/`; the last also writes `weekly-state-article.json`. |
| `log_feed_results.py` | Curator stdout → `FEED_LOG.md` (newest first; older days folded weekly). |
| `validate_podcast_feeds.py` | Quality **report** on the podcast feeds, its own job after deploy; never exits non-zero. |
| `tools/review_filter_priority.py` | Cohere review of filter/priority logic → `tools/filter_priority_review.md`. |

**Reader data is private.** Ratings (`feedback/`), the taste files (`config/news_interests.txt`, `standing_preferences.txt`, `feedback_examples.txt`), `FEEDBACK_TRAINING_LOG.md`, the rating audit (`reports/ARTICLE_REVIEW_AUDIT_*`, `article_review_audit_summary.json`, `reports/weekly_metrics.jsonl`) live in the private repo `zirnhelt/curator-data` at the same relative paths. CI checks it out into `_data/` and sets `CURATOR_DATA_DIR`; code reaches them only through `config_loader.private_path()` / `private_config_path()`. Unset, they resolve here (git-ignored), and the taste files fall back to `config/examples/`. Never commit them to this repo. Checks that name the reader's own lines live in `curator-data/tests/`, run nightly.

**Config (`config/`)**, all via `config_loader.py`: `system.json` (cache paths/TTLs, URLs, `local_scrapes`, `lookback_hours`, `brave`, `hot_refresh`, `kagi_news` (incl. `digest`), `standing_preferences` (feeds that ignore `[show]` lines), `topic_queries`), `limits.json` and `podcast_schedule.json` (**tunable by calibration**), `filters.json`, `standing_preferences.txt` (the reader's; a `[show]` line keeps its subject off the podcast only), `categories.json`, `category_rules.json`, `news_interests.txt` (news head only; the biggest news-tuning lever), `quality_charter.txt` (interest-independent; never mention personal interests), `feeds.json` (`"rss": true` adds an RSS mirror), `source_preferences.json`, `feed_slots.json`, `calibration_bounds.json` (whitelist + `forbidden`), `scoring_weights.json` (fitted against ratings), `scoring_modifiers.json`, `topic_queries.json`, `feedback_examples.txt` (generated).

Dated reports live in `reports/`; the root holds code, config, caches and running logs.

## Conventions

- **URLs:** everything passes through `canonicalize_url()` before hashing.
- **Caches:** `Cache('file.json', ttl_hours=48)` → `load()` returns `{}` on missing/corrupt; `save(data)`. `FeedHTTPCache`: `load()` once at startup, `save()` once at shutdown.
- **Every JSON cache, state, config, OPML, markdown log or `reports/` write goes through `cache.atomic_write_json` / `atomic_write_text`**, never `open(path, 'w')` or `'a'`: CI commits whatever is on disk, and a truncated cache loads as `{}`. An appending log is read and rewritten whole.
- **Every published feed goes out through `write_feed()`** (sanitize, then atomic write). Never `json.dump` a feed. Text fields are stripped, not escaped.
- **A fetch of a URL taken from feed content goes through `sanitize.get_public()`**, never a bare `requests.get`. It caps the body (`MAX_BODY_BYTES`) and abandons the call at `MAX_FETCH_SECONDS`.
- **API usage:** after every Claude call, `api_usage.record_claude_usage(response.usage, stage='<step>')` (`batch=True` for batch results); `api_usage.record_call('cohere' | 'brave' | 'kagi')` for the others; print `api_usage.format_summary()` at the end. A Brave call in the curator goes through `_take_brave_call()`.
- **Cohere:** check `cohere_integration.is_enabled()`; public functions return falsy when disabled, so always fall back.
- **`anthropic` is pinned at 0.40.0**, older than the `thinking` kwarg (a `TypeError`). Send newer fields through `extra_body`, as `calibration_agent.py` does. Message Batches live under `client.beta.messages.batches`.
- **Haiku 5.5 thinks unless told not to**, and thinking shares `max_tokens`. Every Haiku call passes `extra_body=api_usage.HAIKU_EXTRA_BODY` (batch params take the key directly) and reads the reply with `api_usage.response_text()`, never `content[0]`: a refusal is a 200 with no text. Its tokenizer counts the same text as ~30% more tokens.
- **Cache merge conflicts:** Actions commits caches to `main`; on a local pull conflict, keep the remote version.
- **History comes from the GitHub API, not `git log`:** checkouts are shallow, and `git log --since` answers short with no error. Merged means `merged_at` is set.

## Cross-repo contracts (the highest-risk changes)

`curated-podcast-generator` breaks silently, not loudly, when one of these moves. Change both repos together; the first four are pinned in `tests/test_podcast_feed_contract.py`.

| This repo provides | Read by | Breaks how |
|---|---|---|
| `feed-podcast-{day}.json` on gh-pages, keys in `PODCAST_FEED_CONTRACT` | The podcast script at 08:05 UTC | Missing keys default; the episode changes and the run degrades |
| `generate-feed.yml` + its `run_slot` input | The Cloudflare Worker (`cloudflare/scheduler/src/index.ts`) and `deploy-scheduler.yml` | The nightly never starts; the 10:00 backstop lands after the 08:05 read |
| `refresh-editorial.yml` | The podcast's review job (scheduler PAT) | The episode review stops landing in `feed-local` |
| `_changes`, `date_published` in `weekly-state-article.json` on main | The Sunday Meta Moment (`get_upstream_week_changes`) | That half of the segment goes empty |
| `_actions`, `_verdict` in `weekly-state-article.json` on main | The daily roadmap fixer's prompt (a scheduled Claude task) | The audit's findings go back to being reported and owned by nobody |
| `feed-local.json` | The podcast's `daily-podcast.yml` | — |
| `proposals/` on main: the fixer's `queue.json`, the producer's `decisions.json` (review.html's Proposals tab) | The podcast's roadmap fixer (a scheduled Claude task) writes the queue and acts on the decisions each morning | A call is never acted on, or the tab shows a stale queue |
| The week's local stories in `feed-podcast-saturday.json`, aired or not (`local_lane_week`) | The podcast's Saturday recall (`recall_week_local`) | Saturday's roundup loses its week in the Cariboo |
| `curator-data` (private): reader data above, plus the podcast's `podcasts/email_queue.json`; `CURATOR_DATA_TOKEN` (contents + pull requests write) in both repos | Both pipelines, `review.html`, the podcast's `review_scripts.py`, the roadmap fixer | A missing checkout fails the job at import; a token without access fails the review page's save |
| The Brave Search key | Both repos' monthly cap | The podcast's research budget runs out |
| Signed digest and feed-article links (`_click_signature`, `clicks.feeds`) and the `CLICKS_KEY` secret | The podcast repo's click Worker (`cloudflare/clicks`), which also serves `/clicks` to `fetch_digest_clicks` | Every digest link answers 400, or the clicks stop arriving |

## Automation, and who fixes what

- **Bots:** `generate-feed` commits caches to `main` and deploys gh-pages; `refresh-hot` and `refresh-editorial` write gh-pages only; `weekly-maintenance` commits `config/`, logs, `feeds.opml` and `reports/` to `main`, auto-merges the discovery PR and opens the standing-preferences PR. Bot pushes and bot PRs (`GITHUB_TOKEN`) trigger no workflows, so the weekly jobs run the tests themselves before committing.
- **Scheduled Claude tasks that touch this repo** (from the podcast side): the daily **roadmap fixer** may open and merge `claude/roadmap-*` PRs here when the root cause is upstream, writes `proposals/queue.json` to main each morning and acts on the producer's calls in `proposals/decisions.json`; the weekly **roadmap triage** only reads. One-shot check-ins after a merge use `/check-nightly <PR>`, which reports and never opens a PR.
- **Before fixing a feed or podcast-pool symptom**, list open PRs and non-main branches on both repos: a fix may already be in flight from the roadmap fixer or another session.

## Decision records

| File | Covers |
|------|--------|
| [scheduling-and-ci.md](docs/decisions/scheduling-and-ci.md) | The Worker ladder, the backstop cron, `USE_SEARCH_APIS`, the `validate` job |
| [scoring.md](docs/decisions/scoring.md) | Ranked slot fill, fitted weights, the deep-scoring reserve, the review corpus, source verdicts |
| [podcast-pool.md](docs/decisions/podcast-pool.md) | Holdover, the theme reserve, raw theme scores, targeted rescore, content exclusion |
| [sources.md](docs/decisions/sources.md) | The feed health agent, rediscovered URLs, comment feeds, item identity, Apple News |

Rules in `.claude/rules/`: `pipeline.md` (the 18 steps, caches, output feeds), `scoring.md` (scoring, ratings, review batch, calibration), `podcast-pool.md`, `sources.md` (sources, feed health, discovery), `ci.md` (workflows).
