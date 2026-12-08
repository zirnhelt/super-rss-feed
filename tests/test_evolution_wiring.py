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
    assert wf["permissions"] == {"contents": "write", "pull-requests": "write", "actions": "write"}


def test_evolution_workflow_validates_before_committing():
    text = (ROOT / ".github" / "workflows" / "evolution.yml").read_text()
    assert text.index("evolution_policy.py evaluate") < text.index("python -m pytest") < text.index("git_push_retry.sh")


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


def test_a_stuck_night_still_commits_its_evaluation():
    # Review I1 on gap PR 1: `evaluate` exits 1 while a row is stuck. The night's ledger
    # and health rows must still reach main, but never past a red suite.
    steps = {s.get("name", ""): s for s in _wf("evolution.yml")["jobs"]["evaluate"]["steps"]}
    run = steps["Evaluate measured changes"]["run"]
    assert "evaluate || rc=$?" in run and run.index("|| rc=$?") < run.index("git checkout main") < run.index("exit")
    assert "summary" not in run
    validate = steps["Validate before committing"]
    assert "!cancelled()" in validate["if"] and validate["id"] == "validate"
    commit = steps["Commit the ledger and health record"]["if"]
    assert "!cancelled()" in commit and "steps.validate.outcome == 'success'" in commit
    assert steps["Summary"]["if"] == "always()"


def test_the_evaluation_is_committed_only_from_main():
    # CodeRabbit on #634: if `git checkout main` fails (left on a revert branch), the
    # commit must not push that branch's revert commit to main past its pytest gate.
    steps = {s.get("name", ""): s for s in _wf("evolution.yml")["jobs"]["evaluate"]["steps"]}
    evaluate = steps["Evaluate measured changes"]
    run = evaluate["run"]
    # CodeRabbit on #430: a failed checkout fails the step; it never exits with evaluate's 0.
    assert 'git checkout main || { echo "::error::' in run and "exit 1; }" in run
    assert run.index("git checkout main ||") < run.index('echo "on_main=true"') < run.index('exit "$rc"')
    # A crash (exit 1) publishes nothing; a finished night (0) or a stuck one (3) does.
    assert 'case "$rc" in 0|3) echo "completed=true"' in run
    gate = "steps." + evaluate["id"] + ".outputs.on_main == 'true' && steps." + evaluate["id"] + ".outputs.completed == 'true'"
    assert gate in steps["Commit the ledger and health record"]["if"]
    assert gate in steps["Validate before committing"]["if"]
    run = steps["Commit the ledger and health record"]["run"]   # only ledger files leave here
    assert run.index('test -z "$(git rev-list origin/main..HEAD)"') < run.index("git add")
    assert "for i in 1 2 3 4; do git fetch --quiet origin main && break" in run   # CodeRabbit: a transient fetch
