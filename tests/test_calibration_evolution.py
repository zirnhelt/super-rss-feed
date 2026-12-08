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
def _step(name: str, key: str) -> dict:
    """One unit toward whichever side has room, so a legal tune of the live value
    cannot break these tests (review-fix6 I2)."""
    value, spec = CONFIG["limits"][key], BOUNDS["knobs"][name]
    return {"knob": name, "new_value": value + 1 if value + 1 <= spec["max"] else value - 1, "rationale": key}


THREE = {"proposed_changes": [_step("limits.min_claude_score", "min_claude_score"),
                              _step("limits.haiku_scrub_floor", "haiku_scrub_floor"),
                              _step("limits.max_per_story_cluster", "max_per_story_cluster")]}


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


def _floors(podcast_floor: int, gate_floor: int, scrub: int, min_score: int) -> dict:
    limits = json.loads(json.dumps(CONFIG["limits"]))
    limits["quality_gate"].update(podcast_floor=podcast_floor, gate_floor=gate_floor)
    limits.update(haiku_scrub_floor=scrub, min_claude_score=min_score)
    return dict(CONFIG, limits=limits)


def test_a_change_that_crosses_a_pair_is_rejected_not_written():
    # config_loader fails a crossed pair, which would turn the weekly job red before
    # `propose` records anything (review-fix6 M1): reject it here, with a reason.
    config = _floors(23, 25, 19, 22)
    for knob, new in (("limits.quality_gate.podcast_floor", 26), ("limits.min_claude_score", 19)):
        change = {"proposed_changes": [{"knob": knob, "new_value": new, "rationale": "x"}]}
        accepted, rejected, _ = agent.validate_and_clamp_changes(change, BOUNDS, config, MEMORY,
                                                                 envelope=ev.load_envelope())
        assert accepted == [] and rejected[0]["reason"].startswith("pair:"), rejected
    ok = {"proposed_changes": [{"knob": "limits.quality_gate.podcast_floor", "new_value": 25, "rationale": "x"}]}
    accepted, _, _ = agent.validate_and_clamp_changes(ok, BOUNDS, config, MEMORY, envelope=ev.load_envelope())
    assert [a["new_value"] for a in accepted] == [25]


# ── Calibration memory honesty (fix pair 7: feed audit 29a) ──────────────────
# change_history.json feeds the flip-flop guard and the next prompt: a change is
# applied only once the ledger shows it live on main.

import pytest  # noqa: E402

P7_CHANGE = {"knob": "limits.min_claude_score", "old_value": 25, "new_value": 28, "rationale": "cut junk"}
P7_BRANCH = "auto-tune/2026-12-08-limits.min_claude_score"
P7_MERGED = "2026-12-08T12:00:00Z"


@pytest.fixture
def memory_world(tmp_path, monkeypatch):
    for name, file in (("CHANGE_HISTORY_FILE", "change_history.json"), ("CALIBRATION_LOG_FILE", "LOG.md"),
                       ("BENCHMARKS_FILE", "benchmarks.json"), ("RECURRING_ISSUES_FILE", "issues.json"),
                       ("NOTES_FILE", "notes.md")):
        monkeypatch.setattr(agent, name, tmp_path / file)
    monkeypatch.setattr(agent, "MEMORY_DIR", tmp_path)
    monkeypatch.setattr(ev, "LEDGER_PATH", tmp_path / "ledger.jsonl")
    agent.write_changelog({"analysis": "a"}, [dict(P7_CHANGE)], [], [], {}, False, proposal_branch=P7_BRANCH)
    return tmp_path


def _changes():
    return json.loads(agent.CHANGE_HISTORY_FILE.read_text())["changes"]


def test_a_proposed_change_is_not_recorded_as_applied(memory_world):
    [change] = _changes()
    assert (change["applied"], change["outcome"], change["ledger_branch"]) == (False, "pending", P7_BRANCH)
    assert agent.sync_change_history()["changes"][0]["applied"] is False   # no ledger row yet


@pytest.mark.parametrize("rows, outcome, applied", [
    ([{"mode": "shadow", "status": "measuring", "outcome": "would_merge", "merged_at": P7_MERGED}],
     "would_merge", False),
    ([{"mode": "shadow", "status": "closed", "outcome": "would_skip"}], "would_skip", False),
    ([{"mode": "shadow", "status": "closed", "outcome": "would_propose"}], "would_propose", False),
    ([{"mode": "live", "status": "closed", "outcome": "proposal"}], "proposal", False),      # CI red, refused
    ([{"mode": "live", "status": "closed", "outcome": "skipped"}], "skipped", False),
    ([{"mode": "live", "status": "merging", "outcome": None}], "merging", False),
    ([{"mode": "live", "status": "measuring", "outcome": None, "merged_at": P7_MERGED}], "merged", True),
    ([{"mode": "live", "status": "closed", "outcome": "kept", "merged_at": P7_MERGED}], "kept", True),
    ([{"mode": "live", "status": "measuring", "outcome": None, "merged_at": P7_MERGED},
      {"mode": "live", "status": "closed", "outcome": "reverted", "merged_at": P7_MERGED}], "reverted", False),
    ([{"mode": "live", "status": "stuck", "outcome": "proposal", "merged_at": P7_MERGED}], "stuck", True),
])
def test_history_records_what_the_ledger_says_landed(memory_world, rows, outcome, applied):
    for row in rows:
        ev.append_entry(dict(row, id="2026-12-08:limits.min_claude_score:1", branch=P7_BRANCH,
                             knob=P7_CHANGE["knob"], new=P7_CHANGE["new_value"]), ev.LEDGER_PATH)
    agent.sync_change_history()
    [change] = _changes()
    assert (change["outcome"], change["applied"]) == (outcome, applied)
    # The next prompt and the flip-flop guard read the same, through load_memory_context.
    assert agent.load_memory_context()["change_history"]["changes"][0]["applied"] is applied


def test_a_revert_reaches_the_history_on_the_next_read(memory_world):
    row = {"id": "x:1", "branch": P7_BRANCH, "knob": P7_CHANGE["knob"], "new": P7_CHANGE["new_value"],
           "mode": "live", "status": "measuring", "outcome": None, "merged_at": P7_MERGED}
    ev.append_entry(row, ev.LEDGER_PATH)
    agent.sync_change_history()
    assert _changes()[0]["applied"] is True
    ev.append_entry(dict(row, status="closed", outcome="reverted"), ev.LEDGER_PATH)
    assert agent.main_sync_history() == 0
    assert (_changes()[0]["outcome"], _changes()[0]["applied"]) == ("reverted", False)


def test_flip_flop_guard_ignores_changes_that_never_landed():
    live = CONFIG["limits"]["min_claude_score"]
    down = {"proposed_changes": [{"knob": "limits.min_claude_score", "new_value": live - 1, "rationale": "x"}]}
    up = {"knob": "limits.min_claude_score", "delta": 3, "run_date": "2026-12-01"}
    for change, guarded in ((dict(up), True),                                     # before fix pair 7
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


def test_a_same_day_rerun_keeps_the_landed_change_applied(memory_world):
    # Review-fix7 I2: both runs share the day's branch name; a re-run's `skipped` row
    # must not mark the merged change (or its own change) by branch alone.
    agent.write_changelog({"analysis": "b"}, [dict(P7_CHANGE, old_value=28, new_value=31)], [], [], {}, False,
                          proposal_branch=P7_BRANCH)
    base = {"branch": P7_BRANCH, "knob": "limits.min_claude_score", "mode": "live"}
    ev.append_entry(dict(base, id="d:k:1", old=25, new=28, status="measuring", outcome=None,
                         merged_at=P7_MERGED), ev.LEDGER_PATH)
    ev.append_entry(dict(base, id="d:k:2", old=28, new=31, status="closed", outcome="skipped"), ev.LEDGER_PATH)
    agent.sync_change_history()
    assert [(c["new_value"], c["outcome"], c["applied"]) for c in _changes()] == \
        [(28, "merged", True), (31, "skipped", False)]


def test_the_weekly_report_lists_only_landed_changes(memory_world, monkeypatch):
    # Review-fix7 I3: the report feeds the podcast's Sunday Meta Moment, on air.
    import generate_weekly_report as report
    monkeypatch.chdir(memory_world)
    (memory_world / "calibration_memory").mkdir()
    day = "2026-12-12"
    (memory_world / "calibration_memory" / "change_history.json").write_text(json.dumps({"changes": [
        dict(P7_CHANGE, run_date=day, dry_run=False, applied=False, outcome="would_merge"),
        dict(P7_CHANGE, knob="limits.haiku_scrub_floor", run_date=day, dry_run=False, applied=True),
        dict(P7_CHANGE, knob="limits.max_per_story_cluster", run_date=day, dry_run=False),   # before pair 7
    ]}))
    assert [c["knob"] for c in report.get_calibration_changes(day)] == \
        ["limits.haiku_scrub_floor", "limits.max_per_story_cluster"]
