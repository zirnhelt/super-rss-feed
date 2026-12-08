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

1. Both repos start at `mode: shadow` in `evolution/tunables.yaml`.
2. After 7 days, read the Sunday ledger summary in the podcast's episode review, and the ledgers: every `would_merge`, `would_revert`, `proposal` and `skipped` row, and the grader's measured noise (`podcasts/grades.jsonl` pairs).
3. To go live: set `mode: live` in **both** `evolution/tunables.yaml` files in a PR of your own. The validator refuses any auto-tune diff that touches `evolution/`, so this can only come from you. The next nightly review announces it.

## Reading the ledger

`evolution/ledger.jsonl` is append-only: a change is re-appended under the same `id` each time its status moves, and the last row per `id` is current (`evolution_policy.current_entries`), except that a row freeing the lock replaces a holding one only if it has `decided_at`. Every proposal gets its own `id` (`date:knob:n`). The lock fails closed: any row without an `id`, or with a status other than `closed`, holds it; a peer row also holds grade changes unless its `signal` is `run_health`.

| `outcome` | Meaning |
|---|---|
| `null` + `status: measuring` | Merged (live), inside its 7-day window |
| `would_merge` | Shadow: would have merged; measured as if it had |
| `kept` | No regression over the window |
| `reverted` / `would_revert` | Regressed; `reason` says which signal; `blocked_until` is +14 days |
| `inconclusive` | Too few graded episodes, no graded baseline week, or another change touched the envelope |
| `proposal` | Outside the envelope, CI red, or merge refused: yours to decide |
| `skipped` | Lock held or retry-blocked; nothing was opened |

**Closing a change by hand.** Every manual row starts as a copy of the change's latest row, whole, so `knob`, `direction` and `signal` survive (the lock and the 14-day retry block match on them). Change only the fields named below, set `decided_at` to now, and append it; the last row per `id` wins.

- **`status: stuck`** means a revert failed (conflict or red CI); the change may still be live and holds the lock for both repos. Revert it by hand, then append the copy with `"status": "closed"`, `"outcome": "reverted"`, `"revert_pr"` (your revert PR's number) and `"blocked_until"` (the revert date plus `retry_block_days`). If the stuck row's own revert PR did merge after all, use that PR's number and date instead. Until then `evaluate` exits 3 (`EXIT_STUCK`), so `evolution.yml` is red every day.
- **A revert merged but the ledger still says `measuring`** (the job died between the merge and the ledger commit). Main already holds the revert; append the same closing row as above, or the next run may try to revert it again.
- **An `auto-tune/*` branch with no ledger row** (a proposal interrupted after its push; in live mode it may have opened or merged a PR first). Look for a PR with that head branch:
  - none: delete the branch;
  - open: close it and delete the branch;
  - merged: a live change is running untracked. Revert it by hand rather than reconstructing a `measuring` row, then append a closing row as above built from the PR (no earlier row to copy: `id` is `<proposal date>:<knob>:<n>` with the first unused `n`, with `knob`, `direction`, `signal`, `old` and `new` from the envelope and the diff).

A closed row always releases the lock; one without `blocked_until` also drops the 14-day retry block. A row with no `id` cannot be closed this way, because nothing appended replaces it: check whether its change is live, then fix or delete that line by hand in a reviewed PR.

## Commands

```bash
python evolution_policy.py summary --days 7     # read-only
python evolution_policy.py evaluate             # writes evolution/ (CI runs this daily)
```
