# Evolution policy: operations

Design: [`docs/superpowers/specs/2026-12-04-evolution-policy-design.md`](../superpowers/specs/2026-12-04-evolution-policy-design.md). Standing rules: CLAUDE.md → Evolution policy.

## The producer's one-time setup (before `mode: live`)

Repo settings are yours, not a bot's or a session's.

1. **Branch ruleset on `main`, in both repos** (Settings → Rules → Rulesets → New branch ruleset):
   - Target: the default branch.
   - Rule: **Require status checks to pass**, with check `pytest`.
   - **Bypass list: add the GitHub Actions app ("Repository admin" role alone is not enough).** The nightly cache commits, the weekly jobs, the podcast's state commits and this ledger all push straight to `main`; a ruleset without that bypass stops every one of them, which is the first priority (reliability) broken.
   - Try it first with the ruleset's enforcement set to **Evaluate**, then read the rule insights after one nightly: a bot push listed as "would have been blocked" means the bypass is wrong. Switch to **Active** only when the insights are clean.
   - If the bypass can't be made to work, leave the ruleset off. The job-side gate still holds: `evolution_policy.py` merges only when `pytest` is green on the exact head SHA, and refuses drafts, unlabelled PRs and moved heads.
2. Labels are created on first live use (`auto-tune`, `auto-tune-revert`, `auto-tune-proposal`, `cross-repo-proposal`).

## Shadow week → live

1. Both repos start at `mode: shadow` in `evolution/tunables.yaml`. To restart the shadow clock (after fix pairs 1-4 merged), run `python evolution_policy.py start-shadow` in **both** repos and commit `evolution/ledger.jsonl`: it appends one `shadow_start` row (once per day), and `summary` reports only from it on.
2. After 7 days, read the Sunday ledger summary in the podcast's episode review, and the ledgers: every `would_*` row, and the grader's measured noise (`podcasts/grades.jsonl` pairs). `summary` (in the job summary of both `evolution.yml` runs and the weekly calibration job) counts them by reason class and carries a false-revert backtest: a no-op change replayed on every night since the marker (its baseline reads the nights before, as `evaluate` does), and the share of closed windows that would have reverted (no-data windows left out; windows overlap; confounders not replayed). The first no-op window closes 8 days after the marker; read it at 15+ days.
3. To go live: set `mode: live` in **both** `evolution/tunables.yaml` files in a PR of your own. The validator refuses any auto-tune diff that touches `evolution/`, so this can only come from you. The next nightly review announces it.
4. On the first live run, check that the job could read the PR's check-runs (`checks: read`): a 403/404 in `wait_for_check` fails every merge red and leaves every revert `stuck`.

## Reading the ledger

`evolution/ledger.jsonl` is append-only: a change is re-appended under the same `id` each time its status moves, and the last row per `id` is current (`evolution_policy.current_entries`).

| `outcome` | Meaning |
|---|---|
| `null` + `status: merging` | Live: reserved and pushed to main; `merge-reserved` is running its CI. Holds the lock |
| `null` + `status: measuring` | Merged (live), inside its window (day 7, waiting up to day 14 for evidence) |
| `would_merge` | Shadow: would have merged; measured as if it had |
| `would_keep` / `would_propose` / `would_skip` | Shadow (v1.7.0): `kept` / `proposal` / `skipped` as live would have recorded them. A `mode: shadow` row never carries a live outcome |
| `kept` | Live: no regression, with 7 graded nights and 7 health rows, against a baseline of 5+ nights from the same grader model and rubric |
| `reverted` / `would_revert` | Regressed, inconclusive (`reason` starts `inconclusive:`), or no health (or grade) rows at all past day 10 (`no data:`); `blocked_until` is +14 days |
| `inconclusive` | Rows from before v1.3.0 only. Too little evidence by day 14, a thin baseline, or an envelope confounder is now reverted |
| `proposal` | Outside the envelope, CI red, merge refused, or the lock taken during CI (`lock taken during CI: …`): yours to decide |
| `skipped` | Lock held or retry-blocked; nothing was opened |

**`status: stuck`** means a revert failed (conflict or red CI). The change may still be live, and it holds the lock for both repos until you revert it by hand and append a row with the same `id` and `"status": "closed"`. Until then `evaluate` exits 1, so `evolution.yml` is red every day.

**A `merging` row older than 2 hours** means the run died between reserving the change and settling it (v1.5.0). It holds the lock and `evaluate` exits 1. Once its PR is merged or closed, `evaluate` settles the row from the PR (`reason` says "settled from"). If no PR was ever opened, `evaluate` releases it after an hour and deletes its branch (a `::warning::`); an open PR stays red until you close or merge it. The peer's measurement windows are left out of every baseline; on a day the peer ledger can't be read, no change is judged (red while something is measuring, a warning otherwise; past day 14 it is inconclusive), and no merge happens, run-health ones included.

Run health (v1.4.0): `evaluate` backfills every night since the last `health.jsonl` row (up to 14), and judges the window up to yesterday. A night with zero runs, or with no row while a later night has one, is failed; repaired nights (a failure before the night's first success) revert only when there are 2+ of them, at a higher share than the baseline's, with median repair over 2× max(baseline median, 30 min). A failed input (runs, reconcile, grades, confounders) is reported as `::error::` and exits 1 after every change is judged; on a day an input a change is measured on failed, only a regression may close it (never `kept`, never `no data:`).

The lock fails closed: any row without an `id`, or with a status other than `closed`, holds it (a peer row also holds grade changes unless its `signal` is `run_health`). Every proposal gets its own `id` (`date:knob:n`). The PR body of every live merge and revert carries its ledger entry, so when a run merges but its ledger commit never lands, the next run rebuilds the row from the merged PR (`reason` ends "rebuilt from PR #n").

## Commands

```bash
python evolution_policy.py summary --days 7     # read-only
python evolution_policy.py evaluate             # writes evolution/ (CI runs this daily)
python evolution_policy.py start-shadow         # producer only: restarts the shadow report window
```
