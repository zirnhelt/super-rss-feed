# Evolution policy: operations

Design: [`docs/superpowers/specs/2026-12-04-evolution-policy-design.md`](../superpowers/specs/2026-12-04-evolution-policy-design.md). Standing rules: CLAUDE.md → Evolution policy.

## The producer's one-time setup (before `mode: live`)

Repo settings are yours, not a bot's or a session's.

1. **Branch ruleset on `main`, in both repos: optional, and not available on personal-account repos today.** Both repos sit under a personal account (checked 2026-12-05 in Settings → Rules → Rulesets → New branch ruleset), where two things this runbook first assumed do not exist:
   - **Enforcement has only Active and Disabled.** "Evaluate" (dry run with rule insights) needs GitHub Enterprise, so a ruleset cannot be trialled before it bites.
   - **The bypass list does not offer the GitHub Actions app.** The nightly cache commits, the weekly jobs, the podcast's state commits and this ledger all push straight to `main` as that app; an Active ruleset requiring `pytest` would stop every one of them, which is the first priority (reliability) broken. The "Repository admin" role does not cover those pushes.
   - **So: leave no ruleset in place** (none exists in either repo). The job-side gate is the control: `evolution_policy.py` merges only when `pytest` is green on the exact head SHA, and refuses drafts, unlabelled PRs and moved heads. What is lost is GitHub-side enforcement on human PRs.
   - **To get a real ruleset**, move the repos into a GitHub organization, where Actions can be a bypass actor. That moves the Pages URL the podcast reads its feeds from, plus secrets, the Cloudflare Worker config, cross-repo references and the `curator-data` token scopes, so treat it as its own project. If you do it, add `pytest` as the required check, add the Actions app to the bypass list, enable it on a test branch rule first, and confirm one bot push lands before targeting the default branch.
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
| `inconclusive` | Too few graded episodes, or another change touched the envelope |
| `proposal` | Outside the envelope, CI red, or merge refused: yours to decide |
| `skipped` | Lock held or retry-blocked; nothing was opened |

**`status: stuck`** means a revert failed (conflict or red CI). The change may still be live, and it holds the lock for both repos until you revert it by hand and append a row with the same `id` and `"status": "closed"`.

## Commands

```bash
python evolution_policy.py summary --days 7     # read-only
python evolution_policy.py evaluate             # writes evolution/ (CI runs this daily)
```
