# Evolution Policy Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let in-envelope tuning changes merge on their own, one at a time across both repos, measured against a 7-day baseline and reverted automatically, starting in shadow mode.

**Architecture:** One stdlib + PyYAML module, `evolution_policy.py`, in each repo. It is the same file in both, and the podcast's copy is synced by hand. It holds the envelope validator, ledger, lock, evaluator and GitHub operations, and runs as a CLI from a daily `evolution.yml`. super-rss-feed's calibration agent is the curator-side proposer. On the podcast side, a rule-based proposer reads the episode review's run signals, and a new Haiku grader in `episode_review.py` supplies the per-episode grade.

**Tech Stack:** Python 3.11, PyYAML 6.0.3 (already pinned in both locks), `urllib` for the GitHub API, GitHub Actions, the anthropic 0.40.0 SDK in super-rss-feed via `extra_body`; the podcast follows its own `create_message`/`thinking_off` helpers.

**Spec:** `docs/superpowers/specs/2026-12-04-evolution-policy-design.md` (super-rss-feed). Map: `docs/evolution-map.md`.

## Global Constraints

- `mode` starts as `shadow` in both `evolution/tunables.yaml` files. No code path merges or reverts when `mode != "live"`.
- One grade-measured change live **across both repos**. Run-health-only podcast changes may run in parallel with one.
- Spend cap: **$35/month**, both Anthropic keys combined. A cost-bearing change with no estimate is a proposal.
- Early revert, grade: the mean `overall` of 3 consecutive graded episodes is more than `max(0.3, 2 × grader_sd)` below the baseline mean, compared per weekday where a baseline episode exists.
- Early revert, health: a failed day the baseline didn't have; repair time > 2× the baseline median; or 3-day cost per episode > 1.15× baseline.
- Measurement window 7 days; final verdict `kept` | `reverted` | `inconclusive`. Retry block 14 days on knob + direction.
- Default `drift_budget` = 2 × `max_step`, measured from `baseline`.
- Scoring weights: `max_step` 0.03, bounds ±0.08 from the fitted value at enable time, a profile sums to 1.0 (±1e-6), `w_local` ≥ 0.10. One profile = one change.
- Always out of bounds: `evolution/**`, `.github/**`, `requirements*`, `CLAUDE.md`, `.claude/**`, `config/prompts.json`, `config/hosts.json`, `config/themes.json`, taste files (`news_interests.txt`, `standing_preferences.txt`, `quality_charter.txt`, `feedback_examples.txt`, `standing_notes.txt`), any key in `config/podcast.json` outside `runtime`.
- Ledger is public: metric aggregates only. Never ratings, notes, verdict text or mail.
- Every file write goes through `atomic_write_json` / `atomic_write_text`; workflows commit via `git_push_retry.sh` (super-rss-feed) or `./.github/actions/commit-push` (podcast).
- Tests stub the network and the Anthropic client; no test spends money or touches committed state (podcast: tmp-path any `podcasts/` file).
- No new dependencies. Grader spend about $0.002 an episode; it grades twice per episode while `mode == "shadow"`.

## Review Focus

1. **The other repo's ledger is unreachable** (network, 404, malformed): the global lock must read as *held*, never free. → Task 3 test `test_remote_ledger_failure_holds_lock`.
2. **A skipped episode** (exit 75/76, no script) inside a window: "3 consecutive" means 3 consecutive *graded* episodes; a gap neither triggers nor resets, and the window extends by the missing days up to 10 days. → Task 4 test `test_skipped_episode_does_not_count`.
3. **Float steps and rounding** (0.05 vs 0.05000000001, weights summing to 0.9999999): compare with a 1e-9 tolerance and never flag rounding as a violation. → Task 1 test `test_float_step_tolerance`.
4. **`main` moved under an open auto-tune PR** (cache commits every night): the head must be re-validated and re-tested on the current SHA. A merge conflict closes the PR and records `proposal`, and the revert path does the same and alerts. → Task 5 tests `test_conflicting_pr_becomes_proposal` and `test_revert_conflict_alerts`.
5. **The calibration agent and the envelope disagree** (`max_step` or bounds differ): the stricter of the two wins, and a test pins that every calibration knob sits inside the envelope. → Task 1 test `test_calibration_bounds_inside_envelope`.

---

## File structure

| Repo | Path | Responsibility |
|---|---|---|
| both | `evolution_policy.py` | Envelope load/validate, ledger, lock, evaluator, GitHub ops, CLI (`propose`, `evaluate`, `summary`) |
| both | `evolution/tunables.yaml` | Envelope + `mode` + repo identity + other repo's raw ledger URL |
| both | `evolution/ledger.jsonl`, `evolution/health.jsonl` | Append-only records (start empty) |
| both | `.github/workflows/evolution.yml` | Daily evaluate; podcast also proposes |
| both | `tests/test_evolution_policy.py` | Unit tests for the module |
| super | `calibration_agent.py`, `.github/workflows/weekly-maintenance.yml` | One-change cap; branch + PR instead of a commit to `main`; weight knobs |
| podcast | `podcast_generator.py`, `config/podcast.json` | Reliability constants read from the `runtime` block |
| podcast | `episode_review.py`, `.github/workflows/daily-podcast.yml` | Grader → `podcasts/grades.jsonl`; Sunday ledger summary in the review feed |
| both | `CLAUDE.md`, `docs/runbooks/evolution.md` (super) | Standing policy section; ruleset steps for the producer |

---

### Task 1: Envelope (super-rss-feed)

**Files:**
- Create: `evolution_policy.py`, `evolution/tunables.yaml`, `evolution/ledger.jsonl` (empty), `evolution/health.jsonl` (empty), `tests/test_evolution_policy.py`

**Interfaces:**
- Produces:
  - `load_envelope(path: Path = ENVELOPE_PATH) -> dict`: keys `mode`, `repo`, `peer_ledger_url`, `peer_repo`, `spend_cap_usd`, `forbidden_paths: list[str]`, `knobs: dict[str, dict]`, `groups: dict[str, dict]`.
  - `Knob` entries hold `file, path: list[str], type, min, max, max_step, baseline, drift_budget, signal, cost_bearing, cost_per_unit_usd_month | None, proposal_only: bool`.
  - `check_knob(knob: dict, old: float, new: float) -> list[str]`: returns violation strings; empty means OK.
- `tunables.yaml` content:
  - `mode: shadow`, `repo: zirnhelt/super-rss-feed`, `peer_repo: zirnhelt/curated-podcast-generator`, `peer_ledger_url: https://raw.githubusercontent.com/zirnhelt/curated-podcast-generator/main/evolution/ledger.jsonl`, `spend_cap_usd: 35`.
  - Every knob from `config/calibration_bounds.json`, same `min`/`max`/`max_step`, `baseline` = current config value, `signal: both`.
  - `groups.scoring_weights.{general,news,podcast}`: `file: config/scoring_weights.json`, members with bounds ±0.08 of current, `max_step: 0.03`, `sum: 1.0`, `floors: {w_local: 0.10}`.
  - `source_enable` as `proposal_only: true`.
  - The forbidden-path list from Global Constraints.

- [ ] **Step 1: Write failing tests.**
  - `test_load_envelope_shadow_by_default`: `load_envelope()["mode"] == "shadow"`.
  - `test_check_knob_bounds`: `min_claude_score` 13→9 gives a violation containing `"below min"`.
  - `test_check_knob_step`: 13→20 gives one containing `"max_step"`.
  - `test_check_knob_drift_budget`: baseline 13, 19→22 with max_step 3 gives `"drift"`.
  - `test_float_step_tolerance`: story_cluster 0.60→0.65 passes.
  - `test_calibration_bounds_inside_envelope`: for every `calibration_bounds.json` knob, envelope `min >= cb.min`, `max <= cb.max`, `max_step <= cb.max_step`.
  - `test_weights_floor_and_sum`: the group check rejects `w_local` 0.08 and a sum of 0.97.
- [ ] **Step 2:** Run `python -m pytest tests/test_evolution_policy.py -q`. Expect FAIL (`ModuleNotFoundError`).
- [ ] **Step 3:** Implement `load_envelope`, `check_knob`, and `check_group(group: dict, old: dict[str,float], new: dict[str,float]) -> list[str]`. Use `yaml.safe_load`. Compare with tolerance 1e-9. The effective step is `min(envelope, calibration_bounds)` where both list the knob.
- [ ] **Step 4:** Run the same command. Expect PASS. Then run `python config_loader.py` and the full suite. Expect PASS.
- [ ] **Step 5:** Commit `evolution: envelope and tunables.yaml (shadow)`.

### Task 2: Diff validator (super-rss-feed)

**Interfaces:**
- Consumes: Task 1.
- Produces:
  - `json_changes(old_doc: dict, new_doc: dict, prefix: list[str] = []) -> list[tuple[list[str], Any, Any]]`
  - `validate_change(env: dict, changed_files: list[str], file_docs: dict[str, tuple[dict, dict]], projected_monthly_usd: float | None) -> Verdict`, where `Verdict = TypedDict(auto_ok: bool, knob: str | None, old: Any, new: Any, signal: str | None, reasons: list[str])`.

- [ ] **Step 1: Write failing tests.**
  - `test_one_knob_ok`
  - `test_two_knobs_is_proposal` (reason `"more than one"`)
  - `test_unlisted_key_is_proposal`
  - `test_forbidden_file_is_proposal`: one case each for `.github/workflows/x.yml`, `evolution/tunables.yaml` and `config/prompts.json`.
  - `test_podcast_json_outside_runtime_is_proposal`: changing `trace` is refused.
  - `test_cost_bearing_over_cap_is_proposal`: projected 35.01.
  - `test_cost_bearing_without_estimate_is_proposal`
  - `test_proposal_only_knob`
  - `test_weight_profile_counts_as_one`
- [ ] **Step 2:** Run the tests and confirm they fail.
- [ ] **Step 3:** Implement. A non-JSON changed file is a violation unless forbidden-matching already flagged it. Match `forbidden_paths` with `fnmatch`.
- [ ] **Step 4:** Run the tests and confirm they pass.
- [ ] **Step 5:** Commit `evolution: diff validator for hard stops`.

### Task 3: Ledger, lock, retry block (super-rss-feed)

**Interfaces:**
- Produces:
  - `append_entry(entry: dict, path: Path = LEDGER_PATH) -> None`: read, append, `atomic_write_text`.
  - `read_ledger(path: Path) -> list[dict]`
  - `fetch_peer_ledger(url: str, timeout: float = 10) -> list[dict] | None`: `None` on any failure.
  - `lock_holder(own: list[dict], peer: list[dict] | None, signal: str) -> dict | None`: returns the entry holding the lock. `peer is None` returns a synthetic `{"id": "peer-unreachable"}` for grade-measured signals.
  - `retry_blocked(ledger: list[dict], knob: str, direction: int, today: date) -> date | None`
- Entry schema, keys pinned:
  - identity: `id, repo, mode, knob, old, new, direction, signal`;
  - intent: `hypothesis, metric, expected_direction`;
  - lifecycle: `pr, head_sha, merged_at, status, outcome, reason, blocked_until`;
  - evidence: `baseline, after, confounders`.
  - `status` is one of `measuring | closed`. `outcome` is one of `kept | reverted | inconclusive | would_merge | would_revert | proposal | None`.

- [ ] **Step 1: Write failing tests.**
  - `test_lock_free_when_closed`
  - `test_lock_held_by_own_measuring`
  - `test_lock_held_by_peer_grade_change`
  - `test_peer_health_only_does_not_block_health_change`
  - `test_remote_ledger_failure_holds_lock`
  - `test_retry_blocked_14_days_same_direction_only`: a revert on 12-01 blocks until 12-15 for +1, but -1 is free.
  - `test_shadow_would_merge_holds_lock_in_shadow`: so shadow mimics one-at-a-time.
- [ ] **Step 2:** Run the tests and confirm they fail.
- [ ] **Step 3:** Implement. `fetch_peer_ledger` uses `urllib.request` with the repo's CA env, as `guard.py._github` does.
- [ ] **Step 4:** Run the tests and confirm they pass.
- [ ] **Step 5:** Commit `evolution: ledger, global lock, retry block`.

### Task 4: Evaluator (super-rss-feed)

**Interfaces:**
- Consumes: Task 3 entries.
- Produces:
  - `baseline_window(series: list[dict], merged_at: date, excluded: set[date], days: int = 7) -> list[dict]`
  - `grade_regressed(baseline: list[dict], after: list[dict], grader_sd: float) -> str | None`: returns a reason or `None`. Uses `overall` and the `date` weekday.
  - `health_regressed(baseline: list[dict], after: list[dict]) -> str | None`: health rows are `{date, failed: bool, repair_minutes: float | None, cost_per_episode: float | None}`.
  - `decide(entry: dict, grades: list[dict], health: list[dict], grader_sd: float, today: date, confounders: list[dict]) -> tuple[str, str]`. The first value is one of `continue | revert | kept | inconclusive`.
  - `backtest(change_history: list[dict], health: list[dict]) -> list[dict]`

- [ ] **Step 1: Write failing tests.** Fixtures build synthetic series.
  - `test_three_bad_episodes_revert`: baseline mean 3.8, three at 3.3, sd 0.1 → `revert`.
  - `test_two_bad_one_good_continues`
  - `test_drop_within_noise_continues`: sd 0.3, drop 0.5 < 0.6.
  - `test_weekday_compare`: the baseline Tuesday is low, so a low Tuesday after doesn't count.
  - `test_skipped_episode_does_not_count`
  - `test_window_extends_max_10_days`
  - `test_new_failed_day_reverts`
  - `test_repair_time_doubles_reverts`
  - `test_cost_up_16pct_reverts`
  - `test_day7_kept`
  - `test_fixer_touched_envelope_file_inconclusive`
  - `test_backtest_runs_on_change_history_shape`: uses a two-entry sample of the real `calibration_memory/change_history.json` shape.
- [ ] **Step 2:** Run the tests and confirm they fail.
- [ ] **Step 3:** Implement. A health-only signal ignores grades and vice versa. `both` reverts on either.
- [ ] **Step 4:** Run the tests and confirm they pass.
- [ ] **Step 5:** Commit `evolution: evaluator with weekday baseline and revert rules`.

### Task 5: GitHub operations and CLI (super-rss-feed)

**Interfaces:**
- Consumes: Tasks 1-4.
- Produces:
  - `gh(method: str, path: str, body: dict | None = None) -> dict`: urllib, `GITHUB_TOKEN`, 15 s timeout.
  - `open_pr(branch: str, title: str, body: str, label: str) -> int`
  - `dispatch_tests(ref: str) -> None`: POST `actions/workflows/tests.yml/dispatches`.
  - `wait_for_check(sha: str, name: str = "pytest", timeout_s: int = 1500) -> str`: returns the conclusion or `"timeout"`.
  - `merge_pr(number: int, sha: str) -> bool`: squash, with `sha` pinned so a moved head refuses.
  - `open_revert_pr(entry: dict) -> int | None`
  - `collect_health(day: date, workflow: str) -> dict`: Actions API runs for that UTC day. `failed` = no successful run that produced the day's output. `repair_minutes` = first failure → next success.
  - `collect_confounders(since: datetime, paths: list[str]) -> list[dict]`: commits to `main` since `merged_at` touching envelope files, `config/feedback_examples.txt`, `feeds.opml`, or authored on `claude/roadmap-*` merges. Each is `{sha, author, paths, kind}`, where `kind` is one of `trainer | fixer | discovery | heal | other`.
  - `ensure_labels() -> None`: idempotently creates `auto-tune`, `auto-tune-revert` and `cross-repo-proposal`.
  - `open_cross_repo_proposal(repo: str, title: str, body: str) -> int`: a **draft** PR labelled `cross-repo-proposal` in the peer repo, carrying a one-file branch under `docs/proposals/<date>-<slug>.md` (never config). In super-rss-feed the item is **not** written to `proposals/queue.json`, because the roadmap fixer owns that file. The fixer reads open `cross-repo-proposal` PRs instead; that's noted in the runbook.
  - `merge_pr` refuses any PR without the `auto-tune` or `auto-tune-revert` label, and any draft.
- CLI:
  - `python evolution_policy.py propose --branch B --hypothesis H --metric M`: validates the branch diff against `origin/main`. In shadow it writes `would_merge` and deletes the branch. In live it opens a PR, dispatches tests, waits, re-validates the current head and merges.
  - `python evolution_policy.py evaluate`: appends yesterday's health and decides every `measuring` entry. In live it reverts; in shadow it writes `would_revert`.
  - `python evolution_policy.py summary --days 7`: prints markdown.
  - Exit code is 0 whenever the run completes (a proposal is not an error); 1 only on a crash.

- [ ] **Step 1: Write failing tests.** Stub `gh`.
  - `test_shadow_never_calls_merge`
  - `test_live_merges_only_on_green_current_head`
  - `test_red_ci_becomes_proposal`
  - `test_conflicting_pr_becomes_proposal`: merge 405/409 → PR closed, outcome `proposal`.
  - `test_revert_conflict_alerts`: outcome `proposal` with reason `"revert failed"`.
  - `test_lock_held_stands_down`
  - `test_merge_refuses_cross_repo_label_and_drafts`
  - `test_cross_repo_proposal_is_draft_docs_only`
  - `test_confounders_classified`: fixer, trainer and discovery commits are each recognised.
- [ ] **Step 2:** Run the tests and confirm they fail.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the tests and confirm they pass. Run the full suite and confirm it passes.
- [ ] **Step 5:** Commit `evolution: GitHub ops and CLI`.

### Task 6: Calibration agent as proposer (super-rss-feed)

**Files:** modify `calibration_agent.py` (`validate_and_clamp_changes` ~720, `apply_bounded_adjustments` ~937, `_run` ~1131) and `.github/workflows/weekly-maintenance.yml` (calibration job, ~216-272). Add a test file, `tests/test_calibration_evolution.py`.

**Interfaces:**
- Consumes: `load_envelope`, `check_knob`, `check_group`.
- Behaviour when `evolution/tunables.yaml` exists:
  - `max_total_changes_per_run` is 1.
  - Knobs named `scoring_weights.<profile>` are accepted when the envelope lists the group. They are clamped by `check_group`, never via `calibration_bounds.json`.
  - The rationale becomes the PR hypothesis.
- Workflow: replace "Commit calibration results to main branch" with these steps:
  - Commit `config/` to branch `auto-tune/<date>-<knob>` and push it.
  - Run `python evolution_policy.py propose --branch …`.
  - Commit `calibration_memory/`, `CALIBRATION_LOG.md` and `evolution/ledger.jsonl` to `main` as today.
- Job permissions add `actions: write` (to dispatch `tests.yml`).

- [ ] **Step 1: Write failing tests.**
  - `test_one_change_cap_under_evolution`
  - `test_weight_proposal_clamped_by_envelope`
  - `test_no_envelope_keeps_old_caps`
- [ ] **Step 2:** Run the tests and confirm they fail.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the full suite and confirm it passes.
- [ ] **Step 5:** Commit `calibration: propose one change through the evolution path`.

### Task 7: Daily workflow + docs (super-rss-feed)

**Files:**
- Create: `.github/workflows/evolution.yml`, `docs/runbooks/evolution.md`.
- Modify: `CLAUDE.md`, `.claude/hooks/guard.py` (`STATE_PATTERNS` += `^evolution/(ledger|health)\.jsonl$`).

**Specifics:**
- **`evolution.yml`:**
  - Triggers: cron `'47 17 * * *'` (after the podcast review) plus `workflow_dispatch`.
  - Concurrency group `evolution`. Permissions: `contents: write`, `pull-requests: write`, `actions: write`.
  - Steps: checkout `main`, Python 3.11, install the lock, `python evolution_policy.py evaluate`, validate (`config_loader.py` + pytest), commit `evolution/` via `git_push_retry.sh`.
- **`docs/runbooks/evolution.md`**, three sections:
  - Producer steps: a repository ruleset on `main` requiring the `pytest` check for pull requests, with **GitHub Actions in the bypass list**, tried first on a scratch branch rule. *(Superseded 2026-12-05: not possible on a personal account; see `docs/runbooks/evolution.md`.)*
  - How to flip `mode: live`.
  - How to read the ledger.
- **CLAUDE.md:**
  - A new `## Evolution policy` section with these elements:
    - envelope = `evolution/tunables.yaml`;
    - the hard stops verbatim from the user's policy, with `$35/month`;
    - the global lock;
    - the ledger;
    - approved exceptions (feedback trainer, roadmap fixer; discovery/heal recorded as confounders);
    - shadow → live is human-only.
  - Amend the NEVER line to: "Put scoring weights, the world lane or the podcast local lane into `calibration_bounds.json` (weights live in `evolution/tunables.yaml`); zero `w_local`."
- **Test** `test_claude_md_states_policy`: the CLAUDE.md text contains `evolution/tunables.yaml` and `$35/month`.

- [ ] Steps: test → fail → implement → full suite pass → commit `evolution: daily workflow, runbook, CLAUDE.md policy`.

### Task 8: Runtime block (curated-podcast-generator)

**Files:** modify `config/podcast.json` (add `"runtime"`), `podcast_generator.py` (lines ~800, 1018, 1020, 1051, 1105, 1650, 11041) and `config_loader.py` (add `load_runtime() -> dict`). Add a test file, `tests/test_runtime_config.py`.

**Specifics:**
- Precedence is env var > `runtime` key > the current literal default.
- Keys: `expand_max_passes`, `brave_search_call_limit`, `brave_deep_dive_call_limit`, `brave_event_call_limit`, `brave_answers_call_limit`, `batch_poll_timeout_s`, `storyboard_batch_timeout_s`. Values equal today's defaults, so behaviour is unchanged.

- [ ] Write failing tests: `test_runtime_defaults_match_constants`, `test_env_overrides_runtime`, `test_runtime_overrides_default`.
- [ ] Run them and confirm they fail.
- [ ] Implement.
- [ ] Run `python -m pytest tests/ -q` and confirm it passes. `git status` must show no `podcasts/` changes.
- [ ] Commit `runtime: reliability constants read from config/podcast.json`.

### Task 9: Envelope, module and proposer (curated-podcast-generator)

**Files:**
- Copy `evolution_policy.py` from super-rss-feed verbatim.
- Create `evolution/tunables.yaml`, `evolution/{ledger,health}.jsonl`, `tests/test_evolution_policy.py`.
- Add `propose_from_signals(index: list[dict], env: dict) -> dict | None` to `evolution_policy.py`, in **both** copies.

**Specifics:**
- **`tunables.yaml`:**
  - `mode: shadow`, `repo: zirnhelt/curated-podcast-generator`, peer = super-rss-feed's raw ledger URL, `spend_cap_usd: 35`.
  - knobs = the 7 `runtime` keys:
    - `signal: run_health`;
    - Brave limits `cost_bearing: true` with `cost_per_unit_usd_month: 0.15` (one call × 30 nights × $0.005);
    - timeouts `max_step` 120 s with bounds [300, 2400] for batch and [120, 900] for storyboard;
    - `expand_max_passes` [1, 2], step 1, `cost_bearing: true`, estimate $1.50/month.
  - Forbidden paths include every `config/*.json` except `config/podcast.json#runtime`.
- **Proposer rule:** a `degraded:<segment>` signal mapped in `SIGNAL_TO_KNOB` that appears on ≥ 2 of the last 7 nights in `podcasts/reviews/index.json` → one `max_step` up for that knob. Fill `SIGNAL_TO_KNOB` from `grep -n 'degrade("' podcast_generator.py`. Only budget-exhaustion and timeout segments qualify; the implementer lists the exact names in the test.
- **Copy check:** add a test that the module's `__version__` equals a constant in each repo's test. A mismatch is caught at review, since the repos can't import each other.

- [ ] Write failing tests:
  - the Task 1-5 test file, adapted to podcast paths;
  - `test_signal_twice_in_7_proposes_one_step`
  - `test_signal_once_no_proposal`
  - `test_unmapped_signal_ignored`
- [ ] Run them and confirm they fail.
- [ ] Implement.
- [ ] Run the tests and confirm they pass.
- [ ] Commit `evolution: envelope, module and signal proposer`.

### Task 10: Grader + summary (curated-podcast-generator)

**Files:** modify `episode_review.py`, `.github/workflows/daily-podcast.yml` (review job) and `CLAUDE.md`. Create `.github/workflows/evolution.yml` (like Task 7, plus `propose`). Add a test file, `tests/test_episode_grader.py`.

**Interfaces:**
- **`grade_episode(script: str, theme: str, client) -> dict | None`:**
  - `GRADER_MODEL = "claude-haiku-5-5"`, pinned, never following env.
  - `thinking_off`, `max_tokens` 600, rubric as a cached system block.
  - Returns `{"mission":int,"source_fidelity":int,"theme_adherence":int,"rural_lens":int,"host_differentiation":int,"show_values":int,"overall":float}`, ints 1-5 and `overall` their mean. `None` on refusal or bad JSON, and it calls `degrade("review/grader", …)`.
- **`record_grade(date: str, theme: str, grades: list[dict], path: Path) -> None`:** appends `{date, weekday, theme, model, overall, dims, n}` to `podcasts/grades.jsonl`. With `n == 2` (shadow) it stores the mean and `pair_diff`.
- **`grader_sd(path: Path) -> float`:** from the shadow pairs, `sd = sqrt(mean(pair_diff²)/2)`. Default 0.3 when fewer than 5 pairs.
- **`render_ledger_summary(own: list[dict], peer: list[dict] | None) -> str`:** on Sundays (Pacific) it adds a section and a feed item, "Evolution ledger, week of …". The first Sunday after `mode` becomes `live` it says auto-merge is on.
- **CLAUDE.md:** the same policy section as Task 7, adapted (no weights; a `runtime` keys note).

- [ ] Write failing tests:
  - `test_grade_parses_json`
  - `test_grade_refusal_returns_none`
  - `test_shadow_grades_twice`
  - `test_grader_sd_from_pairs`
  - `test_sunday_summary_in_feed`
  - `test_summary_has_no_private_fields`: ledger entries holding `note` or `rating` keys are dropped.
- [ ] Run them and confirm they fail.
- [ ] Implement.
- [ ] Run the tests and confirm they pass; run the full suite and confirm it passes; `git status` must be clean of `podcasts/` changes.
- [ ] Commit `episode review: per-episode grader and weekly evolution summary`.

### Task 11: PRs

- [ ] Push `claude/gifted-euler-76q0mc` in both repos (podcast: `git -C … -c push.negotiate=true push -u origin claude/gifted-euler-76q0mc`).
- [ ] Open one PR per repo, filling each repo's `.github/pull_request_template.md`. Each body states:
  - shadow mode;
  - the runbook's ruleset step for the producer;
  - the cross-repo link to the other PR;
  - cost impact: the grader at about $0.06/month, $0.12 in the shadow week.
- [ ] Do not merge. Shadow starts when the producer merges both.
