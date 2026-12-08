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

`evolution/ledger.jsonl` is append-only: a change is re-appended under the same `id` each time its status moves, and the last row per `id` is current (`evolution_policy.current_entries`).

| `outcome` | Meaning |
|---|---|
| `null` + `status: measuring` | Merged (live), inside its 7-day window |
| `would_merge` | Shadow: would have merged; measured as if it had |
| `kept` | No regression over the window |
| `reverted` / `would_revert` | Regressed; `reason` says which signal; `blocked_until` is +14 days |
| `inconclusive` | Too few graded episodes, no graded baseline week, or another change touched the envelope |
| `proposal` | Outside the envelope, CI red, or merge refused: yours to decide |
| `skipped` | Lock held or retry-blocked; nothing was opened |

**`status: stuck`** means a revert failed (conflict or red CI). The change may still be live, and it holds the lock for both repos until you revert it by hand and append a row with the same `id` and `"status": "closed"`.

**Two interrupted-job cases to check by hand** (rare; not automated yet):

- *A revert merged but the ledger still says `measuring`.* The job died between the merge and the ledger commit. Main already holds the revert, but the next run still sees the change as measuring and may try to revert it again. Copy the change's latest row whole (so `knob` and `direction` survive: the 14-day retry block matches on them), then append it with `"status": "closed"`, `"outcome": "reverted"`, `"revert_pr"` set to the revert PR's number, and `"blocked_until"` set to the revert date plus `retry_block_days`. A row without those fields releases the lock *and* the retry block.
- *An `auto-tune/*` branch with no ledger row.* A proposal was interrupted after its push. Before deleting it, check that no open or merged PR has it as its head branch (in live mode the proposer may already have opened or merged one). No PR: delete the branch, nothing reached main. A merged PR with no row means a live change is untracked: append a `measuring` row for it by hand, or revert it.

## Commands

```bash
python evolution_policy.py summary --days 7     # read-only
python evolution_policy.py evaluate             # writes evolution/ (CI runs this daily)
```
