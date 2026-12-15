# Evolution map: feedback loops in super-rss-feed and curated-podcast-generator

*Draft for review, 2026-12-04. Step 1 of the evolution policy. Nothing in this file changes behaviour. Where I read code or config I say what it does; where I inferred, I say so.*

## In short

- **Most of the machinery already exists.** There is a weekly agent that auto-applies bounded config changes (`calibration_agent.py` + `config/calibration_bounds.json`), a nightly run review that feeds a roadmap, a weekly script reviewer, a ratings trainer, and a proposal queue for taste and direction. The new work is *measurement, rollback and a single-change discipline* around them, not a new tuner.
- **The envelope mostly exists too**: `calibration_bounds.json` already has per-knob `min`/`max`/`max_step`, `global_caps`, a flip-flop guard and a `forbidden` list. `tunables.yaml` should extend it, not fork it.
- **Three gaps stop the policy as written from working today**: there is no per-episode grade, bot PRs cannot run CI, and neither repo has branch protection. Details in "Where it falls short".

## Loops in super-rss-feed

| # | Loop | Cadence | Reads | Can change | Human in loop? |
|---|------|---------|-------|------------|----------------|
| S1 | **Calibration agent** (`calibration_agent.py`, Haiku 5.5) | Sat 13:23 UTC | `calibration_stats_cache.json` (per-run stats), reader-audit summary, own memory in `calibration_memory/` | Whitelisted knobs in `limits.json`, `podcast_schedule.json`, `feed_slots.json`, `scoring_modifiers.json`, `source_preferences.json`; keyword additions. Clamped to bounds, max 6 changes/run, 3 files/run, flip-flop guard over 4 runs/weeks | **No.** Commits straight to `main` (`[skip ci]`) after running pytest inside the job. No PR, no outcome check, no rollback |
| S2 | **Feedback trainer** + archive (`feedback_trainer.py`, `feedback_archive.py`) | Weekly | Reader ratings in private `curator-data` | `config/feedback_examples.txt`: the examples injected into scoring prompts | No. Auto-written. *This is prompt text that shapes editorial judgment (see hard stop 2).* |
| S3 | **Standing preferences** (`standing_preferences.py`) | Weekly | Notes on "bad" ratings | Opens a PR against `config/standing_preferences.txt`; merge adopts, close declines | **Yes**, always. The model for "proposal" |
| S4 | **Rating audit** (`article_review_audit.py`, `corpus_alignment_report.py`, `score_scrub_report.py`) | Weekly | Ratings vs pipeline scores | Reports and `weekly_metrics.jsonl` only. `fit_reader_model()` orders the nightly review batch. `scoring_weights.json` is *fitted against ratings* (decisions/scoring.md) but no script writes it (grep: only read) | Reports only |
| S5 | **Feed discovery + integrate** | Weekly | Brave queries, Haiku scoring | `feeds.opml`: adds feeds scoring ≥ 65 via an **auto-merged PR** (tests run in-job) | No for adds at threshold |
| S6 | **Feed health agent** (`integrate_discoveries.py --heal`) | Weekly | Feed failure history | `feeds.opml`: retires, restores, rediscovers URLs; writes `FEED_HEALTH_LOG.md` | No |
| S7 | **Weekly report** (`generate_weekly_report.py`) | Weekly | The agents' records (`change_history.json`, discovery and health actions) | `weekly-state-article.json`: `_changes`, `_actions`, `_verdict`. Read by the podcast's Meta Moment and roadmap fixer | No |
| S8 | **Proposal queue** (`proposals/queue.json`, `decisions.json`) | Daily write by the roadmap fixer; producer decides in `review.html` | Podcast-side findings | Nothing directly; the producer's call is acted on next morning | **Yes** |
| S9 | **Reliability scaffolding**: Worker ladder with 07:00 backup rung and `0 10 * * *` backstop cron; `preflight` stand-down; hot refresh; `validate` job that never fails; guard hooks (`spend`, `merge`, `stop`) | Nightly / on tool call | Actions state, git | Starts or skips runs; blocks paid scripts and CI-less merges in Claude sessions | Partly |

## Loops in curated-podcast-generator

| # | Loop | Cadence | Reads | Can change | Human in loop? |
|---|------|---------|-------|------------|----------------|
| P1 | **Daily episode review** (`episode_review.py`) | After the day's last trigger | Actions API (what happened to runs) + the generating job's log; templated numbers, one Haiku call for prose | `reviews/episode-review-*.html`, `episode-reviews.xml` (super-rss-feed **subscribes to it as a source**), `ROADMAP.md` (an item lands on its Nth sighting), `roadmap_ledger.json`; dispatches `refresh-editorial.yml` | No, but it only writes findings |
| P2 | **Adherence heatmap** (8 columns: frame, order, bridges, question, stances, beats, landing, theme fit) | Nightly, inside P1 | Storyboard fidelity (model-judged) and job-log counts | Page only. The code comment says "never a signal" | n/a |
| P3 | **Weekly script reviewer** (`review_scripts.py`, Sonnet) | Sunday, GitHub cron | Last 7 scripts + citations, config, recent prompt diffs, producer verdicts | `reviews/review_<date>.md`: 13 dimensions scored 1-5 *inside prose*, plus a "lever" recommendation per finding. Applies nothing | Findings only; humans act |
| P4 | **Standing notes** (`standing_notes.py`) | Weekly | Correction and feedback emails (untrusted) | PR against `config/standing_notes.txt` | **Yes**, merge or close |
| P5 | **Roadmap fixer** (scheduled Claude task, described in this repo's CLAUDE.md) | Daily | `ROADMAP.md`, review pages, open PRs | Opens **and merges** `claude/roadmap-*` PRs in super-rss-feed when the root cause is upstream; writes `proposals/queue.json` | Partly. It is already an auto-merging actor |
| P6 | **In-run self-repair**: `degrade()` records and exit codes 75-79, `recover` stage (re-renders orphaned episodes), idempotent `check-episode`, 3-slot ladder, money preflight, billing-wall detection, polish/section validators, tell-scoring, phrase ledger | Per run | Its own run | Falls back and records; never changes config | No |
| P7 | **Weekly anchor and super-cycles** | Weekly / rotating | Last N weeks of citations | Pins the week's framing in `weekly_anchor_state.json` | No |

## Where it falls short (against the new policy)

1. **No per-episode grade exists.** P3 is weekly, grades a 7-script batch in prose, and its grader model has already changed (hence the `CLAUDE_REVIEW_MODEL` pin). P2's cells are model-judged and explicitly "never a signal". The producer's verdicts are real but sparse and private. "Three consecutive episodes below threshold" has nothing to read yet.
2. **Run health is derivable but not recorded.** P1 reads the Actions API nightly, so failure rate and time-to-repair can be computed. Cost per episode is already in P1's trends (`cost_usd`) and in `api_usage` on this side. Nothing stores them as a series.
3. **S1 changes up to 6 knobs a week and never checks the result.** Under a one-change-at-a-time rule its effects can't be attributed. It also commits to `main` with no PR, so there's no hypothesis on record beyond `change_history.json` rationale text.
4. **Bot PRs can't run CI.** `GITHUB_TOKEN` pushes and PRs trigger no workflows, so `tests.yml` never sees them. That's why every weekly job runs pytest itself. "Open a PR, require CI to pass, then merge" needs either a PAT/App token (hard stop 4: secrets) or the merge job running the suite itself.
5. **Neither repo has branch protection** (checked via the API: both 404). `allow_auto_merge` is on, so `gh pr merge --auto` would merge *immediately* with no required check. Today the safety is the `merge` hook, which only binds Claude sessions.
6. **The reviewer's output isn't machine-readable.** A score parsed out of 16k tokens of prose is brittle.
7. **The podcast has almost no tunable config.** Its levers are prompt text (hard stop 2), themes (editorial), and constants in `podcast_generator.py` (`EXPAND_MAX_PASSES`, `BRAVE_*_CALL_LIMIT`, timeouts, retries), which are code, not config.
8. **Existing behaviour already crosses the new hard stops.** S2 auto-writes prompt-shaping examples. S5 auto-adds sources (fine under "source enable/disable"). P5 auto-merges across repos (policy step 6 says cross-repo is never auto-merged). Each needs a decision: grandfather, or bring under the policy.
9. **Cross-repo evidence is one-way and manual.** P1's feed flows into super-rss-feed as a source, and `weekly-state-article.json` flows the other way, but neither carries a "this finding applies to your repo" signal.

## Conflicts with existing repo rules (need your call)

- **CLAUDE.md NEVER list:** *"Put scoring weights, the world lane or the podcast local lane into `calibration_bounds.json`; zero `w_local`."* The policy lists scoring weights as tunable. Weights are fitted against ratings, not tuned by an agent.
- **Hard stop 5 vs threshold knobs.** Lowering `gate_floor`, `min_claude_score` or `podcast_floor` admits more content. That is arguably "loosening a guardrail." It needs a definition.
- **`$[CAP]`** in hard stop 3 is unfilled. For scale, September 2026 was $31.21 billed across both keys.
- **Privacy.** Ratings and producer verdicts live in private `curator-data`; both code repos are public. A public `ledger.jsonl` can hold metric *deltas*, not rating rows, notes or verdict text.

## Not mapped

I didn't read `podcast_generator.py` (14.8k lines) beyond its documented rules, the Cloudflare Worker code, or `curator-data`. The roadmap fixer's actual prompt isn't in either repo. I only know it from CLAUDE.md.
