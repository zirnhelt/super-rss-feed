"""Under the evolution policy the calibration agent proposes one change at a time."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import calibration_agent as agent  # noqa: E402
import config_loader  # noqa: E402
import evolution_policy as ev  # noqa: E402

BOUNDS = config_loader.load_calibration_bounds()
CONFIG = {
    "limits": config_loader.load_limits_config(),
    "podcast_schedule": config_loader.load_podcast_schedule_config(),
    "scoring_modifiers": config_loader.load_scoring_modifiers(),
    "scoring_weights": config_loader.load_scoring_weights(),
    "source_preferences": config_loader.load_source_preferences(),
    "feed_slots": config_loader.load_feed_slots_config(),
}
MEMORY = {"change_history": {"changes": []}}
THREE = {"proposed_changes": [
    {"knob": "limits.min_claude_score", "new_value": CONFIG["limits"]["min_claude_score"] + 1, "rationale": "a"},
    {"knob": "limits.haiku_scrub_floor", "new_value": CONFIG["limits"]["haiku_scrub_floor"] + 1, "rationale": "b"},
    {"knob": "limits.max_per_story_cluster", "new_value": CONFIG["limits"]["max_per_story_cluster"] + 1, "rationale": "c"},
]}


def test_one_change_cap_under_evolution():
    accepted, rejected, _ = agent.validate_and_clamp_changes(THREE, BOUNDS, CONFIG, MEMORY, envelope=ev.load_envelope())
    assert len(accepted) == 1
    assert any("evolution" in r["reason"] for r in rejected)


def test_no_envelope_keeps_old_caps():
    accepted, _, _ = agent.validate_and_clamp_changes(THREE, BOUNDS, CONFIG, MEMORY)
    assert len(accepted) == 3


def _weights(**general):
    return {"proposed_changes": [{"knob": "scoring_weights.general",
                                  "new_value": dict(CONFIG["scoring_weights"]["general"], **general),
                                  "rationale": "relevance predicts ratings better"}]}


def test_weight_proposal_accepted_inside_envelope():
    accepted, rejected, _ = agent.validate_and_clamp_changes(
        _weights(w_quality=0.18, w_relevance=0.62), BOUNDS, CONFIG, MEMORY, envelope=ev.load_envelope())
    assert [a["knob"] for a in accepted] == ["scoring_weights.general"], rejected
    assert accepted[0]["file"] == "config/scoring_weights.json"
    assert accepted[0]["path"] == ["general"]
    assert accepted[0]["old_value"] == CONFIG["scoring_weights"]["general"]


def test_weight_proposal_rejected_outside_envelope():
    accepted, rejected, _ = agent.validate_and_clamp_changes(
        _weights(w_local=0.10, w_relevance=0.70), BOUNDS, CONFIG, MEMORY, envelope=ev.load_envelope())
    assert accepted == []
    assert "envelope" in rejected[0]["reason"]


def test_weight_proposal_rejected_without_envelope():
    accepted, rejected, _ = agent.validate_and_clamp_changes(
        _weights(w_quality=0.18, w_relevance=0.62), BOUNDS, CONFIG, MEMORY)
    assert accepted == []


def test_write_evolution_proposal(tmp_path):
    out = tmp_path / "proposal.json"
    agent.write_evolution_proposal([{"knob": "limits.min_claude_score", "old_value": 25, "new_value": 28,
                                     "rationale": "cut more junk"}], out)
    data = json.loads(out.read_text())
    assert data["knob"] == "limits.min_claude_score"
    assert data["hypothesis"] == "cut more junk"
    assert data["branch"].startswith("auto-tune/") and ":" not in data["branch"]
    agent.write_evolution_proposal([], out)
    assert json.loads(out.read_text()) == {}


# ── Calibration memory honesty (feed audit 29a, review-fix7 I2/I3) ───────────
# change_history.json feeds the flip-flop guard, the next prompt, the audit and the
# weekly report (which reaches the podcast's Sunday Meta Moment on air): a change is
# applied only once the ledger shows it merged live and not reverted.

import pytest  # noqa: E402

P7_CHANGE = {"knob": "limits.min_claude_score", "old_value": 25, "new_value": 28, "rationale": "cut junk"}
P7_BRANCH = "auto-tune/2026-12-12-limits.min_claude_score"
P7_MERGED = "2026-12-12T12:00:00Z"
P7_ROW = {"id": "2026-12-12:limits.min_claude_score", "branch": P7_BRANCH, "knob": P7_CHANGE["knob"],
          "old": 25, "new": 28}


@pytest.fixture
def memory_world(tmp_path, monkeypatch):
    for name, file in (("CHANGE_HISTORY_FILE", "change_history.json"), ("CALIBRATION_LOG_FILE", "LOG.md"),
                       ("BENCHMARKS_FILE", "benchmarks.json"), ("RECURRING_ISSUES_FILE", "issues.json"),
                       ("NOTES_FILE", "notes.md")):
        monkeypatch.setattr(agent, name, tmp_path / file)
    monkeypatch.setattr(agent, "MEMORY_DIR", tmp_path)
    monkeypatch.setattr(ev, "LEDGER_PATH", tmp_path / "ledger.jsonl")
    agent.write_changelog({"analysis": "a"}, [dict(P7_CHANGE)], [], [], {}, False,
                          proposal_branch=P7_BRANCH, under_policy=True)
    return tmp_path


def _changes():
    return json.loads(agent.CHANGE_HISTORY_FILE.read_text())["changes"]


def test_a_proposed_change_is_not_recorded_as_applied(memory_world):
    [change] = _changes()
    assert (change["applied"], change["outcome"], change["ledger_branch"]) == (False, "pending", P7_BRANCH)
    assert agent.sync_change_history()["changes"][0]["applied"] is False   # no ledger row yet


def test_a_change_the_workflow_never_proposed_is_not_applied(memory_world):
    # No envelope: the workflow finds no proposal and discards config/, so nothing lands.
    agent.write_changelog({"analysis": "b"}, [dict(P7_CHANGE)], [], [], {}, False, under_policy=True)
    assert (_changes()[-1]["applied"], agent.change_landed(_changes()[-1])) == (False, False)


@pytest.mark.parametrize("rows, outcome, applied", [
    ([{"mode": "shadow", "status": "measuring", "outcome": "would_merge", "merged_at": P7_MERGED}],
     "would_merge", False),
    ([{"mode": "shadow", "status": "measuring", "outcome": "would_merge", "merged_at": P7_MERGED},
      {"mode": "shadow", "status": "closed", "outcome": "kept", "merged_at": P7_MERGED}], "kept", False),
    ([{"mode": "shadow", "status": "closed", "outcome": "skipped"}], "skipped", False),
    ([{"mode": "shadow", "status": "closed", "outcome": "proposal"}], "proposal", False),
    ([{"mode": "live", "status": "closed", "outcome": "proposal"}], "proposal", False),      # CI red, refused
    ([{"mode": "live", "status": "closed", "outcome": "skipped"}], "skipped", False),
    ([{"mode": "live", "status": "measuring", "outcome": None, "merged_at": P7_MERGED}], "merged", True),
    ([{"mode": "live", "status": "measuring", "outcome": None, "merged_at": P7_MERGED},
      {"mode": "live", "status": "closed", "outcome": "kept", "merged_at": P7_MERGED}], "kept", True),
    ([{"mode": "live", "status": "measuring", "outcome": None, "merged_at": P7_MERGED},
      {"mode": "live", "status": "closed", "outcome": "reverted", "merged_at": P7_MERGED}], "reverted", False),
    ([{"mode": "live", "status": "measuring", "outcome": None, "merged_at": P7_MERGED},   # still on main
      {"mode": "live", "status": "stuck", "outcome": "proposal", "merged_at": P7_MERGED}], "stuck", True),
])
def test_history_records_what_the_ledger_says_landed(memory_world, rows, outcome, applied):
    for row in rows:
        ev.append_entry(dict(P7_ROW, **row), ev.LEDGER_PATH)
    agent.sync_change_history()
    [change] = _changes()
    assert (change["outcome"], change["applied"]) == (outcome, applied)
    # The next prompt and the flip-flop guard read the same, through load_memory_context.
    assert agent.load_memory_context()["change_history"]["changes"][0]["applied"] is applied


def test_a_revert_reaches_the_history_on_the_next_read(memory_world):
    row = dict(P7_ROW, mode="live", status="measuring", outcome=None, merged_at=P7_MERGED)
    ev.append_entry(row, ev.LEDGER_PATH)
    assert agent.derive_applied(_changes())[0]["applied"] is True
    ev.append_entry(dict(row, status="closed", outcome="reverted"), ev.LEDGER_PATH)
    assert agent.derive_applied(_changes())[0]["applied"] is False


def test_a_same_day_rerun_keeps_the_landed_change_applied(memory_world):
    # Both runs share the day's branch name and, on main's ledger, the row id: a re-run's
    # `skipped` row must mark neither the merged change nor its own change landed.
    agent.write_changelog({"analysis": "b"}, [dict(P7_CHANGE, old_value=28, new_value=31)], [], [], {}, False,
                          proposal_branch=P7_BRANCH, under_policy=True)
    ev.append_entry(dict(P7_ROW, mode="live", status="measuring", outcome=None, merged_at=P7_MERGED), ev.LEDGER_PATH)
    ev.append_entry(dict(P7_ROW, old=28, new=31, mode="live", status="closed", outcome="skipped",
                         merged_at=None), ev.LEDGER_PATH)
    agent.sync_change_history()
    assert [(c["new_value"], c["outcome"], c["applied"]) for c in _changes()] == \
        [(28, "merged", True), (31, "skipped", False)]


def test_a_rerun_whose_push_failed_never_borrows_the_merged_row(memory_world):
    # The re-run's branch push failed, so it has no ledger row: it must stay pending.
    agent.write_changelog({"analysis": "b"}, [dict(P7_CHANGE, old_value=28, new_value=31)], [], [], {}, False,
                          proposal_branch=P7_BRANCH, under_policy=True)
    ev.append_entry(dict(P7_ROW, mode="live", status="measuring", outcome=None, merged_at=P7_MERGED), ev.LEDGER_PATH)
    assert [c["applied"] for c in agent.derive_applied(_changes())] == [True, False]


def test_flip_flop_guard_ignores_changes_that_never_landed():
    live = CONFIG["limits"]["min_claude_score"]
    down = {"proposed_changes": [{"knob": "limits.min_claude_score", "new_value": live - 1, "rationale": "x"}]}
    up = {"knob": "limits.min_claude_score", "delta": 3, "run_date": "2026-12-01"}
    for change, guarded in ((dict(up), True),                                     # before the policy
                            (dict(up, applied=True, outcome="kept"), True),
                            (dict(up, applied=False, outcome="would_merge"), False),
                            (dict(up, applied=False, outcome="reverted"), False),
                            (dict(up, dry_run=True), False)):
        _, rejected, _ = agent.validate_and_clamp_changes(
            down, BOUNDS, CONFIG, {"change_history": {"changes": [change]}}, envelope=ev.load_envelope())
        assert any("flip-flop" in r["reason"] for r in rejected) == guarded, change


def test_a_change_that_failed_to_write_is_not_applied(memory_world):
    agent.write_changelog({"analysis": "a"}, [dict(P7_CHANGE, error="disk full")], [], [], {}, False)
    assert (_changes()[-1]["applied"], _changes()[-1]["outcome"]) == (False, "not written")


def _report_world(memory_world, monkeypatch, changes):
    monkeypatch.chdir(memory_world)
    (memory_world / "calibration_memory").mkdir()
    (memory_world / "calibration_memory" / "change_history.json").write_text(json.dumps({"changes": changes}))
    import generate_weekly_report as report
    return report


def test_the_weekly_report_never_lists_a_shadow_change(memory_world, monkeypatch):
    # Review-fix7 I3: the report feeds the podcast's Sunday Meta Moment, on air.
    day = "2026-12-12"
    report = _report_world(memory_world, monkeypatch, [
        dict(P7_CHANGE, run_date=day, dry_run=False, applied=False, outcome="pending", ledger_branch=P7_BRANCH),
        dict(P7_CHANGE, knob="limits.haiku_scrub_floor", run_date=day, dry_run=False, applied=False,
             outcome="pending", ledger_branch="auto-tune/2026-12-12-limits.haiku_scrub_floor"),
        dict(P7_CHANGE, knob="limits.max_per_story_cluster", run_date=day, dry_run=False),   # pre-fix shape, no row
    ])
    ev.append_entry(dict(P7_ROW, mode="shadow", status="measuring", outcome="would_merge", merged_at=P7_MERGED),
                    ev.LEDGER_PATH)
    ev.append_entry(dict(P7_ROW, id="x", knob="limits.haiku_scrub_floor", branch="auto-tune/2026-12-12-limits.haiku_scrub_floor",
                         mode="live", status="measuring", outcome=None, merged_at=P7_MERGED), ev.LEDGER_PATH)
    assert [c["knob"] for c in report.get_calibration_changes(day)] == ["limits.haiku_scrub_floor"]


def test_the_weekly_report_fails_closed_without_the_ledger(memory_world, monkeypatch):
    day = "2026-12-12"
    report = _report_world(memory_world, monkeypatch, [
        dict(P7_CHANGE, run_date=day, dry_run=False, applied=False, outcome="pending", ledger_branch=P7_BRANCH)])
    monkeypatch.setattr(agent, "derive_applied", lambda changes: 1 / 0)
    assert report.get_calibration_changes(day) == []


def test_a_policy_era_row_written_before_this_fix_is_not_landed(memory_world):
    # Review-gap2 I1: main's pre-fix code wrote {run_date, knob, old, new, dry_run: false}
    # with no applied/ledger_branch. Its branch is rebuilt; with no landed row it is not applied.
    shadow = dict(P7_CHANGE, run_date="2026-12-12", dry_run=False)
    live = dict(P7_CHANGE, knob="limits.haiku_scrub_floor", run_date="2026-12-12", dry_run=False)
    orphan = dict(P7_CHANGE, knob="limits.max_per_story_cluster", run_date="2026-12-12", dry_run=False)
    older = dict(P7_CHANGE, run_date="2026-09-20", dry_run=False)                 # before the policy
    ev.append_entry(dict(P7_ROW, mode="shadow", status="measuring", outcome="would_merge", merged_at=P7_MERGED),
                    ev.LEDGER_PATH)
    ev.append_entry(dict(P7_ROW, id="x", knob="limits.haiku_scrub_floor",
                         branch="auto-tune/2026-12-12-limits.haiku_scrub_floor",
                         mode="live", status="measuring", outcome=None, merged_at=P7_MERGED), ev.LEDGER_PATH)
    derived = agent.derive_applied([shadow, live, orphan, older])
    assert [(c.get("outcome"), agent.change_landed(c)) for c in derived] == \
        [("would_merge", False), ("merged", True), ("pending", False), (None, True)]


def test_the_weekly_report_lists_a_tune_once(memory_world, monkeypatch):
    # Review-gap2 M3: a CI-red proposal then a merged same-day re-run of the same value
    # both read landed; the Meta Moment must hear it once.
    day = "2026-12-12"
    entry = dict(P7_CHANGE, run_date=day, dry_run=False, applied=False, outcome="pending", ledger_branch=P7_BRANCH)
    report = _report_world(memory_world, monkeypatch, [entry, dict(entry)])
    ev.append_entry(dict(P7_ROW, mode="live", status="closed", outcome="proposal"), ev.LEDGER_PATH)
    ev.append_entry(dict(P7_ROW, mode="live", status="measuring", outcome=None, merged_at=P7_MERGED), ev.LEDGER_PATH)
    assert len(report.get_calibration_changes(day)) == 1
