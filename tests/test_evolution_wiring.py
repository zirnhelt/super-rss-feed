"""The evolution policy's wiring: workflow, shared lock group, CLAUDE.md, hooks."""
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def _wf(name):
    return yaml.safe_load((ROOT / ".github" / "workflows" / name).read_text())


def test_evolution_workflow_runs_daily_and_on_demand():
    wf = _wf("evolution.yml")
    on = wf[True] if True in wf else wf["on"]
    assert "workflow_dispatch" in on
    assert on["schedule"][0]["cron"] == "47 17 * * *"
    assert wf["concurrency"]["group"] == "evolution"
    # checks: read: wait_for_check reads /commits/{sha}/check-runs (fix pair 6, audit 28).
    assert wf["permissions"] == {"contents": "write", "pull-requests": "write", "actions": "write",
                                 "checks": "read"}


def _ledger_commit_follows(steps, command):
    """The step after `command` pushes the ledger to main whatever happened (audit X2/E4):
    a merged change or revert without its row is never measured and holds no lock."""
    i = next(i for i, s in enumerate(steps) if command in s.get("run", ""))
    commit = steps[i + 1]
    assert commit.get("if") == "always()", commit["name"]
    run = commit["run"]
    # HEAD back on main and nothing else staged, so only the ledger can reach main.
    assert run.index("git checkout main") < run.index("git reset --quiet") < run.index("git add evolution/")
    assert "git_push_retry.sh main" in run
    return i + 1


def test_evolution_workflow_commits_the_ledger_before_validation():
    steps = _wf("evolution.yml")["jobs"]["evaluate"]["steps"]
    commit = _ledger_commit_follows(steps, "evolution_policy.py evaluate")
    assert not any("python -m pytest" in s.get("run", "") for s in steps[:commit])


def test_calibration_job_commits_the_ledger_right_after_propose():
    steps = _wf("weekly-maintenance.yml")["jobs"]["calibration"]["steps"]
    _ledger_commit_follows(steps, "evolution_policy.py propose")


def test_calibration_job_pushes_the_reservation_before_the_merge():
    # Fix pair 5 (audit 12): the `merging` row reaches main before the PR's CI wait.
    steps = _wf("weekly-maintenance.yml")["jobs"]["calibration"]["steps"]
    run = next(s["run"] for s in steps if "evolution_policy.py propose" in s.get("run", ""))
    order = ["evolution_policy.py propose", "git add evolution/ledger.jsonl", "git_push_retry.sh main",
             "evolution_policy.py merge-reserved"]
    assert [run.index(x) for x in order] == sorted(run.index(x) for x in order)


def test_calibration_workflow_can_read_check_runs():
    wf = _wf("weekly-maintenance.yml")
    assert wf["permissions"] == {"contents": "write", "pull-requests": "write", "actions": "write",
                                 "checks": "read"}


def test_shadow_never_pushes_the_auto_tune_branch():
    # Fix pair 6 (audit 28): the branch push is gated on mode == live exactly; shadow
    # validates the local branch (branch_diff remote=False).
    steps = _wf("weekly-maintenance.yml")["jobs"]["calibration"]["steps"]
    run = next(s["run"] for s in steps if "evolution_policy.py propose" in s.get("run", ""))
    push = [line.strip() for line in run.splitlines() if 'push -u origin "$branch"' in line]
    assert push == ['if [ "$mode" = "live" ]; then git push -u origin "$branch"; fi']
    assert 'mode="$(python -c' in run and "load_envelope()['mode']" in run
    assert run.index('mode="$(python -c') < run.index(push[0])


def test_calibration_job_shares_the_evolution_lock_group():
    job = _wf("weekly-maintenance.yml")["jobs"]["calibration"]
    assert job["concurrency"]["group"] == "evolution"


def test_claude_md_states_policy():
    text = (ROOT / "CLAUDE.md").read_text()
    assert "## Evolution policy" in text
    for phrase in ("evolution/tunables.yaml", "$35/month", "evolution/ledger.jsonl", "shadow",
                   "never auto-merged", "feedback trainer", "roadmap fixer"):
        assert phrase in text, phrase


def test_claude_md_never_line_moves_weights_to_the_envelope():
    text = (ROOT / "CLAUDE.md").read_text()
    assert re.search(r"calibration_bounds\.json.*weights live in `evolution/tunables\.yaml`", text)


def test_guard_treats_evolution_records_as_state():
    import importlib.util
    spec = importlib.util.spec_from_file_location("guard", ROOT / ".claude" / "hooks" / "guard.py")
    guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard)
    for path in ("evolution/ledger.jsonl", "evolution/health.jsonl"):
        assert any(re.search(p, path) for p in guard.STATE_PATTERNS), path


def test_runbook_tells_the_producer_how_to_go_live():
    text = (ROOT / "docs" / "runbooks" / "evolution.md").read_text()
    for phrase in ("ruleset", "bypass", "mode: live", "pytest"):
        assert phrase in text, phrase


def test_calibration_memory_follows_the_ledger_and_the_summary_shows():
    # Fix pair 7 (audit 29a, E3): the change's outcome reaches change_history.json after
    # propose; the week's summary lands in the job.
    steps = _wf("weekly-maintenance.yml")["jobs"]["calibration"]["steps"]
    runs = [s.get("run", "") for s in steps]
    propose = next(i for i, r in enumerate(runs) if "evolution_policy.py propose" in r)
    sync = next(i for i, r in enumerate(runs) if "calibration_agent.py --sync-history" in r)
    memory = next(i for i, r in enumerate(runs) if "git add calibration_memory/" in r)
    assert propose < sync < memory and steps[sync].get("if") == "always()"
    summary = next(i for i, r in enumerate(runs) if "evolution_policy.py summary" in r)
    assert "GITHUB_STEP_SUMMARY" in runs[summary] and steps[summary].get("if") == "always()"
    # Review-fix7 M2: a failed summary never stops the memory commit.
    assert steps[summary].get("continue-on-error") is True or summary > memory
    # A revert evaluate records reaches the history when the calibration agent next loads its
    # memory (load_memory_context syncs), before the guard, the prompt or the audit read it.
    # evolution.yml does not run the agent: that job would need the private data checkout.
