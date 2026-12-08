# Evolution policy: design

*2026-12-04. Covers super-rss-feed and curated-podcast-generator. Builds on [docs/evolution-map.md](../../evolution-map.md). Status: **approved by the producer 2026-12-04.** Nothing here is built yet.*

## Intent

Both repos already find problems on their own (nightly run review, weekly script reviewer, rating audit, calibration agent). Today the producer reviews most fixes by hand, and the one auto-applier (calibration) never checks whether its change helped. The goal is for small tuning changes inside a defined envelope to merge on their own, be measured against a baseline, and revert themselves when they hurt. The producer then reviews only what matters.

Priorities, in order: **reliability** (fewer failed runs, faster self-repair), then **output quality** (higher script grades, better curation).

## Goals, non-goals, anti-goals

- **Goals:** one measured change at a time; automatic revert on regression; a ledger that explains every outcome; a 7-day shadow week before anything merges.
- **Non-goals:** a new tuning agent (the calibration agent stays the proposer); changes to prompts, personas, themes, mission or taste files; cross-repo auto-merge.
- **Anti-goals** (failure even if it "works"):
  - many small in-bounds steps that walk a knob somewhere bad;
  - a grade that rises because the grader is being gamed;
  - a nightly that can't commit because of new branch protection;
  - reader ratings leaking into a public ledger.

## Decisions made (producer, 2026-12-04)

| Question | Decision |
|---|---|
| Scoring weights | **In the envelope, tight bounds.** Amend the CLAUDE.md NEVER line accordingly; `w_local` keeps a floor above zero. |
| Quality floors (`gate_floor`, `min_claude_score`, `podcast_floor`, …) | **Both directions, inside bounds.** Only changing a bound counts as loosening. |
| CI on bot PRs | **The job proves green and branch protection requires `pytest`.** |
| Per-episode grade | **New pinned Haiku grader**, fixed JSON output. |
| Spend cap (hard stop 3) | **$35/month**, both Anthropic keys combined. |
| Existing actors | **Calibration agent comes under the policy** (it becomes the auto-tune proposer). **Feedback trainer and roadmap fixer keep working as today**, documented as approved exceptions. |
| Lock scope | **Global across both repos** for grade-measured changes; run-health-only podcast changes may run in parallel. |
| Discovery and feed health | **Keep running; their changes are recorded as confounders.** |

## Approaches considered

- **A. Extend what exists (chosen).** `tunables.yaml` is the auto-merge envelope. The calibration agent proposes. A small `evolution.py` per repo validates, locks, measures, reverts and writes the ledger. It reuses the existing bounds, flip-flop guard and commit paths.
- **B. Separate evolution engine.** Cleaner on paper, but it duplicates the bounds and the flip-flop logic, and two systems would edit the same config.
- **C. Run health only.** Safest, but it drops the second priority.

## Design

### 1. Envelope: `evolution/tunables.yaml` (one per repo)

- Every entry has: `file`, `path`, `type`, `min`, `max`, `max_step`, `baseline` (the value on the day live mode is enabled), `drift_budget`, `signal` (`grade` | `run_health` | `both`) and `cost_bearing` (bool).
- **Drift budget:** the net distance from `baseline` may not exceed `drift_budget` (default 2 × `max_step`) without a proposal. This is the guard against "each step looks fine". Moving the baseline is a machinery change, so the producer does it.
- **super-rss-feed entries:**
  - every knob in `calibration_bounds.json`, same bounds;
  - scoring weights per profile (`general`, `news`, `podcast`): `max_step` 0.03, bounds ±0.08 from the current fitted value, weights in a profile summing to 1 (one change = one profile), `w_local` ≥ 0.10;
  - source enable/disable is listed but proposal-only (see §6).
- **curated-podcast-generator entries:** reliability constants moved out of `podcast_generator.py` into a `runtime` block in `config/podcast.json`. This covers retries, backoff, timeouts, `EXPAND_MAX_PASSES` and the four `BRAVE_*_CALL_LIMIT`s (cost-bearing). No prompt, theme, host or editorial keys.
- **A test asserts** that every `calibration_bounds.json` knob sits inside `tunables.yaml`, so the two can't disagree.
- `tunables.yaml` also carries `mode: shadow | live`. Only a human flips it, because the file is machinery (hard stop 4).

### 2. Hard-stop enforcement: the diff is the authority

Before any merge, `evolution.py validate` checks the PR diff against the envelope. Each item below sends the change to a proposal instead:

- Any changed file other than an envelope file.
- Any changed key not listed in `tunables.yaml`.
- Any value outside `[min, max]`.
- Any step larger than `max_step`.
- A move past the drift budget.
- More than one envelope entry changed (a weight profile counts as one).
- A cost-bearing change whose projected combined spend exceeds $35/month.

The projection is the trailing 30-day spend (the `api_usage` series here, `cost_usd` from the podcast's run reports) plus the change's estimated delta. If no estimate exists, it's a proposal.

These paths are always out of bounds: `evolution/**`, `.github/**`, `requirements*`, `config/prompts.json`, `config/hosts.json`, `config/themes.json`, all taste files, `CLAUDE.md`, `.claude/**`. The guard is the validator itself, not the proposer's good behaviour.

### 3. Auto-merge path

1. The calibration agent (Saturday) is capped at **1 change** when evolution is on (`global_caps.max_total_changes_per_run` read from the policy). It writes the change to a branch `auto-tune/<date>-<knob>` instead of committing to `main`.
2. `evolution.py open` creates the PR. It is labelled `auto-tune`, and the body carries the hypothesis, the metric it should move, the expected direction and the knob's ledger history.
3. The job dispatches `tests.yml` on the branch (`workflow_dispatch` is the one event `GITHUB_TOKEN` can trigger). That puts a real `pytest` check on the head SHA. The job waits for it, and it also runs `config_loader.py` + pytest itself.
4. Validate (§2) → merge with `--squash` only if `pytest` is green on the current head **and** the lock is free.
5. **Branch protection:** a repository ruleset on `main` requiring `pytest` for **pull-request merges**, with GitHub Actions as a bypass actor so the nightly cache commits, weekly jobs and podcast state commits keep pushing directly. **This must be verified on a test branch before it is enabled.** A ruleset that blocks bot pushes would stop the nightly, which breaks priority 1. If bypass can't be configured, fall back to the job-enforced gate alone and say so.
6. **The producer applies the ruleset.** Repo settings are outside what a session or a bot should change.

### 4. One live change: the lock

- **Lock = the ledger's last entry for that repo with `status: measuring`.** An open PR labelled `auto-tune` also counts. While either exists, the proposer stands down.
- **The lock is global across both repos** for grade-measured changes (producer, 2026-12-04). The episode grade depends on both the curator's pool and the podcast's run, so a curator change and a podcast change measured in the same week can't be told apart. Run-health-only podcast changes (timeouts, retries) may run in parallel, because they are measured by their own segment's health.
- **Confounders are recorded, not blocked.** During a measurement window, the evaluator lists every other commit to the envelope's files and to the trainer/fixer/discovery/heal outputs in the ledger entry. If the roadmap fixer touched an envelope file, the verdict becomes `inconclusive`, which reverts like a regression (v1.3.0).

### 5. Evidence and rollback

- **Grade:** a nightly Haiku grader in the podcast's `review` job, after the episode ships.
  - Pinned model ID; thinking off; fixed JSON with 6 dimensions taken from the weekly reviewer's 13 (mission alignment, source fidelity, theme adherence, rural lens, host differentiation, show values), each 1-5, plus `overall`.
  - Roughly $0.002 an episode (about 8k input tokens with the rubric cached, about 300 out).
  - Stored in `podcasts/grades.jsonl` (public: scores only, no producer notes).
  - During the shadow week each episode is graded **twice** to measure the grader's own noise (SD).
- **Run health**, from the Actions API (already read by `episode_review.py`):
  - **Failure rate:** a day with no feed by 08:05 UTC, or no episode by the listener's morning.
  - **Time to self-repair:** first failed run → next green run on the same day.
  - **Cost per episode:** list price.
  - Written nightly to `evolution/health.jsonl` in each repo.
- **Baseline:** the 7 days before the merge, minus days that were themselves inside another change's window. Seven days gives one episode per theme.
- **Early revert, grade:** the `overall` mean of 3 consecutive episodes falls more than `max(0.3, 2 × grader SD)` below the baseline mean, **compared per weekday where a baseline episode exists**.
- **Early revert, health:** any failed day the baseline didn't have, a repair time over 2× the baseline median, or 3-day cost per episode more than 15% above baseline.
- **Final verdict from day 7, at the latest day 14:** `kept` or `reverted`. `kept` needs 7 graded nights and 7 health rows, against baselines of 5+ nights (grades from the same grader model and rubric); otherwise `inconclusive`, which reverts (v1.3.0). The window ends yesterday, so each night is judged the day after; a night with zero runs or no health row is failed; no data at all past day 10 reverts (v1.4.0).
- **Revert path:** `evolution.py revert` opens a `git revert` PR labelled `auto-tune-revert`, runs the same CI gate, then merges. Revert merging is allowed past the lock. If the revert conflicts or CI is red, it opens a proposal and alerts in the nightly review.
- **Retry block:** the knob **and direction** are blocked for 14 days. The proposer reads the block from the ledger; the existing flip-flop guard stays as well.
- **Test:** a simulated regression fixture (synthetic `grades.jsonl` / `health.jsonl`) drives revert end to end against a stubbed GitHub API.

### 6. Existing actors

- **Calibration agent:** under the policy, as above.
- **Feedback trainer, roadmap fixer:** unchanged, listed in CLAUDE.md as approved exceptions. Their commits during a window are recorded as confounders.
- **Discovery and feed health (producer, 2026-12-04):** heal (retire unrecoverable / restore reachable) is reliability self-repair and stays as it is. Discovery's auto-adds (about 4 a week) are recorded as confounders. Source enable/disable by the evolution system itself is proposal-only, because a new source bypasses the attribution review a human does when merging a feed.

### 7. Ledger: `evolution/ledger.jsonl` (one per repo)

- Each entry holds:
  - `id`, `repo`, `mode` (shadow/live), `knob`, `old`, `new`, `diff`;
  - `hypothesis`, `metric`, `expected_direction`, `pr`, `merged_at`;
  - `baseline` and `after` (metric means, n, SD), `confounders`;
  - `outcome` (`kept` / `reverted` / `inconclusive` / `would_merge` / `would_revert` / `proposal`), `reason`, `blocked_until`.
- **Public repo:** metric aggregates only. Never ratings, rating notes, producer verdict text or listener mail.
- Written through the existing atomic-write helpers and commit paths (`git_push_retry.sh` / `commit-push`).
- **Weekly summary:** `episode_review.py` adds a Sunday section and feed item summarising both repos' ledgers (super-rss-feed's read from `main`). super-rss-feed already subscribes to `episode-reviews.xml`, so the curator picks it up as a source. The summary also carries the shadow→live announcement.

### 8. Cross-repo learning

Either repo's evaluator or reviewer may open a **draft PR labelled `cross-repo-proposal`** in the other repo. The merge job refuses any PR without `auto-tune`, and the `merge` hook already denies drafts. In super-rss-feed the item also goes into `proposals/queue.json`, so it shows in the Proposals tab.

### 9. Shadow mode

- `mode: shadow` for 7 days. Every step runs (propose, validate, CI, measure); the merge and the revert are replaced by ledger entries `would_merge` / `would_revert`.
- The calibration agent's output goes to the ledger only, **not** to `main`, during shadow. This is a behaviour change: no calibration change lands that week.
- Shadow also back-tests the evaluator over `calibration_memory/change_history.json` against the grades and health history that exist, so the week tests more than one or two live decisions.
- At the end, the nightly review carries the shadow summary. Auto-merge stays off until the producer flips `mode: live`.

### 10. CLAUDE.md

Add a standing "Evolution policy" section to each repo's CLAUDE.md covering the envelope, hard stops, the lock, the ledger and the approved exceptions. Amend super-rss-feed's NEVER line on scoring weights to: *never put them in `calibration_bounds.json`; they live in `evolution/tunables.yaml`; never zero `w_local`.*

## Constraints

- No new dependencies (PyYAML is already pinned in both repos).
- New spend: the grader, about $0.06/month (about $0.12 in the shadow week).
- Every write is atomic; every bot commit goes through the existing helpers.
- The cross-repo contracts table is untouched. `weekly-state-article.json` keys stay as they are.

## Left to the builder

- Exact grader rubric wording, without changing the dimensions.
- The cost-delta estimate per cost-bearing knob.
- Where `evolution.py` sits in the weekly workflow versus a new daily `evolution.yml`. The evaluator runs daily after the podcast's review, on GitHub cron, since a late check costs nothing.

