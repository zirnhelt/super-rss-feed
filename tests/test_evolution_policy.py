"""Evolution policy: envelope, hard-stop validator, ledger/lock, evaluator, GitHub ops.

Everything here is offline: the GitHub API and the peer ledger are stubbed.
"""
import json
import math
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import evolution_policy as ev  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def env():
    return ev.load_envelope()


# ── Task 1: envelope ─────────────────────────────────────────────────────────

def test_load_envelope_shadow_by_default(env):
    assert env["mode"] == "shadow"


def test_check_knob_bounds(env):
    knob = env["knobs"]["limits.min_claude_score"]
    assert any("below min" in v for v in ev.check_knob(knob, 13, 9))


def test_check_knob_step(env):
    knob = env["knobs"]["limits.min_claude_score"]
    assert any("max_step" in v for v in ev.check_knob(knob, 13, 20))


def test_check_knob_drift_budget(env):
    knob = dict(env["knobs"]["limits.min_claude_score"], baseline=13, drift_budget=6, max_step=3)
    assert any("drift" in v for v in ev.check_knob(knob, 19, 22))


def test_check_knob_within_everything_is_clean(env):
    knob = dict(env["knobs"]["limits.min_claude_score"], baseline=25)
    assert ev.check_knob(knob, 25, 28) == []


def test_float_step_tolerance(env):
    knob = env["knobs"]["limits.story_cluster_overlap_threshold"]
    assert ev.check_knob(knob, 0.60, 0.65) == []
    assert ev.check_knob(knob, 0.60, 0.6500000001) == []


def test_int_knob_rejects_float(env):
    knob = env["knobs"]["limits.min_claude_score"]
    assert any("int" in v for v in ev.check_knob(knob, 25, 26.5))


def test_calibration_bounds_inside_envelope(env):
    bounds = json.loads((ROOT / "config" / "calibration_bounds.json").read_text())["knobs"]
    for name, cb in bounds.items():
        knob = env["knobs"][name]
        assert knob["min"] >= cb["min"], name
        assert knob["max"] <= cb["max"], name
        assert knob["max_step"] <= cb["max_step"], name


def test_envelope_baselines_match_current_config(env):
    for name, knob in env["knobs"].items():
        if knob.get("proposal_only"):
            continue
        assert knob["min"] <= knob["baseline"] <= knob["max"], name


def test_weights_floor_and_sum(env):
    group = env["groups"]["scoring_weights.general"]
    old = {"w_quality": 0.20, "w_relevance": 0.60, "w_local": 0.20}
    low_local = {"w_quality": 0.18, "w_relevance": 0.62, "w_local": 0.20}
    assert ev.check_group(group, old, low_local) == []
    floor = dict(group, members={k: dict(v, min=0.0) for k, v in group["members"].items()})
    assert any("floor" in v for v in ev.check_group(floor, old, {"w_quality": 0.25, "w_relevance": 0.67, "w_local": 0.08}))
    assert any("sum" in v for v in ev.check_group(group, old, {"w_quality": 0.20, "w_relevance": 0.57, "w_local": 0.20}))


def test_weights_step_per_member(env):
    group = env["groups"]["scoring_weights.general"]
    old = {"w_quality": 0.20, "w_relevance": 0.60, "w_local": 0.20}
    big = {"w_quality": 0.15, "w_relevance": 0.65, "w_local": 0.20}
    assert any("max_step" in v for v in ev.check_group(group, old, big))


def test_w_local_floor_present_in_every_profile(env):
    for name in ("scoring_weights.general", "scoring_weights.news", "scoring_weights.podcast"):
        assert env["groups"][name]["floors"]["w_local"] >= 0.10


def test_forbidden_paths_cover_machinery(env):
    for path in ("evolution/**", ".github/**", "CLAUDE.md", "config/prompts.json"):
        assert path in env["forbidden_paths"]


# Fix pair 6 (audit 6, 7, 25): slot spend, paired floors, the unlogged allowance.

def _slots(env):
    return {n: k for n, k in env["knobs"].items() if n.startswith("feed_slots.max_slots.")}


def test_every_slot_knob_is_cost_bearing(env):
    # Deep scoring is sized at deep_slice_multiplier x max_slots: a raise spends.
    assert len(_slots(env)) == 11
    for name, knob in _slots(env).items():
        assert knob["cost_bearing"] and knob["cost_per_unit_usd_month"] > 0, name


def test_a_slot_raise_needs_a_spend_projection(env):
    doc = json.loads((ROOT / "config" / "feed_slots.json").read_text())
    doc["news"]["max_slots"] = 10   # pinned: a legal tune moves the live value
    up, down = json.loads(json.dumps(doc)), json.loads(json.dumps(doc))
    up["news"]["max_slots"], down["news"]["max_slots"] = 13, 7
    files = ["config/feed_slots.json"]
    v = ev.validate_change(env, files, {files[0]: (doc, up)}, None)
    assert not v["auto_ok"] and v["reasons"] == ["cost-bearing change with no spend projection"]
    assert ev.validate_change(env, files, {files[0]: (doc, up)}, 20.0)["auto_ok"]
    assert ev.validate_change(env, files, {files[0]: (doc, down)}, None)["auto_ok"]   # a cut needs none
    assert ev._costs([{"cost_per_episode": 0.2}] * 6) is None   # pair 2: a thin log gives no projection


def test_the_unlogged_allowance_is_in_the_envelope(env):
    # Refresh-hot and weekly-maintenance Claude spend reach neither health log (audit 25).
    assert env["unlogged_usd_month"] == 1.5


def test_paired_floors_match_config_loader(env):
    import config_loader
    knobs = env["knobs"]
    for p in env["pairs"]:
        assert knobs[p["low"]]["file"] == knobs[p["high"]]["file"] == "config/limits.json"
    pairs = [(".".join(knobs[p["low"]]["path"]), ".".join(knobs[p["high"]]["path"]), bool(p.get("strict")))
             for p in env["pairs"]]
    assert pairs == [("quality_gate.podcast_floor", "quality_gate.gate_floor", False),
                     ("haiku_scrub_floor", "min_claude_score", True)]
    assert pairs == list(config_loader.PAIRED_LIMITS)


def _limits():
    return json.loads((ROOT / "config" / "limits.json").read_text())


def test_a_floor_step_across_its_pair_is_a_proposal(env):
    files = ["config/limits.json"]
    doc = _limits()
    doc["quality_gate"].update(gate_floor=25, podcast_floor=23)
    new = json.loads(json.dumps(doc))
    new["quality_gate"]["podcast_floor"] = 26
    v = ev.validate_change(env, files, {files[0]: (doc, new)}, 0.0)
    assert not v["auto_ok"] and v["reasons"] == [
        "pair: limits.quality_gate.podcast_floor 26 must be <= limits.quality_gate.gate_floor 25"]
    new["quality_gate"]["podcast_floor"] = 20   # floors still move both ways (producer, 2026-12-04)
    assert ev.validate_change(env, files, {files[0]: (doc, new)}, 0.0)["auto_ok"]
    doc = dict(_limits(), haiku_scrub_floor=19, min_claude_score=22)
    v = ev.validate_change(env, files, {files[0]: (doc, dict(doc, min_claude_score=19))}, 0.0)
    assert not v["auto_ok"] and v["reasons"] == [
        "pair: limits.haiku_scrub_floor 19 must be < limits.min_claude_score 19"]


def test_config_loader_rejects_crossed_floors(monkeypatch):
    import config_loader
    assert "limits.json" not in config_loader.validate_config()   # the live file is in order
    limits = _limits()
    limits["quality_gate"].update(gate_floor=25, podcast_floor=26)
    limits.update(haiku_scrub_floor=25, min_claude_score=25)
    monkeypatch.setattr(config_loader, "load_limits_config", lambda: limits)
    errors = config_loader.validate_config().get("limits.json", [])
    assert "quality_gate.podcast_floor 26 must be <= quality_gate.gate_floor 25" in errors
    assert "haiku_scrub_floor 25 must be < min_claude_score 25" in errors


# ── Task 2: diff validator ───────────────────────────────────────────────────

LIMITS = {"min_claude_score": 25, "haiku_scrub_floor": 13, "extra": 1}


def _limits_change(**new):
    return {"config/limits.json": (dict(LIMITS), dict(LIMITS, **new))}


def test_json_changes_lists_leaf_paths():
    changes = ev.json_changes({"a": {"b": 1, "c": 2}}, {"a": {"b": 1, "c": 3}, "d": 4})
    assert (["a", "c"], 2, 3) in changes
    assert (["d"], None, 4) in changes
    assert len(changes) == 2


def test_one_knob_ok(env):
    v = ev.validate_change(env, ["config/limits.json"], _limits_change(min_claude_score=28), None)
    assert v["auto_ok"], v["reasons"]
    assert v["knob"] == "limits.min_claude_score"
    assert (v["old"], v["new"]) == (25, 28)
    assert v["signal"] == "both"


def test_two_knobs_is_proposal(env):
    v = ev.validate_change(env, ["config/limits.json"],
                           _limits_change(min_claude_score=28, haiku_scrub_floor=14), None)
    assert not v["auto_ok"]
    assert any("more than one" in r for r in v["reasons"])


def test_unlisted_key_is_proposal(env):
    v = ev.validate_change(env, ["config/limits.json"], _limits_change(extra=2), None)
    assert not v["auto_ok"]
    assert any("not in the envelope" in r for r in v["reasons"])


@pytest.mark.parametrize("path", [".github/workflows/x.yml", "evolution/tunables.yaml",
                                  "config/prompts.json", "calibration_agent.py", "CLAUDE.md"])
def test_forbidden_file_is_proposal(env, path):
    docs = _limits_change(min_claude_score=28)
    v = ev.validate_change(env, ["config/limits.json", path], docs, None)
    assert not v["auto_ok"]
    assert any("forbidden" in r for r in v["reasons"])


def test_unlisted_file_is_proposal(env):
    v = ev.validate_change(env, ["config/filters.json"],
                           {"config/filters.json": ({"x": 1}, {"x": 2})}, None)
    assert not v["auto_ok"]


def test_podcast_json_outside_runtime_is_proposal(env):
    env = dict(env, knobs=dict(env["knobs"], **{"runtime.batch_poll_timeout_s": {
        "file": "config/podcast.json", "path": ["runtime", "batch_poll_timeout_s"], "type": "int",
        "min": 300, "max": 2400, "max_step": 120, "baseline": 1200, "drift_budget": 240,
        "signal": "run_health", "cost_bearing": False, "cost_per_unit_usd_month": None,
        "proposal_only": False}}))
    old = {"trace": {"rule": "a"}, "runtime": {"batch_poll_timeout_s": 1200}}
    ok = ev.validate_change(env, ["config/podcast.json"], {"config/podcast.json": (
        old, {"trace": {"rule": "a"}, "runtime": {"batch_poll_timeout_s": 1320}})}, None)
    assert ok["auto_ok"], ok["reasons"]
    bad = ev.validate_change(env, ["config/podcast.json"], {"config/podcast.json": (
        old, {"trace": {"rule": "b"}, "runtime": {"batch_poll_timeout_s": 1200}})}, None)
    assert not bad["auto_ok"]


def _cost_env(env, per_unit):
    knob = dict(env["knobs"]["limits.min_claude_score"], cost_bearing=True,
                cost_per_unit_usd_month=per_unit)
    return dict(env, knobs=dict(env["knobs"], **{"limits.min_claude_score": knob}))


def test_cost_bearing_over_cap_is_proposal(env):
    v = ev.validate_change(_cost_env(env, 0.01), ["config/limits.json"],
                           _limits_change(min_claude_score=28), 35.0)
    assert not v["auto_ok"]
    assert any("cap" in r for r in v["reasons"])


def test_cost_bearing_under_cap_ok(env):
    v = ev.validate_change(_cost_env(env, 0.01), ["config/limits.json"],
                           _limits_change(min_claude_score=28), 30.0)
    assert v["auto_ok"], v["reasons"]


def test_cost_saving_change_ok_even_over_cap(env):
    v = ev.validate_change(_cost_env(env, 0.01), ["config/limits.json"],
                           _limits_change(min_claude_score=22), 40.0)
    assert v["auto_ok"], v["reasons"]


def test_cost_bearing_without_estimate_is_proposal(env):
    v = ev.validate_change(_cost_env(env, None), ["config/limits.json"],
                           _limits_change(min_claude_score=28), 30.0)
    assert not v["auto_ok"]
    assert any("estimate" in r for r in v["reasons"])


def test_cost_bearing_without_projection_is_proposal(env):
    v = ev.validate_change(_cost_env(env, 0.01), ["config/limits.json"],
                           _limits_change(min_claude_score=28), None)
    assert not v["auto_ok"]


def test_proposal_only_knob(env):
    v = ev.validate_change(env, ["feeds.opml"], {}, None)
    assert not v["auto_ok"]
    assert any("proposal_only" in r for r in v["reasons"])


def test_weight_profile_counts_as_one(env):
    old = {"general": {"w_quality": 0.20, "w_relevance": 0.60, "w_local": 0.20},
           "news": {"w_quality": 0.15, "w_relevance": 0.65, "w_local": 0.20}}
    new = {"general": {"w_quality": 0.18, "w_relevance": 0.62, "w_local": 0.20}, "news": old["news"]}
    v = ev.validate_change(env, ["config/scoring_weights.json"],
                           {"config/scoring_weights.json": (old, new)}, None)
    assert v["auto_ok"], v["reasons"]
    assert v["knob"] == "scoring_weights.general"


def test_two_weight_profiles_is_proposal(env):
    old = {"general": {"w_quality": 0.20, "w_relevance": 0.60, "w_local": 0.20},
           "news": {"w_quality": 0.15, "w_relevance": 0.65, "w_local": 0.20}}
    new = {"general": {"w_quality": 0.22, "w_relevance": 0.58, "w_local": 0.20},
           "news": {"w_quality": 0.17, "w_relevance": 0.63, "w_local": 0.20}}
    v = ev.validate_change(env, ["config/scoring_weights.json"],
                           {"config/scoring_weights.json": (old, new)}, None)
    assert not v["auto_ok"]


def test_inherited_key_uses_baseline_as_old(env):
    sched_old = {"holdover_threshold": 15, "schedule": {"monday": {"min_score": 28}}}
    sched_new = {"holdover_threshold": 15, "schedule": {"monday": {"min_score": 28, "holdover_threshold": 20}}}
    v = ev.validate_change(env, ["config/podcast_schedule.json"],
                           {"config/podcast_schedule.json": (sched_old, sched_new)}, None)
    assert v["auto_ok"], v["reasons"]
    assert v["old"] == 15


def test_empty_change_is_not_auto(env):
    v = ev.validate_change(env, [], {}, None)
    assert not v["auto_ok"]


# ── Task 3: ledger, lock, retry block ────────────────────────────────────────

def _entry(**kw):
    base = {"id": "e1", "repo": "zirnhelt/super-rss-feed", "mode": "live", "knob": "k", "old": 1, "new": 2,
            "direction": 1, "signal": "both", "status": "measuring", "outcome": None}
    return dict(base, **kw)


def test_append_and_read_ledger(tmp_path):
    path = tmp_path / "ledger.jsonl"
    ev.append_entry(_entry(id="a"), path)
    ev.append_entry(_entry(id="b"), path)
    assert [e["id"] for e in ev.read_ledger(path)] == ["a", "b"]


def test_read_ledger_skips_bad_lines(tmp_path):
    path = tmp_path / "ledger.jsonl"
    path.write_text('{"id": "a"}\nnot json\n\n{"id": "b"}\n')
    assert [e["id"] for e in ev.read_ledger(path)] == ["a", "b"]


def test_read_ledger_missing_file(tmp_path):
    assert ev.read_ledger(tmp_path / "nope.jsonl") == []


def test_ledger_latest_state_wins(tmp_path):
    # An entry is re-appended with the same id when its status changes; the last row wins.
    path = tmp_path / "ledger.jsonl"
    ev.append_entry(_entry(id="a"), path)
    ev.append_entry(_entry(id="a", status="closed", outcome="kept"), path)
    assert ev.current_entries(ev.read_ledger(path)) == [_entry(id="a", status="closed", outcome="kept")]


def test_lock_free_when_closed():
    assert ev.lock_holder([_entry(status="closed", outcome="kept")], [], "both") is None


def test_lock_held_by_own_measuring():
    assert ev.lock_holder([_entry()], [], "run_health")["id"] == "e1"


def test_lock_held_by_peer_grade_change():
    assert ev.lock_holder([], [_entry(id="p", signal="grade")], "both")["id"] == "p"


def test_peer_health_only_does_not_block_grade_change():
    assert ev.lock_holder([], [_entry(id="p", signal="run_health")], "both") is None


def test_peer_change_does_not_block_health_change():
    assert ev.lock_holder([], [_entry(id="p", signal="both")], "run_health") is None


def test_remote_ledger_failure_holds_lock():
    assert ev.lock_holder([], None, "both")["id"] == "peer-unreachable"
    assert ev.lock_holder([], None, "run_health") is None


def test_fetch_peer_ledger_failure_returns_none(monkeypatch):
    def boom(*a, **k):
        raise OSError("down")
    monkeypatch.setattr(ev.urllib.request, "urlopen", boom)
    assert ev.fetch_peer_ledger("https://example.invalid/ledger.jsonl") is None
    assert ev.fetch_peer_ledger("") is None


def test_shadow_would_merge_holds_lock_in_shadow():
    assert ev.lock_holder([_entry(mode="shadow", outcome="would_merge")], [], "both") is not None


def test_retry_blocked_14_days_same_direction_only():
    ledger = [_entry(knob="k", direction=1, status="closed", outcome="reverted", blocked_until="2026-12-15")]
    assert ev.retry_blocked(ledger, "k", 1, date(2026, 12, 10)) == date(2026, 12, 15)
    assert ev.retry_blocked(ledger, "k", -1, date(2026, 12, 10)) is None
    assert ev.retry_blocked(ledger, "k", 1, date(2026, 12, 15)) is None
    assert ev.retry_blocked(ledger, "other", 1, date(2026, 12, 10)) is None


def test_shadow_would_revert_also_blocks():
    ledger = [_entry(mode="shadow", status="closed", outcome="would_revert", blocked_until="2026-12-15")]
    assert ev.retry_blocked(ledger, "k", 1, date(2026, 12, 1)) == date(2026, 12, 15)


# ── Task 4: evaluator ────────────────────────────────────────────────────────

MERGED = date(2026, 12, 8)   # a Tuesday


def _grades(start, values):
    """One graded episode per day from `start`; None = no episode that day."""
    rows = []
    for i, v in enumerate(values):
        if v is not None:
            rows.append({"date": (start + timedelta(days=i)).isoformat(), "overall": v})
    return rows


def _health(start, rows):
    out = []
    for i, r in enumerate(rows):
        out.append(dict({"date": (start + timedelta(days=i)).isoformat(), "failed": False,
                         "repair_minutes": None, "cost_per_episode": 1.0}, **r))
    return out


BASE_GRADES = _grades(MERGED - timedelta(days=7), [3.8] * 7)
BASE_HEALTH = _health(MERGED - timedelta(days=7), [{}] * 7)


def _decide(grades=(), health=(), sd=0.1, days_after=4, signal="both", confounders=()):
    # days_after is the evaluate day; the window ends the day before it (fix pair 4).
    entry = {"id": "e", "merged_at": MERGED.isoformat() + "T12:00:00Z", "signal": signal}
    return ev.decide(entry, BASE_GRADES + list(grades), BASE_HEALTH + list(health), sd,
                     MERGED + timedelta(days=days_after), list(confounders))


AFTER = MERGED + timedelta(days=1)


def test_baseline_window_excludes_days_and_merge_day():
    rows = _grades(MERGED - timedelta(days=8), [1, 2, 3, 4, 5, 6, 7, 8, 9])
    window = ev.baseline_window(rows, MERGED, {MERGED - timedelta(days=2)})
    assert [r["overall"] for r in window] == [1, 2, 3, 4, 5, 6, 8]   # reaches past the excluded day


def test_three_bad_episodes_revert():
    assert _decide(_grades(AFTER, [3.3, 3.3, 3.3]))[0] == "revert"


def test_two_bad_one_good_continues():
    assert _decide(_grades(AFTER, [3.4, 3.4, 3.8]))[0] == "continue"   # mean drop 0.27 < 0.3


def test_drop_within_noise_continues():
    assert _decide(_grades(AFTER, [3.3, 3.3, 3.3]), sd=0.3)[0] == "continue"


def test_weekday_compare_changes_the_verdict():
    base = _grades(MERGED - timedelta(days=7), [2.8, 3.9, 3.9, 3.9, 3.9, 3.9, 3.9])  # Tue weak
    after = _grades(MERGED, [2.8, 3.6, 3.6])   # Tue, Wed, Thu
    assert ev.grade_regressed(base, after, 0.1) is None
    no_tuesday = base[1:]   # without the weak Tuesday, the after-Tuesday reads as a drop
    assert ev.grade_regressed(no_tuesday, after, 0.1) is not None


def test_skipped_episode_does_not_count():
    assert _decide(_grades(AFTER, [3.3, None, 3.3]))[0] == "continue"
    assert _decide(_grades(AFTER, [3.3, None, 3.3, 3.3]), days_after=5)[0] == "revert"


def test_window_extends_max_14_days():
    sparse = _grades(AFTER, [3.8, None, None, 3.8, None, None, None, 3.8, None, None])
    assert _decide(sparse, _health(AFTER, [{}] * 14), days_after=8)[0] == "continue"
    assert _decide(sparse, _health(AFTER, [{}] * 14), days_after=11)[0] == "continue"
    assert _decide(sparse, _health(AFTER, [{}] * 14), days_after=15)[0] == "inconclusive"


def test_too_few_grades_at_end_inconclusive():
    sparse = _grades(AFTER, [3.8, None, None, None, None, None, None, None, None, 3.8])
    assert _decide(sparse, _health(AFTER, [{}] * 14), days_after=15)[0] == "inconclusive"


def test_new_failed_day_reverts():
    assert _decide(health=_health(AFTER, [{"failed": True}]), days_after=2)[0] == "revert"


def test_failed_day_ignored_for_grade_signal():
    assert _decide(health=_health(AFTER, [{"failed": True}]), days_after=2, signal="grade")[0] == "continue"


def test_repair_time_doubles_reverts():
    base = _health(MERGED - timedelta(days=7), [{"failed": True, "repair_minutes": 30}] + [{}] * 6)
    after = _health(AFTER, [{"failed": True, "repair_minutes": 70}, {}, {}])
    assert ev.health_regressed(base, after) is not None
    after_ok = _health(AFTER, [{"failed": True, "repair_minutes": 50}, {}, {}, {}, {}, {}, {}])
    assert ev.health_regressed(base, after_ok) is None


def test_cost_up_16pct_reverts():
    assert _decide(health=_health(AFTER, [{"cost_per_episode": 1.16}] * 3))[0] == "revert"
    assert _decide(health=_health(AFTER, [{"cost_per_episode": 1.14}] * 3))[0] == "continue"


def test_grades_ignored_for_health_signal():
    assert _decide(_grades(AFTER, [3.3, 3.3, 3.3]), signal="run_health")[0] == "continue"


def test_day7_kept():
    assert _decide(_grades(AFTER, [3.8] * 7), _health(AFTER, [{}] * 7), days_after=8)[0] == "kept"


def test_fixer_touched_envelope_file_inconclusive():
    conf = [{"sha": "abc", "kind": "fixer", "paths": ["config/limits.json"], "envelope": True}]
    out = _decide(_grades(AFTER, [3.8] * 7), _health(AFTER, [{}] * 7), days_after=8, confounders=conf)
    assert out[0] == "inconclusive"


def test_regression_still_reverts_with_confounder():
    conf = [{"sha": "abc", "kind": "fixer", "paths": ["config/limits.json"], "envelope": True}]
    assert _decide(_grades(AFTER, [3.3, 3.3, 3.3]), confounders=conf)[0] == "revert"


def test_backtest_runs_on_change_history_shape():
    history = [{"run_date": "2026-12-01", "knob": "limits.min_claude_score", "old_value": 13, "new_value": 16},
               {"run_date": "2026-12-08", "knob": "limits.haiku_scrub_floor", "old_value": 13, "new_value": 10}]
    health = _health(date(2026, 11, 24), [{}] * 15 + [{"failed": True}] + [{}] * 6)
    out = ev.backtest(history, health)
    assert [r["knob"] for r in out] == ["limits.min_claude_score", "limits.haiku_scrub_floor"]
    assert out[0]["outcome"] == "kept"
    assert out[1]["outcome"] == "reverted"


# ── Task 5: GitHub ops and CLI ───────────────────────────────────────────────

REPO = "zirnhelt/super-rss-feed"
PEER = "zirnhelt/curated-podcast-generator"


class FakeGH:
    """Routes (method, path prefix) to handlers; records every call."""

    def __init__(self):
        self.calls = []
        self.routes = []

    def on(self, method, prefix, fn):
        self.routes.append((method, prefix, fn))
        return self

    def __call__(self, method, path, body=None):
        self.calls.append((method, path, body))
        for m, p, fn in reversed(self.routes):
            if m == method and path.startswith(p):
                return fn(path, body)
        return {}

    def called(self, method, fragment):
        return [c for c in self.calls if c[0] == method and fragment in c[1]]


def _pr(number=7, sha="abc", draft=False, labels=("auto-tune",)):
    return {"number": number, "draft": draft, "head": {"sha": sha, "ref": "auto-tune/x"},
            "labels": [{"name": n} for n in labels]}


def _green_gh(conclusion="success", merge_ok=True, head_sha="abc"):
    gh = FakeGH()
    gh.on("POST", f"repos/{REPO}/pulls", lambda p, b: _pr())
    gh.on("GET", f"repos/{REPO}/pulls/7", lambda p, b: _pr(sha=head_sha))
    gh.on("GET", f"repos/{REPO}/commits/abc/check-runs", lambda p, b: {"check_runs": [
        {"name": "pytest", "status": "completed", "conclusion": conclusion}]})
    gh.on("GET", f"repos/{REPO}/pulls?", lambda p, b: [])
    gh.on("GET", f"repos/{PEER}/contents/evolution/ledger.jsonl", lambda p, b: {"content": "", "encoding": "base64"})

    def merge(p, b):
        if not merge_ok:
            raise ev.GhError(405, "Pull Request is not mergeable")
        return {"merged": True, "sha": "m1"}
    gh.on("PUT", f"repos/{REPO}/pulls/7/merge", merge)
    return gh


@pytest.fixture
def world(monkeypatch, tmp_path, env):
    """A sandboxed module: tmp ledger/health, no network, no sleeping, a valid one-knob diff."""
    monkeypatch.setattr(ev, "LEDGER_PATH", tmp_path / "ledger.jsonl")
    monkeypatch.setattr(ev, "HEALTH_PATH", tmp_path / "health.jsonl")
    monkeypatch.setattr(ev, "fetch_peer_ledger", lambda url, timeout=10: [])
    monkeypatch.setattr(ev, "_sleep", lambda s: None)
    monkeypatch.setattr(ev, "projected_monthly_usd", lambda e: 20.0)
    monkeypatch.setattr(ev, "branch_diff", lambda branch, remote=True: (["config/limits.json"], _limits_change(min_claude_score=28)))
    git_calls = []
    monkeypatch.setattr(ev, "git", lambda *a: git_calls.append(a) or "")
    state = {"env": dict(env, repo=REPO, peer_repo=PEER), "git": git_calls}
    monkeypatch.setattr(ev, "load_envelope", lambda path=None: state["env"])
    return state


def _live(world):
    world["env"] = dict(world["env"], mode="live")


def _propose_live(hypothesis="h"):
    """Live propose reserves; the workflow pushes the row; merge-reserved runs CI (fix pair 5)."""
    reserved = ev.propose("auto-tune/x", hypothesis, "grade", today=date(2026, 12, 5))
    assert reserved["status"] == "merging"
    return ev.merge_reserved() or reserved


def test_shadow_never_calls_merge(world, monkeypatch):
    gh = _green_gh()
    monkeypatch.setattr(ev, "gh", gh)
    entry = ev.propose("auto-tune/x", "raise the floor", "grade", today=date(2026, 12, 5))
    assert entry["outcome"] == "would_merge"
    assert entry["status"] == "measuring"
    assert not gh.called("PUT", "/merge")
    assert not gh.called("POST", "/pulls")
    assert ev.read_ledger(ev.LEDGER_PATH)[-1]["outcome"] == "would_merge"


def test_live_merges_only_on_green_current_head(world, monkeypatch):
    _live(world)
    gh = _green_gh()
    monkeypatch.setattr(ev, "gh", gh)
    entry = _propose_live("raise the floor")
    assert entry["outcome"] is None and entry["status"] == "measuring"
    assert entry["pr"] == 7 and entry["merge_sha"] == "m1"
    merge = gh.called("PUT", "/merge")[0]
    assert merge[2]["sha"] == "abc" and merge[2]["merge_method"] == "squash"
    assert gh.called("POST", "actions/workflows/tests.yml/dispatches")


def test_moved_head_is_not_merged(world, monkeypatch):
    _live(world)
    gh = _green_gh(head_sha="zzz")
    monkeypatch.setattr(ev, "gh", gh)
    entry = _propose_live("h")
    assert entry["outcome"] == "proposal"
    assert not gh.called("PUT", "/merge")


def test_red_ci_becomes_proposal(world, monkeypatch):
    _live(world)
    gh = _green_gh(conclusion="failure")
    monkeypatch.setattr(ev, "gh", gh)
    entry = _propose_live("h")
    assert entry["outcome"] == "proposal" and "CI" in entry["reason"]
    assert not gh.called("PUT", "/merge")


def test_ci_timeout_becomes_proposal(world, monkeypatch):
    _live(world)
    gh = _green_gh()
    gh.on("GET", f"repos/{REPO}/commits/abc/check-runs", lambda p, b: {"check_runs": []})
    monkeypatch.setattr(ev, "gh", gh)
    entry = _propose_live("h")
    assert entry["outcome"] == "proposal"


def test_conflicting_pr_becomes_proposal(world, monkeypatch):
    _live(world)
    gh = _green_gh(merge_ok=False)
    monkeypatch.setattr(ev, "gh", gh)
    entry = _propose_live("h")
    assert entry["outcome"] == "proposal" and "merge" in entry["reason"]
    assert gh.called("PATCH", f"repos/{REPO}/pulls/7")   # closed


def test_out_of_envelope_change_becomes_proposal(world, monkeypatch):
    _live(world)
    monkeypatch.setattr(ev, "branch_diff", lambda b, remote=True: (["config/limits.json"], _limits_change(min_claude_score=40)))
    gh = _green_gh()
    monkeypatch.setattr(ev, "gh", gh)
    entry = ev.propose("auto-tune/x", "h", "grade", today=date(2026, 12, 5))
    assert entry["outcome"] == "proposal"
    assert not gh.called("PUT", "/merge")
    opened = gh.called("POST", f"repos/{REPO}/pulls")
    assert opened and opened[0][2]["draft"] is True


def test_lock_held_stands_down(world, monkeypatch):
    _live(world)
    ev.append_entry(_entry(id="busy", repo=REPO), ev.LEDGER_PATH)
    gh = _green_gh()
    monkeypatch.setattr(ev, "gh", gh)
    entry = ev.propose("auto-tune/x", "h", "grade", today=date(2026, 12, 5))
    assert entry["outcome"] == "skipped" and "busy" in entry["reason"]
    assert not gh.called("POST", "/pulls")


def test_open_auto_tune_pr_holds_lock(world, monkeypatch):
    _live(world)
    gh = _green_gh()
    gh.on("GET", f"repos/{REPO}/pulls?", lambda p, b: [_pr(number=3)])
    monkeypatch.setattr(ev, "gh", gh)
    entry = ev.propose("auto-tune/x", "h", "grade", today=date(2026, 12, 5))
    assert entry["outcome"] == "skipped"


def test_retry_blocked_stands_down(world, monkeypatch):
    ev.append_entry(_entry(knob="limits.min_claude_score", direction=1, status="closed",
                           outcome="reverted", blocked_until="2026-12-15"), ev.LEDGER_PATH)
    monkeypatch.setattr(ev, "gh", _green_gh())
    entry = ev.propose("auto-tune/x", "h", "grade", today=date(2026, 12, 5))
    assert entry["outcome"] == "would_skip" and "2026-12-15" in entry["reason"]   # shadow (fix pair 7)


def test_merge_refuses_cross_repo_label_and_drafts(monkeypatch):
    gh = FakeGH()
    gh.on("GET", f"repos/{REPO}/pulls/9", lambda p, b: _pr(number=9, labels=("cross-repo-proposal",)))
    gh.on("GET", f"repos/{REPO}/pulls/8", lambda p, b: _pr(number=8, draft=True))
    monkeypatch.setattr(ev, "gh", gh)
    assert ev.merge_pr(REPO, 9, "abc") is False
    assert ev.merge_pr(REPO, 8, "abc") is False
    assert not gh.called("PUT", "/merge")


def test_cross_repo_proposal_is_draft_docs_only(monkeypatch):
    gh = FakeGH()
    gh.on("GET", f"repos/{PEER}/git/ref/heads/main", lambda p, b: {"object": {"sha": "base"}})
    gh.on("POST", f"repos/{PEER}/pulls", lambda p, b: {"number": 41})
    monkeypatch.setattr(ev, "gh", gh)
    number = ev.open_cross_repo_proposal(PEER, "Widen the deep-dive pool", "Evidence…", today=date(2026, 12, 5))
    assert number == 41
    pr = gh.called("POST", f"repos/{PEER}/pulls")[0][2]
    assert pr["draft"] is True
    puts = gh.called("PUT", f"repos/{PEER}/contents/")
    assert len(puts) == 1 and puts[0][1].startswith(f"repos/{PEER}/contents/docs/proposals/2026-12-05-")
    labels = gh.called("POST", f"repos/{PEER}/issues/41/labels")[0][2]["labels"]
    assert labels == ["cross-repo-proposal"]


def test_confounders_classified(monkeypatch, env):
    gh = FakeGH()
    commits = [
        {"sha": "a1", "commit": {"message": "Weekly feedback training [skip ci]", "author": {"name": "github-actions[bot]"}}},
        {"sha": "b2", "commit": {"message": "Merge pull request #9 from zirnhelt/claude/roadmap-x", "author": {"name": "z"}}},
        {"sha": "c3", "commit": {"message": "Weekly feed discovery", "author": {"name": "github-actions[bot]"}}},
        {"sha": "d4", "commit": {"message": "Update caches [skip ci]", "author": {"name": "github-actions[bot]"}}},
    ]
    files = {"a1": ["config/feedback_examples.txt"], "b2": ["config/limits.json"], "c3": ["feeds.opml"],
             "d4": ["scored_articles_cache.json"]}
    gh.on("GET", f"repos/{REPO}/commits?", lambda p, b: commits)
    gh.on("GET", f"repos/{REPO}/commits/", lambda p, b: {"files": [{"filename": f} for f in files[p.rsplit('/', 1)[1]]]})
    monkeypatch.setattr(ev, "gh", gh)
    out = ev.collect_confounders(REPO, datetime(2026, 12, 1, tzinfo=timezone.utc), env)
    kinds = {c["sha"]: (c["kind"], c["envelope"]) for c in out}
    assert kinds == {"a1": ("trainer", False), "b2": ("fixer", True), "c3": ("discovery", False)}


def test_collect_health_failed_then_repaired(monkeypatch):
    gh = FakeGH()
    runs = {"workflow_runs": [
        {"conclusion": "failure", "created_at": "2026-12-04T06:00:00Z", "updated_at": "2026-12-04T06:10:00Z"},
        {"conclusion": "success", "created_at": "2026-12-04T07:00:00Z", "updated_at": "2026-12-04T07:25:00Z"},
    ]}
    gh.on("GET", f"repos/{REPO}/actions/workflows/generate-feed.yml/runs", lambda p, b: runs)
    monkeypatch.setattr(ev, "gh", gh)
    row = ev.collect_health(REPO, date(2026, 12, 4), "generate-feed.yml")
    assert row["failed"] is False and row["repair_minutes"] == 85


def test_collect_health_all_failed(monkeypatch):
    gh = FakeGH()
    gh.on("GET", f"repos/{REPO}/actions/workflows/generate-feed.yml/runs", lambda p, b: {"workflow_runs": [
        {"conclusion": "failure", "created_at": "2026-12-04T06:00:00Z", "updated_at": "2026-12-04T06:10:00Z"}]})
    monkeypatch.setattr(ev, "gh", gh)
    row = ev.collect_health(REPO, date(2026, 12, 4), "generate-feed.yml")
    assert row["failed"] is True and row["repair_minutes"] is None


def test_grader_sd_from_pairs():
    rows = [{"overall": 3.5, "pair_diff": d} for d in (0.2, -0.2, 0.2, -0.2, 0.2)]
    assert ev.grader_sd(rows) == pytest.approx(math.sqrt(0.04 / 2))
    assert ev.grader_sd(rows[:4]) == 0.3


def _measuring(world, mode):
    entry = _entry(id="chg", repo=REPO, mode=mode, knob="limits.min_claude_score", old=25, new=28,
                   merged_at="2026-12-08T12:00:00Z", pr=7, merge_sha="m1", signal="both",
                   outcome="would_merge" if mode == "shadow" else None)
    ev.append_entry(entry, ev.LEDGER_PATH)
    return entry


def _regression_sources(monkeypatch):
    """A simulated regression: three episodes 0.7 below a flat 3.8 baseline (past the
    0.6 threshold that the default grader SD of 0.3 implies)."""
    grades = BASE_GRADES + _grades(AFTER, [3.1, 3.1, 3.1])
    monkeypatch.setattr(ev, "load_grades", lambda env: grades)
    monkeypatch.setattr(ev, "collect_health", lambda repo, day, wf: {"date": day.isoformat(), "failed": False,
                                                                     "repair_minutes": None, "cost_per_episode": 1.0})
    monkeypatch.setattr(ev, "collect_confounders", lambda repo, since, env, exclude=(): [])
    ev.HEALTH_PATH.write_text("".join(json.dumps(r) + "\n" for r in BASE_HEALTH))


def test_evaluate_shadow_would_revert(world, monkeypatch):
    _measuring(world, "shadow")
    _regression_sources(monkeypatch)
    gh = FakeGH()
    monkeypatch.setattr(ev, "gh", gh)
    ev.evaluate(today=MERGED + timedelta(days=4))
    last = ev.current_entries(ev.read_ledger(ev.LEDGER_PATH))[-1]
    assert last["outcome"] == "would_revert" and last["status"] == "closed"
    assert last["blocked_until"] == (MERGED + timedelta(days=18)).isoformat()
    assert last["after"]["grade_mean"] == pytest.approx(3.1)
    assert not gh.calls and not world["git"]


def test_evaluate_live_reverts_simulated_regression(world, monkeypatch):
    _live(world)
    _measuring(world, "live")
    _regression_sources(monkeypatch)
    gh = FakeGH()
    gh.on("POST", f"repos/{REPO}/pulls", lambda p, b: _pr(number=12, sha="rev", labels=("auto-tune-revert",)))
    gh.on("GET", f"repos/{REPO}/pulls/12", lambda p, b: _pr(number=12, sha="rev", labels=("auto-tune-revert",)))
    gh.on("GET", f"repos/{REPO}/commits/rev/check-runs", lambda p, b: {"check_runs": [
        {"name": "pytest", "status": "completed", "conclusion": "success"}]})
    gh.on("PUT", f"repos/{REPO}/pulls/12/merge", lambda p, b: {"merged": True, "sha": "r1"})
    monkeypatch.setattr(ev, "gh", gh)
    ev.evaluate(today=MERGED + timedelta(days=4))
    last = ev.current_entries(ev.read_ledger(ev.LEDGER_PATH))[-1]
    assert last["outcome"] == "reverted" and last["revert_pr"] == 12
    assert ("revert", "--no-edit", "m1") in world["git"]
    assert gh.called("PUT", "pulls/12/merge")


def test_revert_conflict_alerts(world, monkeypatch):
    _live(world)
    _measuring(world, "live")
    _regression_sources(monkeypatch)

    def git(*args):
        world["git"].append(args)
        if args[:1] == ("revert",):
            raise ev.GitError("CONFLICT (content): Merge conflict in config/limits.json")
        return ""
    monkeypatch.setattr(ev, "git", git)
    gh = FakeGH()
    monkeypatch.setattr(ev, "gh", gh)
    ev.evaluate(today=MERGED + timedelta(days=4))
    last = ev.current_entries(ev.read_ledger(ev.LEDGER_PATH))[-1]
    assert last["status"] == "stuck" and last["outcome"] == "proposal"
    assert "revert failed" in last["reason"]
    assert ev.lock_holder(ev.read_ledger(ev.LEDGER_PATH), [], "run_health")["id"] == "chg"
    assert "revert failed" in ev.summary(days=7, today=MERGED + timedelta(days=4))


def test_evaluate_appends_yesterdays_health_once(world, monkeypatch):
    monkeypatch.setattr(ev, "load_grades", lambda env: [])
    monkeypatch.setattr(ev, "collect_health", lambda repo, day, wf: {"date": day.isoformat(), "failed": False,
                                                                     "repair_minutes": None, "cost_per_episode": None})
    monkeypatch.setattr(ev, "gh", FakeGH())
    ev.evaluate(today=date(2026, 12, 5))
    ev.evaluate(today=date(2026, 12, 5))
    rows = ev.read_ledger(ev.HEALTH_PATH)
    assert [r["date"] for r in rows] == ["2026-12-04"]


def test_cli_exits_zero_on_proposal(world, monkeypatch):
    monkeypatch.setattr(ev, "branch_diff", lambda b, remote=True: (["CLAUDE.md"], {}))
    monkeypatch.setattr(ev, "gh", _green_gh())
    assert ev.main(["propose", "--branch", "auto-tune/x", "--hypothesis", "h", "--metric", "grade"]) == 0


def test_default_grader_sd_needs_point_six_drop():
    # Until the shadow week measures the grader, a 0.5 drop is inside the noise.
    assert _decide(_grades(AFTER, [3.3, 3.3, 3.3]), sd=ev.grader_sd([]))[0] == "continue"
    assert _decide(_grades(AFTER, [3.1, 3.1, 3.1]), sd=ev.grader_sd([]))[0] == "revert"


def test_revert_dispatches_tests_on_the_branch_it_pushed(world, monkeypatch):
    _live(world)
    entry = _entry(id="2026-12-08:limits.min_claude_score", repo=REPO, mode="live", knob="limits.min_claude_score",
                   old=25, new=28, merged_at="2026-12-08T12:00:00Z", pr=7, merge_sha="m1", signal="both")
    ev.append_entry(entry, ev.LEDGER_PATH)
    _regression_sources(monkeypatch)
    gh = FakeGH()
    gh.on("POST", f"repos/{REPO}/pulls", lambda p, b: _pr(number=12, sha="rev", labels=("auto-tune-revert",)))
    gh.on("GET", f"repos/{REPO}/pulls/12", lambda p, b: _pr(number=12, sha="rev", labels=("auto-tune-revert",)))
    gh.on("GET", f"repos/{REPO}/commits/rev/check-runs", lambda p, b: {"check_runs": [
        {"name": "pytest", "status": "completed", "conclusion": "success"}]})
    gh.on("PUT", f"repos/{REPO}/pulls/12/merge", lambda p, b: {"merged": True, "sha": "r1"})
    monkeypatch.setattr(ev, "gh", gh)
    ev.evaluate(today=MERGED + timedelta(days=4))
    pushed = [a for a in world["git"] if a[:1] == ("push",)][0][-1]
    dispatched = gh.called("POST", "tests.yml/dispatches")[0][2]["ref"]
    opened = gh.called("POST", f"repos/{REPO}/pulls")[0][2]["head"]
    assert pushed == dispatched == opened
    assert ":" not in pushed


def test_envelope_names_its_signal_sources(env):
    raw = ev.yaml.safe_load(ev.ENVELOPE_PATH.read_text())
    assert raw["health_workflow"] == "generate-feed.yml"
    assert raw["cost_source"] == "calibration_stats"
    assert raw["grades_source"].endswith("/podcasts/grades.jsonl")


def test_weights_respect_the_scoring_rule(env):
    # .claude/rules/scoring.md: w_local stays where it is (an editorial commitment);
    # w_quality stays within 0.15-0.20 in the general and news profiles.
    for name in ("scoring_weights.general", "scoring_weights.news", "scoring_weights.podcast"):
        local = env["groups"][name]["members"]["w_local"]
        assert local["min"] == local["max"] == local["baseline"], name
    for name in ("scoring_weights.general", "scoring_weights.news"):
        quality = env["groups"][name]["members"]["w_quality"]
        assert quality["min"] >= 0.15 and quality["max"] <= 0.20, name


def test_shadow_propose_deletes_the_pushed_branch(world, monkeypatch):
    gh = _green_gh()
    monkeypatch.setattr(ev, "gh", gh)
    ev.propose("auto-tune/x", "h", "grade", today=date(2026, 12, 5))
    assert gh.called("DELETE", f"repos/{REPO}/git/refs/heads/auto-tune/x")


def test_shadow_proposal_and_skip_clean_up_their_branch(world, monkeypatch):
    gh = _green_gh()
    monkeypatch.setattr(ev, "gh", gh)
    monkeypatch.setattr(ev, "branch_diff", lambda b, remote=True: (["config/limits.json"], _limits_change(min_claude_score=40)))
    assert ev.propose("auto-tune/x", "h", "grade", today=date(2026, 12, 5))["outcome"] == "would_propose"
    assert len(gh.called("DELETE", "git/refs/heads/auto-tune/x")) == 1
    ev.append_entry(_entry(id="busy", repo=REPO), ev.LEDGER_PATH)
    monkeypatch.setattr(ev, "branch_diff", lambda b, remote=True: (["config/limits.json"], _limits_change(min_claude_score=28)))
    assert ev.propose("auto-tune/x", "h", "grade", today=date(2026, 12, 5))["outcome"] == "would_skip"
    assert len(gh.called("DELETE", "git/refs/heads/auto-tune/x")) == 2


# ── Task 9: signal proposer (used by the podcast's copy) ─────────────────────

def _signal_env(env):
    knob = {"file": "config/podcast.json", "path": ["runtime", "storyboard_batch_timeout_s"], "type": "int",
            "min": 120, "max": 900, "max_step": 120, "baseline": 300, "drift_budget": 240,
            "signal": "run_health", "cost_bearing": False, "cost_per_unit_usd_month": None,
            "proposal_only": False,
            "raise_on": {"signal": "degraded:script/storyboard-batch", "evidence": "not finished in"}}
    return dict(env, knobs={"runtime.storyboard_batch_timeout_s": knob})


def _nights(*signal_maps, start=date(2026, 12, 4)):
    return [{"date": (start - timedelta(days=i)).isoformat(), "signals": s} for i, s in enumerate(signal_maps)]


TIMEOUT = {"degraded:script/storyboard-batch": "degrade() row: batch not finished in 300s; planned in real time"}


def test_signal_twice_in_7_proposes_one_step(env):
    out = ev.propose_from_signals(_nights(TIMEOUT, {}, TIMEOUT), _signal_env(env), {"runtime.storyboard_batch_timeout_s": 300})
    assert out["knob"] == "runtime.storyboard_batch_timeout_s"
    assert (out["old"], out["new"]) == (300, 420)
    assert "2 of the last 7" in out["hypothesis"]


def test_signal_once_no_proposal(env):
    assert ev.propose_from_signals(_nights(TIMEOUT, {}, {}), _signal_env(env), {"runtime.storyboard_batch_timeout_s": 300}) is None


def test_signal_older_than_7_nights_ignored(env):
    nights = _nights(TIMEOUT, {}, {}, {}, {}, {}, {}, TIMEOUT)
    assert ev.propose_from_signals(nights, _signal_env(env), {"runtime.storyboard_batch_timeout_s": 300}) is None


def test_unmapped_signal_ignored(env):
    other = {"degraded:script/weather-fallback": "degrade() row: Open-Meteo did not answer"}
    assert ev.propose_from_signals(_nights(other, other), _signal_env(env), {"runtime.storyboard_batch_timeout_s": 300}) is None


def test_evidence_must_match(env):
    not_submitted = {"degraded:script/storyboard-batch": "degrade() row: batch not submitted (429); planned in real time"}
    assert ev.propose_from_signals(_nights(not_submitted, not_submitted), _signal_env(env),
                                   {"runtime.storyboard_batch_timeout_s": 300}) is None


def test_at_max_no_proposal(env):
    assert ev.propose_from_signals(_nights(TIMEOUT, TIMEOUT), _signal_env(env), {"runtime.storyboard_batch_timeout_s": 900}) is None


def test_step_clamped_to_max(env):
    out = ev.propose_from_signals(_nights(TIMEOUT, TIMEOUT), _signal_env(env), {"runtime.storyboard_batch_timeout_s": 840})
    assert out["new"] == 900


def test_apply_knob_text_changes_one_value(tmp_path):
    path = tmp_path / "podcast.json"
    original = '{\n  "title": "x",\n  "runtime": {\n    "batch_poll_timeout_s": 1200,\n    "storyboard_batch_timeout_s": 300\n  }\n}\n'
    path.write_text(original)
    ev.apply_knob_text(path, ["runtime", "storyboard_batch_timeout_s"], 420)
    assert path.read_text() == original.replace('"storyboard_batch_timeout_s": 300', '"storyboard_batch_timeout_s": 420')


def test_apply_knob_text_refuses_ambiguous_key(tmp_path):
    path = tmp_path / "x.json"
    path.write_text('{"a": {"k": 1}, "b": {"k": 2}}')
    with pytest.raises(ValueError):
        ev.apply_knob_text(path, ["a", "k"], 3)


def test_current_values_read_from_files(env, tmp_path, monkeypatch):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "podcast.json").write_text('{"runtime": {"storyboard_batch_timeout_s": 300}}')
    monkeypatch.setattr(ev, "ROOT", tmp_path)
    assert ev.current_values(_signal_env(env)) == {"runtime.storyboard_batch_timeout_s": 300}


# Bump together with curated-podcast-generator's copy; a mismatch means the copies diverged.
SHARED_MODULE_VERSION = "1.7.1"


def test_module_copy_version():
    assert ev.__version__ == SHARED_MODULE_VERSION


# ── Ledger integrity (fix pair 1: audits X1, X2, X3, #10, feed E4) ───────────
# Identical block in both repos: a synthetic envelope and a fake GitHub, so the
# shared module's ledger behaviour is pinned wherever the module ships.

LEDGER_DAY = date(2026, 12, 8)
LEDGER_ENV = {"repo": "o/r", "peer_repo": "o/p", "mode": "shadow", "peer_ledger_url": "",
              "measurement_days": 7, "retry_block_days": 14, "health_workflow": "daily.yml"}
LEDGER_VERDICT = {"auto_ok": True, "knob": "runtime.k", "old": 1, "new": 2, "signal": "run_health",
                  "reasons": []}


class _Hub:
    """A fake GitHub that remembers PRs: opened, labelled, CI green, merged."""

    def __init__(self):
        self.prs = {}
        self.peer_ledger = ""   # served by the contents API (fix pair 5)

    def _view(self, n):
        pr = self.prs[n]
        return dict(pr, head={"sha": f"h{n}", "ref": pr.get("head_ref", "")}, labels=[{"name": x} for x in pr["labels"]],
                    user={"login": pr.get("author", "github-actions[bot]")})

    def __call__(self, method, path, body=None):
        m = re.match(r"repos/o/r/(pulls|issues)/(\d+)(/merge|/labels)?$", path)
        if method == "POST" and path == "repos/o/r/pulls":
            n = len(self.prs) + 1
            self.prs[n] = {"number": n, "body": body["body"], "draft": body["draft"], "labels": [],
                           "head_ref": body["head"],
                           "merged_at": None, "merge_commit_sha": None}
            return {"number": n}
        if m and m.group(3) == "/labels":
            self.prs[int(m.group(2))]["labels"] += body["labels"]
            return {}
        if method == "PATCH" and m:
            self.prs[int(m.group(2))]["state"] = body["state"]
            return {}
        if m and m.group(3) == "/merge":
            n = int(m.group(2))
            self.prs[n].update(merged_at=f"{LEDGER_DAY.isoformat()}T12:00:00Z", merge_commit_sha=f"m{n}")
            return {"merged": True, "sha": f"m{n}"}
        if method == "GET" and m:
            return self._view(int(m.group(2)))
        if method == "GET" and "/check-runs" in path:
            return {"check_runs": [{"name": "pytest", "status": "completed", "conclusion": "success"}]}
        if method == "GET" and path.startswith("repos/o/p/contents/evolution/ledger.jsonl"):
            import base64
            return {"encoding": "base64", "content": base64.b64encode(self.peer_ledger.encode()).decode()}
        if method == "GET" and "head=o:" in path:
            ref = path.split("head=o:", 1)[1]
            return [self._view(n) for n in self.prs if self.prs[n]["head_ref"] == ref]
        if method == "GET" and path.startswith("repos/o/r/pulls?state=closed"):
            return [self._view(n) for n in self.prs
                    if self.prs[n]["merged_at"] or self.prs[n].get("state") == "closed"]
        if method == "GET" and path.startswith("repos/o/r/pulls?"):
            return []
        return {}


@pytest.fixture
def ledger_world(monkeypatch, tmp_path):
    state = {"env": dict(LEDGER_ENV), "git": []}
    monkeypatch.setattr(ev, "LEDGER_PATH", tmp_path / "ledger.jsonl")
    monkeypatch.setattr(ev, "HEALTH_PATH", tmp_path / "health.jsonl")
    monkeypatch.setattr(ev, "load_envelope", lambda path=None: state["env"])
    monkeypatch.setattr(ev, "branch_diff", lambda branch, remote=True: ([], {}))
    monkeypatch.setattr(ev, "projected_monthly_usd", lambda env: 0.0)
    monkeypatch.setattr(ev, "validate_change", lambda *a: dict(LEDGER_VERDICT))
    monkeypatch.setattr(ev, "fetch_peer_ledger", lambda url, timeout=10: [])
    monkeypatch.setattr(ev, "git", lambda *a: state["git"].append(a) or "")
    monkeypatch.setattr(ev, "gh", lambda *a, **k: {})
    monkeypatch.setattr(ev, "_sleep", lambda s: None)
    monkeypatch.setattr(ev, "collect_health", lambda repo, day, wf: {
        "date": day.isoformat(), "failed": False, "repair_minutes": None, "cost_per_episode": 1.0})
    monkeypatch.setattr(ev, "load_grades", lambda env: [])
    monkeypatch.setattr(ev, "collect_confounders", lambda *a, **k: [])
    monkeypatch.setattr(ev, "decide", lambda *a, **k: ("continue", ""))
    return state


def _hub(world, monkeypatch):
    world["env"]["mode"] = "live"
    hub = _Hub()
    monkeypatch.setattr(ev, "gh", hub)
    return hub


def _propose_live(branch="auto-tune/a"):
    """Live propose is two commands with the workflow's ledger push between them (fix pair 5)."""
    reserved = ev.propose(branch, "h", "m", today=LEDGER_DAY)
    return ev.merge_reserved() or reserved


def test_same_day_rerun_never_masks_a_measuring_change(ledger_world):
    # X1: the second run's `skipped` row used to share the id and release the lock.
    first = ev.propose("auto-tune/a", "h", "m", today=LEDGER_DAY)
    second = ev.propose("auto-tune/a", "h", "m", today=LEDGER_DAY)
    assert first["status"] == "measuring" and second["outcome"] == "would_skip"   # shadow (fix pair 7)
    assert second["id"] != first["id"]
    assert ev.lock_holder(ev.read_ledger(ev.LEDGER_PATH), [], "run_health")["id"] == first["id"]


def test_every_proposal_gets_its_own_id(ledger_world):
    ids = {ev.propose("auto-tune/a", "h", "m", today=LEDGER_DAY)["id"] for _ in range(3)}
    assert len(ids) == 3


@pytest.mark.parametrize("own", [
    [{"status": "closed"}],                                   # no id
    [{"status": "measuring"}, {"status": "closed"}],          # id-less rows never collapse
    [{"id": "a", "status": "merging"}],                       # unknown status
    [{"id": "a"}],                                            # no status
])
def test_lock_fails_closed_on_own_rows(own):
    assert ev.lock_holder(own, [], "run_health") is not None


@pytest.mark.parametrize("peer", [
    [{"id": "p", "status": "measuring"}],                     # no signal
    [{"id": "p", "status": "measuring", "signal": "typo"}],   # unknown signal
    [{"id": "p", "status": "merging", "signal": "grade"}],    # unknown status
    [{"status": "closed", "signal": "run_health"}],           # no id
])
def test_lock_fails_closed_on_peer_rows(peer):
    assert ev.lock_holder([], peer, "both") is not None


def test_lock_free_only_on_known_closed_rows():
    own = [{"id": "a", "status": "measuring"}, {"id": "a", "status": "closed", "outcome": "kept"}]
    peer = [{"id": "p", "status": "measuring", "signal": "run_health"}, {"id": "q", "status": "closed"}]
    assert ev.lock_holder(own, peer, "both") is None


def test_unreadable_peer_ledger_holds_grade_changes(monkeypatch):
    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b'{"id": "p", "status": "closed"}\nnot json\n'
    monkeypatch.setattr(ev.urllib.request, "urlopen", lambda *a, **k: Resp())
    assert ev.fetch_peer_ledger("https://example.invalid/ledger.jsonl") is None
    assert ev.lock_holder([], None, "both") is not None


def test_x2_merged_change_survives_a_lost_ledger_commit(ledger_world, monkeypatch):
    # X2 / E4: live merge, then the workflow's commit step fails, so main never gets
    # the row. The next run rebuilds it from the merged PR and the lock holds.
    hub = _hub(ledger_world, monkeypatch)
    entry = _propose_live()
    assert entry["status"] == "measuring" and hub.prs[entry["pr"]]["merged_at"]
    ev.LEDGER_PATH.unlink()
    ev.evaluate(today=LEDGER_DAY)
    rows = ev.current_entries(ev.read_ledger(ev.LEDGER_PATH))
    assert [(r["id"], r["status"], r["merge_sha"]) for r in rows] == [(entry["id"], "measuring", "m1")]
    assert ev.lock_holder(ev.read_ledger(ev.LEDGER_PATH), [], "run_health")["id"] == entry["id"]
    again = _propose_live("auto-tune/b")
    assert again["outcome"] == "skipped" and again["id"] != entry["id"]
    assert len(hub.prs) == 1


def test_x2_merged_revert_survives_a_lost_ledger_commit(ledger_world, monkeypatch):
    # The revert merged, its row was lost: the next run records `reverted` and does
    # not try to revert a second time (which would fail and leave the row stuck).
    hub = _hub(ledger_world, monkeypatch)
    ev.append_entry({"id": "chg", "mode": "live", "knob": "runtime.k", "old": 1, "new": 2, "direction": 1,
                     "signal": "run_health", "status": "measuring", "outcome": None, "pr": 0,
                     "merged_at": "2026-12-01T12:00:00Z", "merge_sha": "m0"}, ev.LEDGER_PATH)
    before = ev.LEDGER_PATH.read_text()
    monkeypatch.setattr(ev, "decide", lambda *a, **k: ("revert", "health regressed"))
    assert ev.evaluate(today=LEDGER_DAY)[0]["outcome"] == "reverted"
    ev.LEDGER_PATH.write_text(before)
    ledger_world["git"].clear()
    ev.evaluate(today=LEDGER_DAY)
    row = ev.current_entries(ev.read_ledger(ev.LEDGER_PATH))[-1]
    assert (row["id"], row["status"], row["outcome"], row["revert_pr"]) == ("chg", "closed", "reverted", 1)
    assert row["blocked_until"] == "2026-12-22"
    assert not [c for c in ledger_world["git"] if c[0] == "revert"] and len(hub.prs) == 1


def test_reconcile_ignores_a_marker_in_a_human_pr(ledger_world, monkeypatch):
    # A PR body is editable text: only the workflow bot's merged PRs rebuild rows,
    # so a hand-made PR carrying a marker can neither add a row nor close a live one.
    hub = _hub(ledger_world, monkeypatch)
    entry = _propose_live()
    hub.prs[entry["pr"]]["author"] = "someone"
    ev.LEDGER_PATH.unlink()
    assert ev.reconcile(ledger_world["env"], LEDGER_DAY) == []
    assert ev.read_ledger(ev.LEDGER_PATH) == []


def test_reconcile_ignores_an_edited_bot_revert_pr(ledger_world, monkeypatch):
    # An edited body on a genuine bot PR: its marker now names a live change, but the
    # PR's head ref (immutable once merged) belongs to another id, so nothing closes.
    hub = _hub(ledger_world, monkeypatch)
    live = {"id": "live", "mode": "live", "knob": "runtime.k", "old": 1, "new": 2, "direction": 1,
            "signal": "run_health", "status": "measuring", "outcome": None, "pr": 0,
            "merged_at": "2026-12-07T12:00:00Z", "merge_sha": "m0"}
    ev.append_entry(live, ev.LEDGER_PATH)
    hub.prs[1] = {"number": 1, "body": "Reverts #9" + ev._entry_marker(live), "draft": False,
                  "labels": ["auto-tune-revert"], "head_ref": "auto-tune-revert/2026-11-01-old-1",
                  "merged_at": "2026-12-07T13:00:00Z", "merge_commit_sha": "r1"}
    assert ev.reconcile(ledger_world["env"], LEDGER_DAY) == []
    assert ev.current_entries(ev.read_ledger(ev.LEDGER_PATH))[0]["status"] == "measuring"


def test_reconcile_reads_the_last_marker_not_one_in_model_text(ledger_world, monkeypatch):
    # The hypothesis (model-written) sits before the real marker; a marker inside it loses.
    hub = _hub(ledger_world, monkeypatch)
    entry = _propose_live()
    fake = dict(entry, id="phantom", knob="runtime.other")
    pr = hub.prs[entry["pr"]]
    pr["body"] = ev._entry_marker(fake) + pr["body"]
    ev.LEDGER_PATH.unlink()
    rows = ev.reconcile(ledger_world["env"], LEDGER_DAY)
    assert [r["id"] for r in rows] == [entry["id"]]


def test_reconcile_does_not_resurrect_old_merges(ledger_world, monkeypatch):
    hub = _hub(ledger_world, monkeypatch)
    entry = _propose_live()
    hub.prs[entry["pr"]]["merged_at"] = "2026-11-01T12:00:00Z"
    ev.LEDGER_PATH.unlink()
    assert ev.reconcile(ledger_world["env"], LEDGER_DAY) == []


def test_reconcile_adds_no_phantom_beside_a_recorded_merge(ledger_world, monkeypatch):
    # An edited marker with a new id on a merge the ledger already records adds nothing.
    hub = _hub(ledger_world, monkeypatch)
    entry = _propose_live()
    pr = hub.prs[entry["pr"]]
    pr["body"] = pr["body"].replace(entry["id"], "phantom")
    assert ev.reconcile(ledger_world["env"], LEDGER_DAY) == []


def test_non_utf8_json_is_unparseable_not_a_crash(monkeypatch):
    def bad_git(*args):
        raise UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte")
    monkeypatch.setattr(ev, "git", bad_git)
    assert ev._parsed("HEAD", "config/x.json") is ev.UNPARSEABLE


@pytest.mark.parametrize("bad", [10 ** 400, "high", None])
def test_direction_never_crashes_on_rejected_group_values(bad):
    # Against a float baseline a huge int overflows; a string or None has no order.
    assert ev._direction({"old": {"a": 0.5}, "new": {"a": bad}}) == 0


def test_evaluate_exits_nonzero_while_a_revert_is_stuck(ledger_world, capsys):
    # X3: a stuck revert used to leave the job green for up to six days.
    assert ev.main(["evaluate"]) == 0
    ev.append_entry({"id": "s", "knob": "runtime.k", "status": "stuck", "outcome": "proposal",
                     "reason": "revert failed (CI failure)"}, ev.LEDGER_PATH)
    assert ev.main(["evaluate"]) != 0
    assert "::error::" in capsys.readouterr().out


def test_failed_revert_push_returns_to_main(ledger_world, monkeypatch):
    # The workflow's always() commit pushes HEAD to main: HEAD must never be the revert branch.
    def git(*args):
        ledger_world["git"].append(args)
        if args[0] == "push":
            raise ev.GitError("rejected")
        return ""
    monkeypatch.setattr(ev, "git", git)
    with pytest.raises(ev.GitError):
        ev.open_revert_pr("o/r", {"id": "x", "merge_sha": "m"})
    assert ledger_world["git"][-1] == ("checkout", "main")


# ── Validator holes (fix pair 2: podcast audit #8, #1, #2, #24; feed audit 1, 2) ─
# Identical block in both repos: a synthetic envelope, so the shared validator is
# pinned wherever the module ships.

VAL_ENV = {
    "spend_cap_usd": 35.0,
    "forbidden_paths": ["CLAUDE.md", ".github/**", "*.py"],
    "knobs": {
        "c.n": {"file": "c.json", "path": ["n"], "type": "int", "min": 0, "max": 1000, "max_step": 60,
                "baseline": 300, "drift_budget": 120, "signal": "run_health"},
        "c.f": {"file": "c.json", "path": ["f"], "type": "float", "min": 0.0, "max": 1.0, "max_step": 0.1,
                "baseline": 0.5, "drift_budget": 0.2, "signal": "grade"},
        "c.cost": {"file": "c.json", "path": ["cost"], "type": "int", "min": 0, "max": 20, "max_step": 2,
                   "baseline": 10, "drift_budget": 4, "signal": "grade", "cost_bearing": True,
                   "cost_per_unit_usd_month": 0.5},
    },
    "groups": {
        "w": {"file": "w.json", "path": ["w"], "max_step": 0.1, "drift_budget": 0.2, "floors": {},
              "sum": 1.0, "signal": "grade",
              "members": {"a": {"min": 0.0, "max": 1.0, "baseline": 0.5},
                          "b": {"min": 0.0, "max": 1.0, "baseline": 0.5}}},
    },
}
VAL_DOC = {"n": 300, "f": 0.5, "cost": 10}


def _val(new, path="c.json", old=None, projected=0.0):
    old = VAL_DOC if old is None else old
    return ev.validate_change(VAL_ENV, [path], {path: (old, new)}, projected)


def _git(cwd, *args):
    import subprocess
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


def test_rename_of_a_hard_stop_file_is_rejected(tmp_path, monkeypatch):
    import os
    for key, value in {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                       "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
                       "GIT_COMMITTER_EMAIL": "t@t"}.items():
        monkeypatch.setenv(key, value)
    origin, work = tmp_path / "origin.git", tmp_path / "work"
    _git(tmp_path, "init", "--quiet", "--bare", "-b", "main", str(origin))
    _git(tmp_path, "init", "--quiet", "-b", "main", str(work))
    (work / "CLAUDE.md").write_text("# Rules every session needs\n" * 20)
    _git(work, "add", "-A")
    _git(work, "commit", "--quiet", "-m", "base")
    _git(work, "remote", "add", "origin", str(origin))
    _git(work, "push", "--quiet", "origin", "main")
    _git(work, "checkout", "--quiet", "-b", "auto-tune/x")
    _git(work, "mv", "CLAUDE.md", "notes.json")
    _git(work, "commit", "--quiet", "-m", "rename")
    _git(work, "push", "--quiet", "origin", "auto-tune/x")
    monkeypatch.setattr(ev, "ROOT", work)
    files, docs = ev.branch_diff("auto-tune/x")
    assert "CLAUDE.md" in files and "notes.json" in files
    v = ev.validate_change(VAL_ENV, files, docs, 0.0)
    assert not v["auto_ok"]
    assert "forbidden path: CLAUDE.md" in v["reasons"]
    assert "not valid JSON: notes.json" in v["reasons"]


def test_unparseable_json_is_a_reason():
    v = ev.validate_change(VAL_ENV, ["c.json"], {"c.json": (VAL_DOC, ev.UNPARSEABLE)}, 0.0)
    assert not v["auto_ok"] and v["reasons"] == ["not valid JSON: c.json"]


@pytest.mark.parametrize("new", [dict(VAL_DOC), {"cost": 10, "f": 0.5, "n": 300}])
def test_reformat_only_is_no_tunable_changed(new):
    v = _val(new)
    assert not v["auto_ok"] and v["knob"] is None
    assert v["reasons"] == ["no tunable changed"]


def test_int_to_float_with_the_same_value_is_rejected():
    v = _val(dict(VAL_DOC, n=300.0))
    assert not v["auto_ok"] and v["knob"] == "c.n"
    assert "expected int, got 300.0" in v["reasons"]
    assert any(r.startswith("no change") for r in v["reasons"])


def test_int_knob_given_a_float_step_is_rejected():
    v = _val(dict(VAL_DOC, n=330.0))
    assert not v["auto_ok"] and "expected int, got 330.0" in v["reasons"]


def test_float_knob_type_flip_is_no_change():
    v = _val(dict(VAL_DOC, f=1.0), old=dict(VAL_DOC, f=1))
    assert not v["auto_ok"] and "no change: c.f keeps 1" in v["reasons"]


_REAL_VALIDATE = ev.validate_change


def test_shadow_never_records_would_merge_for_a_no_op(ledger_world, monkeypatch):
    monkeypatch.setattr(ev, "validate_change", _REAL_VALIDATE)
    monkeypatch.setattr(ev, "load_envelope", lambda path=None: dict(VAL_ENV, **LEDGER_ENV))
    monkeypatch.setattr(ev, "branch_diff", lambda branch, remote=True: (["c.json"], {"c.json": (VAL_DOC, dict(VAL_DOC))}))
    entry = ev.propose("auto-tune/x", "h", "grade", today=LEDGER_DAY)
    assert entry["outcome"] == "would_propose" and entry["status"] == "closed"   # shadow (fix pair 7)
    assert entry["reasons"] == ["no tunable changed"]


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf"), 10 ** 400],
                         ids=["nan", "inf", "-inf", "huge-int"])
def test_non_finite_knob_value_is_rejected(bad):
    v = _val(dict(VAL_DOC, f=bad))
    assert not v["auto_ok"]
    assert any("finite" in r for r in v["reasons"]), v["reasons"]


@pytest.mark.parametrize("bad", [float("nan"), float("inf")])
def test_non_finite_group_member_is_rejected(bad):
    old = {"w": {"a": 0.5, "b": 0.5}}
    v = ev.validate_change(VAL_ENV, ["w.json"], {"w.json": (old, {"w": {"a": bad, "b": 0.5}})}, 0.0)
    assert not v["auto_ok"]
    assert any("a not a finite number" in r for r in v["reasons"]), v["reasons"]


@pytest.mark.parametrize("projected", [None, float("nan"), float("inf")])
def test_unknown_or_non_finite_spend_blocks_a_cost_raise(projected):
    v = _val(dict(VAL_DOC, cost=12), projected=projected)
    assert not v["auto_ok"]
    assert v["reasons"] == ["cost-bearing change with no spend projection"]
    assert _val(dict(VAL_DOC, cost=8), projected=projected)["auto_ok"]   # cutting cost needs no projection


def test_spend_needs_seven_finite_cost_rows():
    rows = [{"cost_per_episode": 1.0}] * 6
    assert ev._costs(rows) is None
    assert ev._costs(rows + [{"cost_per_episode": float("nan")}, {"cost_per_episode": None}]) is None
    assert ev._costs(rows + [{"cost_per_episode": 2.0}, {"cost_per_episode": float("inf")}]) == pytest.approx(8 / 7)


def test_spend_projection_is_none_with_a_thin_peer(monkeypatch, tmp_path):
    monkeypatch.setattr(ev, "HEALTH_PATH", tmp_path / "health.jsonl")
    (tmp_path / "health.jsonl").write_text("".join(json.dumps({"cost_per_episode": 0.5}) + "\n" for _ in range(10)))
    monkeypatch.setattr(ev, "fetch_peer_ledger", lambda url, timeout=10: [{"cost_per_episode": 0.1}] * 3)
    env = {"peer_ledger_url": "https://x/evolution/ledger.jsonl"}
    assert ev.projected_monthly_usd(env) is None
    monkeypatch.setattr(ev, "fetch_peer_ledger", lambda url, timeout=10: [{"cost_per_episode": 0.1}] * 7)
    assert ev.projected_monthly_usd(env) == pytest.approx(18.0)


def test_huge_int_on_a_cost_knob_is_rejected_not_a_crash():
    v = _val(dict(VAL_DOC, cost=10 ** 400))
    assert not v["auto_ok"] and v["reasons"] == [f"not a finite number: {10 ** 400!r}"]


# ── Evaluator evidence (fix pair 3: podcast audit #15, #16, #18, X4; feed 15, 16, 18, 19, E1) ─
# Identical block in both repos. Keep needs evidence; inconclusive reverts.

EV_MERGED = date(2026, 12, 8)
EV_AFTER = EV_MERGED + timedelta(days=1)
EV_GRADER = {"model": "grader-a", "rubric": "r1"}
_REAL_DECIDE = ev.decide   # ledger_world stubs decide; these tests run the real one


def _ev_nights(first, values, **extra):
    """One grade row per day from `first`; None = no grade that day."""
    return [dict(EV_GRADER, date=(first + timedelta(days=i)).isoformat(), overall=v, **extra)
            for i, v in enumerate(values) if v is not None]


def _hrows(first, n):
    return [{"date": (first + timedelta(days=i)).isoformat(), "failed": False, "repair_minutes": None,
             "cost_per_episode": 1.0} for i in range(n)]


EV_BASE_G = _ev_nights(EV_MERGED - timedelta(days=7), [3.8] * 7)
EV_BASE_H = _hrows(EV_MERGED - timedelta(days=7), 7)


def _verdict(grades=(), health=(), day=8, signal="both", base_g=EV_BASE_G, excluded=None, conf=(),
             base_h=EV_BASE_H):
    entry = {"id": "e", "merged_at": EV_MERGED.isoformat() + "T12:00:00Z", "signal": signal}
    return _REAL_DECIDE(entry, list(base_g) + list(grades), list(base_h) + list(health), 0.1,
                        EV_MERGED + timedelta(days=day), list(conf), excluded)


def test_kept_needs_seven_graded_nights_and_seven_health_rows():
    assert _verdict(_ev_nights(EV_AFTER, [3.8] * 7), _hrows(EV_AFTER, 7))[0] == "kept"
    assert _verdict(_ev_nights(EV_AFTER, [3.8] * 6), _hrows(EV_AFTER, 7))[0] == "continue"
    assert _verdict(_ev_nights(EV_AFTER, [3.8] * 7), _hrows(EV_AFTER, 6))[0] == "continue"
    assert _verdict(_ev_nights(EV_AFTER, [3.8] * 7), signal="grade")[0] == "kept"
    # Audit #15 probe G: a run-health change with no health rows was kept.
    assert _verdict(signal="run_health")[0] == "continue"
    assert _verdict(signal="run_health", day=10)[0] == "continue"
    verdict, reason = _verdict(signal="run_health", day=11)   # fix pair 4: past day 10, no data reverts
    assert verdict == "revert" and reason.startswith("no data:")


def test_a_short_window_waits_and_keeps_once_the_evidence_is_in():
    grades = _ev_nights(EV_AFTER, [3.8, None, 3.8, 3.8, 3.8, 3.8, 3.8, 3.8])   # the 7th night is day 8
    assert _verdict(grades, _hrows(EV_AFTER, 8), day=8)[0] == "continue"
    assert _verdict(grades, _hrows(EV_AFTER, 8), day=9)[0] == "kept"


def test_six_graded_nights_at_day_14_is_inconclusive():
    grades = _ev_nights(EV_AFTER, [3.8, None] * 6)
    assert _verdict(grades, _hrows(EV_AFTER, 14), day=14)[0] == "continue"
    verdict, reason = _verdict(grades, _hrows(EV_AFTER, 14), day=15)
    assert verdict == "inconclusive" and "6 graded nights" in reason


def test_a_regression_still_reverts_before_day_7():
    assert _verdict(_ev_nights(EV_AFTER, [3.0] * 3), _hrows(EV_AFTER, 3), day=4)[0] == "revert"


def test_a_baseline_of_four_comparable_nights_is_inconclusive():
    thin = _ev_nights(EV_MERGED - timedelta(days=7), [3.8, None, None, 3.8, None, 3.8, 3.8])
    verdict, reason = _verdict(_ev_nights(EV_AFTER, [3.8] * 7), _hrows(EV_AFTER, 7), base_g=thin)
    assert verdict == "inconclusive" and "baseline" in reason
    # A collapse with no usable baseline is never kept either (it used to be: no grade revert possible).
    assert _verdict(_ev_nights(EV_AFTER, [1.0] * 7), _hrows(EV_AFTER, 7), base_g=thin)[0] == "inconclusive"
    assert _verdict(_ev_nights(EV_AFTER, [1.0] * 7), _hrows(EV_AFTER, 7), base_g=[])[0] == "inconclusive"


def test_rows_from_another_model_or_rubric_are_not_counted():
    mixed = ([dict(r, model="grader-b") for r in EV_BASE_G[:3]]
             + [dict(r, rubric="r2") for r in EV_BASE_G[3:5]] + EV_BASE_G[5:])
    assert _verdict(_ev_nights(EV_AFTER, [3.8] * 7), _hrows(EV_AFTER, 7), base_g=mixed)[0] == "inconclusive"
    # Neither is a night graded by another grader inside the window.
    after = _ev_nights(EV_AFTER, [3.8] * 6) + _ev_nights(EV_AFTER + timedelta(days=6), [3.8], model="grader-b")
    assert _verdict(after, _hrows(EV_AFTER, 7))[0] == "continue"
    # A row without a rubric matches only rows also without one.
    legacy = [{k: v for k, v in r.items() if k != "rubric"} for r in EV_BASE_G]
    assert ev.grader_key(legacy[0]) == ("grader-a", None)
    assert _verdict(_ev_nights(EV_AFTER, [3.8] * 7), _hrows(EV_AFTER, 7), base_g=legacy)[0] == "inconclusive"
    legacy_after = [{k: v for k, v in r.items() if k != "rubric"} for r in _ev_nights(EV_AFTER, [3.8] * 7)]
    assert _verdict(legacy_after, _hrows(EV_AFTER, 7), base_g=legacy)[0] == "kept"


def test_baseline_window_reaches_past_excluded_days():
    rows = _ev_nights(EV_MERGED - timedelta(days=20), list(range(1, 21)))   # day -k holds 21 - k
    window = ev.baseline_window(rows, EV_MERGED, {EV_MERGED - timedelta(days=2)})
    assert [r["overall"] for r in window] == [13, 14, 15, 16, 17, 18, 20]
    sparse = _ev_nights(EV_MERGED - timedelta(days=14), [3.8] * 5)          # days -14 .. -10
    assert len(ev.baseline_window(sparse, EV_MERGED, set(), 7, 5)) == 5
    too_old = _ev_nights(EV_MERGED - timedelta(days=ev.BASELINE_LOOKBACK_DAYS + 1), [3.8])
    assert ev.baseline_window(too_old, EV_MERGED, set(), 7, 5) == []


def test_probe2_collapse_after_a_back_to_back_change_reverts():
    # Feed audit E1: merged the day the previous change closed, so its window covers
    # this baseline. The baseline now reaches past it, and the collapse reverts.
    excluded = {EV_MERGED - timedelta(days=i) for i in range(0, 9)}
    older = _ev_nights(EV_MERGED - timedelta(days=16), [3.8] * 7)
    collapse = _ev_nights(EV_AFTER, [1.3] * 7)
    assert _verdict(collapse, _hrows(EV_AFTER, 7), base_g=older + EV_BASE_G, excluded=excluded)[0] == "revert"
    # Nothing comparable within the lookback: inconclusive, never kept.
    assert _verdict(collapse, _hrows(EV_AFTER, 7), excluded=excluded)[0] == "inconclusive"


def _inconclusive_change(world, monkeypatch, mode):
    world["env"]["mode"] = mode
    ev.append_entry({"id": "chg", "mode": mode, "knob": "runtime.k", "old": 1, "new": 2, "direction": 1,
                     "signal": "both", "status": "measuring", "outcome": "would_merge" if mode == "shadow" else None,
                     "pr": 0, "merged_at": EV_MERGED.isoformat() + "T12:00:00Z", "merge_sha": "m0"},
                    ev.LEDGER_PATH)
    grades = EV_BASE_G + _ev_nights(EV_AFTER, [3.8, None] * 6)   # 6 graded nights by day 14
    monkeypatch.setattr(ev, "load_grades", lambda env: grades)
    monkeypatch.setattr(ev, "decide", _REAL_DECIDE)
    ev.HEALTH_PATH.write_text("".join(json.dumps(r) + "\n" for r in EV_BASE_H + _hrows(EV_AFTER, 13)))
    return EV_MERGED + timedelta(days=15)   # decided the day after day 14 (fix pair 4)


def test_live_inconclusive_opens_the_revert_and_blocks_the_retry(ledger_world, monkeypatch):
    world = ledger_world
    today = _inconclusive_change(world, monkeypatch, "live")
    hub = _hub(world, monkeypatch)
    row = ev.evaluate(today=today)[0]
    assert (row["status"], row["outcome"], row["revert_pr"]) == ("closed", "reverted", 1)
    assert row["reason"].startswith("inconclusive:")
    assert row["blocked_until"] == (today + timedelta(days=14)).isoformat()
    assert ("revert", "--no-edit", "m0") in world["git"]
    assert "auto-tune-revert" in hub.prs[1]["labels"] and "inconclusive:" in hub.prs[1]["body"]


def test_live_inconclusive_whose_revert_fails_keeps_the_lock(ledger_world, monkeypatch):
    world = ledger_world
    today = _inconclusive_change(world, monkeypatch, "live")
    _hub(world, monkeypatch)

    def git(*args):
        world["git"].append(args)
        if args[0] == "revert":
            raise ev.GitError("CONFLICT")
        return ""
    monkeypatch.setattr(ev, "git", git)
    row = ev.evaluate(today=today)[0]
    assert row["status"] == "stuck" and "inconclusive:" in row["reason"]
    assert ev.lock_holder(ev.read_ledger(ev.LEDGER_PATH), [], "run_health")["id"] == "chg"


def test_shadow_inconclusive_is_would_revert(ledger_world, monkeypatch):
    today = _inconclusive_change(ledger_world, monkeypatch, "shadow")
    row = ev.evaluate(today=today)[0]
    assert (row["status"], row["outcome"]) == ("closed", "would_revert")
    assert row["reason"].startswith("inconclusive:")
    assert row["blocked_until"] == (today + timedelta(days=14)).isoformat()
    assert not [c for c in ledger_world["git"] if c[0] == "revert"]


def test_one_bad_grade_line_drops_only_that_line(monkeypatch):
    # Feed audit 19: one bad line used to drop every grade; the peer ledger still fails closed.
    import io
    body = b'{"date": "2026-12-01", "overall": 3.8}\nnot json\n{"date": "2026-12-02", "overall": 3.9}\n'
    monkeypatch.setattr(ev.urllib.request, "urlopen", lambda url, timeout, context: io.BytesIO(body))
    assert [r["date"] for r in ev.load_grades({"grades_source": "https://x/grades.jsonl"})] == \
        ["2026-12-01", "2026-12-02"]
    assert ev.fetch_peer_ledger("https://x/ledger.jsonl") is None


def test_other_changes_windows_run_to_their_decision_or_day_14():
    entries = [{"id": "a", "merged_at": "2026-11-01T12:00:00Z", "decided_at": "2026-11-12T17:00:00Z"},
               {"id": "b", "merged_at": "2026-11-20T12:00:00Z"}, {"id": "me", "merged_at": "2026-12-08"}]
    out = ev._excluded_days(entries, "me", 7)
    assert date(2026, 11, 12) in out and date(2026, 11, 13) not in out
    assert date(2026, 12, 4) in out and date(2026, 12, 5) not in out and date(2026, 12, 8) not in out


def test_a_thin_health_baseline_is_inconclusive_not_kept():
    # Review I1: with no health baseline the cost and repair checks were off, so a doubled
    # cost per episode was kept.
    doubled = [dict(r, cost_per_episode=2.0) for r in _hrows(EV_AFTER, 7)]
    every = {EV_MERGED - timedelta(days=i) for i in range(0, ev.BASELINE_LOOKBACK_DAYS + 1)}
    assert _verdict(health=doubled, signal="run_health", excluded=every)[0] == "inconclusive"
    verdict, reason = _verdict(_ev_nights(EV_AFTER, [3.8] * 7), doubled, base_h=[])
    assert verdict == "inconclusive" and "health" in reason
    four = EV_BASE_H[:4]
    assert _verdict(health=_hrows(EV_AFTER, 7), signal="run_health", base_h=four)[0] == "inconclusive"
    assert _verdict(health=doubled, signal="run_health", base_h=EV_BASE_H[:5])[0] == "revert"


def test_live_change_judged_in_shadow_mode_stays_stuck(ledger_world, monkeypatch):
    # Review I2: unsetting EVOLUTION_MODE mid-window closed a live change as would_revert,
    # releasing the lock with the change still on main.
    today = _inconclusive_change(ledger_world, monkeypatch, "live")
    ledger_world["env"]["mode"] = "shadow"
    row = ev.evaluate(today=today)[0]
    assert (row["status"], row["outcome"]) == ("stuck", "proposal")
    assert "inconclusive:" in row["reason"] and "mode is shadow" in row["reason"]
    assert ev.lock_holder(ev.read_ledger(ev.LEDGER_PATH), [], "run_health")["id"] == "chg"
    assert not [c for c in ledger_world["git"] if c[0] == "revert"]


# ── Run-health data (fix pair 4: podcast audit #16, #19, #20, #21; feed 16, 19, 20, 21, 23) ─
# Identical block in both repos. A missing night is a failed night, a lost night is
# backfilled, a repaired night counts, an API failure never hides a change, and the
# shadow report starts at the producer's marker.

def _runs(*specs):
    """Fake Actions runs: (conclusion, created HH:MM, updated HH:MM) on 2026-12-07."""
    return {"workflow_runs": [{"conclusion": c, "created_at": f"2026-12-07T{a}:00Z",
                               "updated_at": f"2026-12-07T{b}:00Z"} for c, a, b in specs]}


def test_zero_runs_is_a_failed_night_and_a_clean_night_repairs_0(monkeypatch):
    day = date(2026, 12, 7)
    monkeypatch.setattr(ev, "gh", lambda *a, **k: {"workflow_runs": []})
    assert ev.collect_health("o/r", day, "w.yml")["failed"] is True
    monkeypatch.setattr(ev, "gh", lambda *a, **k: _runs(("cancelled", "01:05", "01:06")))
    assert ev.collect_health("o/r", day, "w.yml")["failed"] is True
    monkeypatch.setattr(ev, "gh", lambda *a, **k: _runs(("success", "01:05", "01:40")))
    row = ev.collect_health("o/r", day, "w.yml")
    assert (row["failed"], row["repair_minutes"]) == (False, 0.0)
    monkeypatch.setattr(ev, "gh", lambda *a, **k: _runs(("failure", "01:05", "01:30"), ("success", "02:05", "02:40")))
    row = ev.collect_health("o/r", day, "w.yml")
    assert (row["failed"], row["repair_minutes"]) == (False, 95.0)


def test_a_gap_day_counts_as_failed():
    after = [r for r in _hrows(EV_AFTER, 7) if r["date"] != (EV_AFTER + timedelta(days=3)).isoformat()]
    verdict, reason = _verdict(health=after, signal="run_health")
    assert verdict == "revert" and (EV_AFTER + timedelta(days=3)).isoformat() in reason
    # Nights after the newest health row are not collected yet: wait, don't fail them.
    assert _verdict(health=_hrows(EV_AFTER, 5), signal="run_health")[0] == "continue"


def test_the_window_ends_yesterday():
    # Today's night is not in yet: day 7 sees six nights, day 8 decides on seven.
    assert _verdict(_ev_nights(EV_AFTER, [3.8] * 7), _hrows(EV_AFTER, 7), day=7)[0] == "continue"
    assert _verdict(_ev_nights(EV_AFTER, [3.8] * 7), _hrows(EV_AFTER, 7), day=8)[0] == "kept"
    late = _hrows(EV_AFTER, 6) + [dict(_hrows(EV_AFTER, 7)[6], failed=True)]   # night 7 is today
    assert _verdict(health=late, signal="run_health", day=7)[0] == "continue"
    assert _verdict(health=late, signal="run_health", day=8)[0] == "revert"


def test_a_regression_after_an_early_close_still_reverts_when_evaluate_runs_late():
    # Review M3: the window closed on day 7 with full evidence; nights 8-10 collapsed.
    grades = _ev_nights(EV_AFTER, [3.8] * 7 + [1.0] * 3)
    assert _verdict(grades, _hrows(EV_AFTER, 10), day=11)[0] == "revert"


def test_repaired_nights_trip_the_check_against_a_zero_baseline():
    clean = [dict(r, repair_minutes=0.0) for r in EV_BASE_H]
    after = [dict(r, repair_minutes=0.0) for r in _hrows(EV_AFTER, 7)]

    def repaired(n, minutes=70.0):
        return [dict(r, repair_minutes=minutes) for r in after[:n]] + after[n:]
    # One flaky night is not a regression (review-fix4 M1: it cut false would_reverts).
    assert ev.health_regressed(clean, repaired(1)) is None
    # The change makes the first rung fail and a later rung repair it: two nights trip it.
    assert ev.MIN_REPAIRED_NIGHTS == 2
    assert "repair" in ev.health_regressed(clean, repaired(2))
    assert _verdict(health=repaired(7), signal="run_health", base_h=clean)[0] == "revert"
    # Not above the baseline's repaired share: no revert, however slow.
    base = [dict(r, repair_minutes=70.0) for r in EV_BASE_H[:2]] + clean[2:]
    assert ev.health_regressed(base, repaired(2, 200.0)) is None
    # Repair time compares against max(baseline median, 30 min).
    assert ev.health_regressed(clean, repaired(3, 50.0)) is None
    assert ev.REPAIR_FLOOR_MINUTES == 30


def test_a_failure_after_the_nights_success_is_not_a_repair(monkeypatch):
    # Review-fix4 I1: rung 1 ships, rung 3's review fails, the backstop succeeds.
    monkeypatch.setattr(ev, "gh", lambda *a, **k: _runs(("success", "08:05", "08:40"), ("success", "09:05", "09:06"),
                                                         ("failure", "10:05", "10:30"), ("success", "19:00", "19:20")))
    row = ev.collect_health("o/r", date(2026, 12, 7), "w.yml")
    assert (row["failed"], row["repair_minutes"]) == (False, 0.0)


def test_a_failed_fetch_never_reverts_as_no_data(ledger_world, monkeypatch):
    # Review-fix4 I2: a grades blip on day 11 must not read as "no grades exist".
    monkeypatch.setattr(ev, "decide", _REAL_DECIDE)
    monkeypatch.setattr(ev, "load_grades", lambda env: None)
    ev.append_entry(_h4_entry("chg", LEDGER_DAY - timedelta(days=11), "grade"), ev.LEDGER_PATH)
    errors = []
    assert ev.evaluate(today=LEDGER_DAY, errors=errors) == []
    assert ev.current_entries(ev.read_ledger(ev.LEDGER_PATH))[0]["status"] == "measuring"
    assert any("grades" in e for e in errors)
    # A health blip likewise leaves a run-health change measuring.
    def boom(*a, **k):
        raise ev.GhError(502, "bad gateway")
    monkeypatch.setattr(ev, "collect_health", boom)
    monkeypatch.setattr(ev, "load_grades", lambda env: [])
    ev.LEDGER_PATH.write_text("")
    ev.HEALTH_PATH.write_text("")
    ev.append_entry(_h4_entry("h", LEDGER_DAY - timedelta(days=11), "run_health"), ev.LEDGER_PATH)
    assert ev.evaluate(today=LEDGER_DAY + timedelta(days=1), errors=[]) == []


def test_bools_are_not_numbers():
    yes = [dict(r, cost_per_episode=True, repair_minutes=True) for r in _hrows(EV_AFTER, 7)]
    base = [dict(r, cost_per_episode=0.5, repair_minutes=0.0) for r in EV_BASE_H]
    assert ev.health_regressed(base, yes) is None
    assert ev._aggregate([{"date": "2026-12-01", "overall": True}], yes)["grade_n"] == 0
    assert ev._aggregate([], yes)["cost_mean"] is None
    assert ev.grade_regressed(EV_BASE_G, _ev_nights(EV_AFTER, [False] * 3), 0.1) is None


def test_evaluate_backfills_every_missed_night(ledger_world, monkeypatch):
    today = LEDGER_DAY
    asked = []
    monkeypatch.setattr(ev, "collect_health", lambda repo, day, wf: asked.append(day) or {
        "date": day.isoformat(), "failed": False, "repair_minutes": 0.0, "cost_per_episode": 1.0})
    ev.HEALTH_PATH.write_text(json.dumps({"date": (today - timedelta(days=4)).isoformat(), "failed": False}) + "\n")
    ev.evaluate(today=today)
    assert asked == [today - timedelta(days=n) for n in (3, 2, 1)]
    assert [r["date"][-2:] for r in ev.read_ledger(ev.HEALTH_PATH)] == ["04", "05", "06", "07"]
    asked.clear()
    ev.evaluate(today=today)   # nothing missing: nothing asked
    assert asked == []
    ev.HEALTH_PATH.write_text(json.dumps({"date": "2026-10-01", "failed": False}) + "\n")
    ev.evaluate(today=today)
    assert len(asked) == ev.BACKFILL_DAYS and asked[-1] == today - timedelta(days=1)


def _h4_entry(id_, merged, signal, mode="shadow"):
    return {"id": id_, "mode": mode, "knob": f"runtime.{id_}", "old": 1, "new": 2, "direction": 1,
            "signal": signal, "status": "measuring", "outcome": "would_merge", "pr": 0,
            "merged_at": merged.isoformat() + "T12:00:00Z", "merge_sha": "m0"}


def test_an_api_failure_judges_what_it_can_then_goes_red(ledger_world, monkeypatch):
    today = LEDGER_DAY
    def boom(*a, **k):
        raise ev.GhError(502, "bad gateway")
    monkeypatch.setattr(ev, "collect_health", boom)
    monkeypatch.setattr(ev, "decide", _REAL_DECIDE)
    old = today - timedelta(days=11)
    ev.HEALTH_PATH.write_text("".join(json.dumps(r) + "\n" for r in _hrows(old - timedelta(days=7), 7)))
    ev.append_entry(_h4_entry("nodata", old, "run_health"), ev.LEDGER_PATH)
    ev.append_entry(_h4_entry("nogrades", old, "grade"), ev.LEDGER_PATH)
    errors = []
    rows = {r["id"]: r for r in ev.evaluate(today=today, errors=errors)}
    # The grade change is judged; the health change waits, since its input failed today (I2).
    assert rows["nogrades"]["outcome"] == "would_revert" and "no data:" in rows["nogrades"]["reason"]
    assert "nodata" not in rows and any("health" in e for e in errors)
    # Day 10 is not yet past: no-data waits.
    assert _verdict(signal="run_health", day=10)[0] == "continue"


def test_main_evaluate_exits_red_after_writing_the_ledger(ledger_world, monkeypatch, capsys):
    monkeypatch.setattr(ev, "load_grades", lambda env: None)   # the grades source could not be read
    ev.append_entry(_h4_entry("chg", LEDGER_DAY - timedelta(days=2), "grade"), ev.LEDGER_PATH)
    monkeypatch.setattr(ev, "evaluate", lambda today=None, errors=None, _real=ev.evaluate:
                        _real(today=LEDGER_DAY, errors=errors))
    assert ev.main(["evaluate"]) == 1
    out = capsys.readouterr().out
    assert "::error::" in out and "grades" in out
    assert ev.read_ledger(ev.HEALTH_PATH)   # the night was still recorded


def test_reconcile_failure_does_not_stop_the_judging(ledger_world, monkeypatch):
    ledger_world["env"]["mode"] = "live"
    def boom(*a, **k):
        raise ev.GhError(500, "down")
    monkeypatch.setattr(ev, "gh", boom)
    errors = []
    ev.evaluate(today=LEDGER_DAY, errors=errors)
    assert any("reconcile" in e for e in errors)


def test_a_confounder_failure_never_keeps(ledger_world, monkeypatch):
    def boom(*a, **k):
        raise ev.GhError(502, "bad gateway")
    monkeypatch.setattr(ev, "collect_confounders", boom)
    monkeypatch.setattr(ev, "decide", lambda *a, **k: ("kept", "no regression"))
    ev.append_entry(_h4_entry("chg", LEDGER_DAY - timedelta(days=9), "run_health"), ev.LEDGER_PATH)
    errors = []
    assert ev.evaluate(today=LEDGER_DAY, errors=errors) == []
    assert ev.current_entries(ev.read_ledger(ev.LEDGER_PATH))[0]["status"] == "measuring" and errors


def test_shadow_start_bounds_the_summary(ledger_world):
    before = dict(_h4_entry("old", LEDGER_DAY - timedelta(days=9), "both"), status="closed",
                  outcome="would_revert", decided_at=(LEDGER_DAY - timedelta(days=3)).isoformat() + "T17:00:00Z")
    after = dict(_h4_entry("new", LEDGER_DAY - timedelta(days=1), "both"), status="closed",
                 outcome="kept", decided_at=(LEDGER_DAY - timedelta(days=1)).isoformat() + "T17:00:00Z")
    ev.append_entry(before, ev.LEDGER_PATH)
    first = ev.start_shadow(today=LEDGER_DAY - timedelta(days=2))
    assert ev.start_shadow(today=LEDGER_DAY - timedelta(days=2)) == first   # idempotent per day
    assert sum(r.get("event") == "shadow_start" for r in ev.read_ledger(ev.LEDGER_PATH)) == 1
    ev.append_entry(after, ev.LEDGER_PATH)
    text = ev.summary(days=7, today=LEDGER_DAY)
    assert "runtime.new" in text and "runtime.old" not in text
    assert "1 kept" in text and "would_revert" not in text
    assert (LEDGER_DAY - timedelta(days=2)).isoformat() in text
    # The marker never holds the lock, here or as a peer row.
    rows = ev.read_ledger(ev.LEDGER_PATH)
    assert ev.lock_holder(rows, rows, "both") is None
    assert ev.main(["start-shadow"]) == 0


# ── Lock across the CI wait (fix pair 5: podcast audit #12, #13; feed 12, 13, E2) ─
# Identical block in both repos. Live propose only reserves (a `merging` row that holds
# the lock); the workflow pushes it; `merge-reserved` opens the PR, waits for CI,
# re-reads both ledgers and merges.

def _grade_change(monkeypatch):
    monkeypatch.setattr(ev, "validate_change", lambda *a: dict(LEDGER_VERDICT, signal="grade"))


def test_live_propose_reserves_before_any_pr_or_ci(ledger_world, monkeypatch):
    hub = _hub(ledger_world, monkeypatch)
    calls = []
    monkeypatch.setattr(ev, "gh", lambda m, p, b=None: calls.append(p) or hub(m, p, b))
    reserved = ev.propose("auto-tune/a", "h", "m", today=LEDGER_DAY)
    assert (reserved["status"], reserved["pr"]) == ("merging", None)
    assert ev.lock_holder(ev.read_ledger(ev.LEDGER_PATH), [], "run_health")["id"] == reserved["id"]
    assert not hub.prs and not [p for p in calls if "check-runs" in p or "dispatches" in p]
    seen = []
    real_wait = ev.wait_for_check
    monkeypatch.setattr(ev, "wait_for_check", lambda repo, sha, **k: seen.append(
        ev.current_entries(ev.read_ledger(ev.LEDGER_PATH))[-1]["status"]) or real_wait(repo, sha, **k))
    merged = ev.merge_reserved()
    assert seen == ["merging"]   # the row the workflow pushed was holding while CI ran
    assert (merged["id"], merged["status"], merged["pr"], merged["merge_sha"]) == (reserved["id"], "measuring", 1, "m1")
    assert ev.merge_reserved() is None   # nothing left reserved


@pytest.mark.parametrize("peer_at_merge", ['{"id": "p", "status": "merging", "signal": "grade"}\n',
                                           "not json\n", None])
def test_peer_lock_taken_during_ci_refuses_the_merge(ledger_world, monkeypatch, peer_at_merge):
    # Review-fix5 I1: raw.githubusercontent.com ignores a query string in its cache key, so
    # the pre-merge read goes through the contents API (no CDN); any failure refuses.
    hub = _hub(ledger_world, monkeypatch)
    _grade_change(monkeypatch)
    raw = []
    monkeypatch.setattr(ev, "fetch_peer_ledger", lambda url, timeout=10: raw.append(url) or [])
    calls = []
    def gh(method, path, body=None):
        calls.append(path)
        if path.startswith("repos/o/p/contents/") and peer_at_merge is None:
            raise ev.GhError(502, "bad gateway")
        return hub(method, path, body)
    monkeypatch.setattr(ev, "gh", gh)
    assert ev.propose("auto-tune/a", "h", "m", today=LEDGER_DAY)["status"] == "merging"
    hub.peer_ledger = peer_at_merge or ""
    row = ev.merge_reserved()
    assert (row["status"], row["outcome"], row["pr"]) == ("closed", "proposal", 1)
    assert row["reason"].startswith("lock taken during CI")
    assert not hub.prs[1]["merged_at"] and hub.prs[1]["state"] == "closed"
    assert "repos/o/p/contents/evolution/ledger.jsonl?ref=main" in calls and len(raw) == 1
    assert ev.lock_holder(ev.read_ledger(ev.LEDGER_PATH), [], "grade") is None


def test_a_peer_pr_opened_during_ci_refuses_the_merge(ledger_world, monkeypatch):
    # Review-fix5 I1: the uncached pulls API is re-read too; our own open PR does not count.
    hub = _hub(ledger_world, monkeypatch)
    opened = []
    def gh(method, path, body=None):
        if path.startswith("repos/o/p/pulls?state=open"):
            return [{"number": 9, "labels": [{"name": "auto-tune"}]}] if opened else []
        if path.startswith("repos/o/r/pulls?state=open"):
            return [{"number": n, "labels": [{"name": "auto-tune"}]} for n in hub.prs
                    if hub.prs[n].get("state") != "closed"]
        if method == "POST" and path == "repos/o/r/pulls" and not hub.prs:   # the peer opens one meanwhile
            opened.append(1)
        return hub(method, path, body)
    monkeypatch.setattr(ev, "gh", gh)
    ev.propose("auto-tune/a", "h", "m", today=LEDGER_DAY)
    row = ev.merge_reserved()
    assert row["reason"] == "lock taken during CI: lock held: open auto-tune PR in o/p"
    assert not hub.prs[1]["merged_at"]
    opened.clear()   # only our own PR is open: it merges
    ev.propose("auto-tune/b", "h", "m", today=LEDGER_DAY)
    assert ev.merge_reserved()["status"] == "measuring"


def test_a_knob_with_unmerged_history_still_merges(ledger_world, monkeypatch):
    # Review-fix5 I2: a skipped row has merged_at None; the PR body must still build.
    hub = _hub(ledger_world, monkeypatch)
    ev.append_entry({"id": "old", "knob": "runtime.k", "old": 1, "new": 2, "status": "closed",
                     "outcome": "skipped", "merged_at": None}, ev.LEDGER_PATH)
    ev.propose("auto-tune/a", "h", "m", today=LEDGER_DAY)
    assert ev.merge_reserved()["status"] == "measuring"
    assert "runtime.k" in hub.prs[1]["body"]


def test_any_exception_after_the_reservation_closes_it_and_stays_loud(ledger_world, monkeypatch):
    # Review-fix5 I2: a bug (not only an I/O error) settles the row, then re-raises (red run).
    hub = _hub(ledger_world, monkeypatch)
    ev.propose("auto-tune/a", "h", "m", today=LEDGER_DAY)
    def bug(*a, **k):
        raise TypeError("'NoneType' object is not subscriptable")
    monkeypatch.setattr(ev, "wait_for_check", bug)
    with pytest.raises(TypeError):
        ev.merge_reserved()
    row = ev.current_entries(ev.read_ledger(ev.LEDGER_PATH))[-1]
    assert (row["status"], row["outcome"], row["pr"]) == ("closed", "proposal", 1) and "TypeError" in row["reason"]
    assert hub.prs[1]["state"] == "closed"


def test_own_ledger_on_main_taken_during_ci_refuses_the_merge(ledger_world, monkeypatch):
    hub = _hub(ledger_world, monkeypatch)
    def git(*args):
        ledger_world["git"].append(args)
        return json.dumps({"id": "other", "status": "measuring"}) + "\n" if args[0] == "show" else ""
    monkeypatch.setattr(ev, "git", git)
    ev.propose("auto-tune/a", "h", "m", today=LEDGER_DAY)
    row = ev.merge_reserved()
    assert row["reason"].startswith("lock taken during CI") and "other" in row["reason"]
    assert ("fetch", "--quiet", "origin", "main") in ledger_world["git"] and not hub.prs[1]["merged_at"]


def test_an_api_error_after_the_reservation_closes_it(ledger_world, monkeypatch):
    hub = _hub(ledger_world, monkeypatch)
    ev.propose("auto-tune/a", "h", "m", today=LEDGER_DAY)
    def boom(*a, **k):
        raise ev.GhError(502, "bad gateway")
    monkeypatch.setattr(ev, "wait_for_check", boom)
    row = ev.merge_reserved()
    assert (row["status"], row["outcome"], row["pr"]) == ("closed", "proposal", 1) and "502" in row["reason"]
    assert hub.prs[1]["state"] == "closed"


def _pr_gh(peer):
    def gh(method, path, body=None):
        if path.startswith("repos/o/p/pulls?state=open"):
            return peer()
        return [] if "pulls?" in path else {}
    return gh


@pytest.mark.parametrize("mode", ["shadow", "live"])
def test_an_open_auto_tune_pr_in_the_peer_repo_skips(ledger_world, monkeypatch, mode):
    ledger_world["env"]["mode"] = mode
    monkeypatch.setattr(ev, "gh", _pr_gh(lambda: [{"number": 4, "labels": [{"name": "auto-tune"}]}]))
    entry = ev.propose("auto-tune/a", "h", "m", today=LEDGER_DAY)
    assert (entry["outcome"], entry["reason"]) == ("skipped" if mode == "live" else "would_skip",
                                                   "lock held: open auto-tune PR in o/p")


@pytest.mark.parametrize("mode", ["shadow", "live"])
def test_a_failed_pr_query_skips(ledger_world, monkeypatch, mode):
    ledger_world["env"]["mode"] = mode
    def down():
        raise ev.GhError(502, "bad gateway")
    monkeypatch.setattr(ev, "gh", _pr_gh(down))
    entry = ev.propose("auto-tune/a", "h", "m", today=LEDGER_DAY)
    assert entry["outcome"] == ("skipped" if mode == "live" else "would_skip") and "o/p" in entry["reason"]


def test_a_reservation_left_by_a_crash_holds_and_goes_red(ledger_world, monkeypatch, capsys):
    hub = _hub(ledger_world, monkeypatch)
    reserved = ev.propose("auto-tune/a", "h", "m", today=LEDGER_DAY)
    ev.open_pr("o/r", "auto-tune/a", "t", "b", "auto-tune")   # the run died with its PR open
    monkeypatch.setattr(ev, "evaluate", lambda today=None, errors=None, _real=ev.evaluate:
                        _real(today=LEDGER_DAY, errors=errors))
    assert ev.main(["evaluate"]) == 0   # fresh: its run may still be waiting on CI
    old = (ev.datetime.now(ev.timezone.utc) - timedelta(hours=3)).isoformat()
    ev.append_entry(dict(reserved, proposed_at=old), ev.LEDGER_PATH)
    assert ev.main(["evaluate"]) == 1
    assert f"::error::evolution change {reserved['id']} is stuck" in capsys.readouterr().out
    assert ev.merge_reserved() is None   # a stale reservation is never resumed
    assert ev.lock_holder(ev.read_ledger(ev.LEDGER_PATH), [], "run_health")["id"] == reserved["id"]
    assert hub.prs[1].get("state") != "closed"   # an open PR is the producer's to close


def test_reconcile_releases_a_reservation_whose_pr_never_opened(ledger_world, monkeypatch):
    # Review-fix5 Q3: evaluate shares the merge's concurrency group, so its run is over. With
    # no PR for the branch the change never reached main: close the row, delete the branch.
    hub = _hub(ledger_world, monkeypatch)
    calls = []
    monkeypatch.setattr(ev, "gh", lambda m, p, b=None: calls.append((m, p)) or hub(m, p, b))
    reserved = ev.propose("auto-tune/a", "h", "m", today=LEDGER_DAY)
    assert ev.reconcile(ledger_world["env"], LEDGER_DAY) == []   # under an hour old: left alone
    old = (ev.datetime.now(ev.timezone.utc) - timedelta(minutes=90)).isoformat()
    ev.append_entry(dict(reserved, proposed_at=old), ev.LEDGER_PATH)
    rows = ev.reconcile(ledger_world["env"], LEDGER_DAY)
    assert [(r["id"], r["status"], r["outcome"]) for r in rows] == [(reserved["id"], "closed", "proposal")]
    assert ("DELETE", "repos/o/r/git/refs/heads/auto-tune/a") in calls
    assert ev.lock_holder(ev.read_ledger(ev.LEDGER_PATH), [], "run_health") is None
    # A failed PR query keeps it holding.
    ev.append_entry(dict(reserved, id="r2", proposed_at=old, status="merging"), ev.LEDGER_PATH)
    def down(m, p, b=None):
        if "head=" in p:
            raise ev.GhError(502, "bad gateway")
        return hub(m, p, b)
    monkeypatch.setattr(ev, "gh", down)
    with pytest.raises(ev.GhError):
        ev.reconcile(ledger_world["env"], LEDGER_DAY)
    assert ev.lock_holder(ev.read_ledger(ev.LEDGER_PATH), [], "run_health")["id"] == "r2"


@pytest.mark.parametrize("merged", [True, False])
def test_reconcile_settles_a_reservation_from_its_pr(ledger_world, monkeypatch, merged):
    hub = _hub(ledger_world, monkeypatch)
    reserved = ev.propose("auto-tune/a", "h", "m", today=LEDGER_DAY)
    def died(*a, **k):
        raise KeyboardInterrupt   # the runner cancelled mid-wait: nothing settles the row
    monkeypatch.setattr(ev, "wait_for_check", died)
    with pytest.raises(KeyboardInterrupt):
        ev.merge_reserved()
    assert ev.current_entries(ev.read_ledger(ev.LEDGER_PATH))[-1]["status"] == "merging"
    if merged:
        hub.prs[1].update(merged_at="2026-12-08T12:30:00Z", merge_commit_sha="m1")
    else:
        hub.prs[1]["state"] = "closed"
    rows = ev.reconcile(ledger_world["env"], LEDGER_DAY)
    assert [(r["id"], r["status"], r["pr"]) for r in rows] == [
        (reserved["id"], "measuring" if merged else "closed", 1)]
    if merged:
        assert rows[0]["merge_sha"] == "m1" and rows[0]["merged_at"] == "2026-12-08T12:30:00Z"
    assert ev.reconcile(ledger_world["env"], LEDGER_DAY) == []   # settled once


def test_peer_windows_are_excluded_from_the_baseline(ledger_world, monkeypatch):
    seen = []
    monkeypatch.setattr(ev, "decide", lambda entry, g, h, sd, today, conf, excluded, days:
                        seen.append(excluded) or ("continue", ""))
    peer = [{"id": "chg", "status": "closed", "merged_at": "2026-11-15T12:00:00Z",
             "decided_at": "2026-11-16T17:00:00Z"},   # a peer id equal to ours is still the peer's
            {"id": "x", "status": "closed", "merged_at": "2026-11-20T12:00:00Z",
             "decided_at": "2026-11-23T17:00:00Z"},
            {"id": "y", "status": "measuring", "merged_at": "2026-11-28T12:00:00Z"}]
    monkeypatch.setattr(ev, "fetch_peer_ledger", lambda url, timeout=10: peer)
    ev.append_entry(_h4_entry("chg", LEDGER_DAY - timedelta(days=3), "both"), ev.LEDGER_PATH)
    ev.evaluate(today=LEDGER_DAY)
    assert {date(2026, 11, 15), date(2026, 11, 20), date(2026, 11, 23), date(2026, 11, 28),
            date(2026, 12, 12)} <= seen[0]
    assert date(2026, 11, 24) not in seen[0] and date(2026, 12, 13) not in seen[0]


def test_an_unreadable_peer_ledger_waits_then_is_inconclusive(ledger_world, monkeypatch):
    monkeypatch.setattr(ev, "fetch_peer_ledger", lambda url, timeout=10: None)
    ev.append_entry(_h4_entry("chg", LEDGER_DAY - timedelta(days=9), "run_health"), ev.LEDGER_PATH)
    for verdict in (("kept", "no regression"), ("revert", "health regressed")):
        monkeypatch.setattr(ev, "decide", lambda *a, _v=verdict, **k: _v)
        errors = []
        assert ev.evaluate(today=LEDGER_DAY, errors=errors) == []   # no baseline: no verdict
        assert any("peer ledger" in e for e in errors)
    # Past the day-14 cap it is inconclusive, which reverts.
    row = ev.evaluate(today=LEDGER_DAY + timedelta(days=6), errors=[])[0]
    assert row["outcome"] == "would_revert" and row["reason"].startswith("inconclusive:")
    assert "peer ledger" in row["reason"] and "health regressed" in row["reason"]


def test_an_unreadable_peer_ledger_only_warns_when_nothing_is_measured(ledger_world, monkeypatch, capsys):
    monkeypatch.setattr(ev, "fetch_peer_ledger", lambda url, timeout=10: None)
    errors = []
    ev.evaluate(today=LEDGER_DAY, errors=errors)
    assert errors == [] and "::warning::" in capsys.readouterr().out


# ── Envelope guardrails and spend (fix pair 6: podcast audit #28; feed audit 6, 7, 25, 28) ─
# Identical block in both repos: synthetic envelopes, so the shared pair check, the
# unlogged allowance and the shadow branch handling are pinned wherever the module ships.

PAIR_ENV = {
    "spend_cap_usd": 35.0, "forbidden_paths": [], "groups": {},
    "knobs": {n: {"file": "l.json", "path": [n], "type": "int", "min": 0, "max": 50, "max_step": 3,
                  "baseline": b, "drift_budget": 6, "signal": "both"}
              for n, b in (("lo", 20), ("hi", 25), ("scrub", 13), ("min", 25))},
    "pairs": [{"low": "lo", "high": "hi"}, {"low": "scrub", "high": "min", "strict": True}],
}
PAIR_DOC = {"lo": 23, "hi": 25, "scrub": 13, "min": 22}


def _pair(**new):
    return ev.validate_change(PAIR_ENV, ["l.json"], {"l.json": (PAIR_DOC, dict(PAIR_DOC, **new))}, 0.0)


def test_a_step_that_crosses_its_pair_is_a_proposal():
    assert _pair(lo=25)["auto_ok"]   # equal is fine when the pair is not strict
    v = _pair(lo=26)
    assert not v["auto_ok"] and v["reasons"] == ["pair: lo 26 must be <= hi 25"]
    assert not _pair(hi=22)["auto_ok"]   # the high side moving down crosses too
    assert _pair(hi=28)["auto_ok"] and _pair(lo=20)["auto_ok"]   # floors still move both ways


def test_a_strict_pair_rejects_equal_values():
    assert _pair(scrub=16)["auto_ok"]
    old = dict(PAIR_DOC, scrub=19)
    v = ev.validate_change(PAIR_ENV, ["l.json"], {"l.json": (old, dict(old, min=19))}, 0.0)
    assert not v["auto_ok"] and v["reasons"] == ["pair: scrub 19 must be < min 19"]


def test_a_pair_whose_partner_is_missing_fails_closed():
    old = {k: v for k, v in PAIR_DOC.items() if k != "hi"}
    v = ev.validate_change(PAIR_ENV, ["l.json"], {"l.json": (old, dict(old, lo=24))}, 0.0)
    assert not v["auto_ok"] and v["reasons"] == ["pair: hi unreadable beside lo"]


def test_pairs_are_inert_when_absent():
    env = {k: v for k, v in PAIR_ENV.items() if k != "pairs"}
    v = ev.validate_change(env, ["l.json"], {"l.json": (PAIR_DOC, dict(PAIR_DOC, lo=26))}, 0.0)
    assert v["auto_ok"], v["reasons"]


def test_envelope_loads_pairs_and_the_unlogged_allowance(tmp_path):
    (tmp_path / "t.yaml").write_text("unlogged_usd_month: 1.5\npairs:\n  - {low: a, high: b}\n")
    env = ev.load_envelope(tmp_path / "t.yaml")
    assert env["unlogged_usd_month"] == 1.5 and env["pairs"] == [{"low": "a", "high": "b"}]
    (tmp_path / "t.yaml").write_text("mode: shadow\n")
    env = ev.load_envelope(tmp_path / "t.yaml")
    assert env["unlogged_usd_month"] == 0.0 and env["pairs"] == []


def test_the_projection_adds_the_unlogged_allowance(monkeypatch, tmp_path):
    monkeypatch.setattr(ev, "HEALTH_PATH", tmp_path / "health.jsonl")
    (tmp_path / "health.jsonl").write_text("".join(json.dumps({"cost_per_episode": 0.5}) + "\n" for _ in range(7)))
    monkeypatch.setattr(ev, "fetch_peer_ledger", lambda url, timeout=10: [{"cost_per_episode": 0.1}] * 7)
    env = {"peer_ledger_url": "https://x/evolution/ledger.jsonl", "unlogged_usd_month": 1.5}
    assert ev.projected_monthly_usd(env) == pytest.approx(19.5)
    monkeypatch.setattr(ev, "fetch_peer_ledger", lambda url, timeout=10: None)
    assert ev.projected_monthly_usd(env) is None   # unknown stays unknown, allowance or not


@pytest.mark.parametrize("mode", ["shadow", "live"])
def test_only_live_validates_the_pushed_branch(ledger_world, monkeypatch, mode):
    seen = []
    ledger_world["env"]["mode"] = mode
    monkeypatch.setattr(ev, "branch_diff", lambda branch, remote=True: seen.append(remote) or ([], {}))
    ev.propose("auto-tune/x", "h", "m", today=LEDGER_DAY)
    assert seen == [mode == "live"]


def test_shadow_branch_diff_reads_the_local_branch(tmp_path, monkeypatch):
    import os
    for key, value in {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                       "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
                       "GIT_COMMITTER_EMAIL": "t@t"}.items():
        monkeypatch.setenv(key, value)
    origin, work = tmp_path / "origin.git", tmp_path / "work"
    _git(tmp_path, "init", "--quiet", "--bare", "-b", "main", str(origin))
    _git(tmp_path, "init", "--quiet", "-b", "main", str(work))
    (work / "c.json").write_text(json.dumps(VAL_DOC))
    _git(work, "add", "-A")
    _git(work, "commit", "--quiet", "-m", "base")
    _git(work, "remote", "add", "origin", str(origin))
    _git(work, "push", "--quiet", "origin", "main")
    _git(work, "checkout", "--quiet", "-b", "auto-tune/x")   # never pushed (shadow)
    (work / "c.json").write_text(json.dumps(dict(VAL_DOC, n=360)))
    _git(work, "commit", "--quiet", "-am", "tune")
    _git(work, "checkout", "--quiet", "main")
    monkeypatch.setattr(ev, "ROOT", work)
    files, docs = ev.branch_diff("auto-tune/x", remote=False)
    assert files == ["c.json"] and docs["c.json"][1]["n"] == 360
    with pytest.raises(ev.GitError):
        ev.branch_diff("auto-tune/x")   # live reads origin's copy: it must have been pushed


@pytest.mark.parametrize("mode", ["shadow", "live"])
def test_the_signal_proposer_pushes_only_in_live_mode(ledger_world, monkeypatch, tmp_path, mode):
    knob = {"file": "c.json", "path": ["n"], "type": "int", "min": 0, "max": 1000, "max_step": 60,
            "baseline": 300, "drift_budget": 120, "signal": "run_health",
            "raise_on": {"signal": "degraded:x", "evidence": "slow"}}
    ledger_world["env"].update(mode=mode, signals_index="index.json", knobs={"c.n": knob})
    (tmp_path / "c.json").write_text(json.dumps({"n": 300}))
    (tmp_path / "index.json").write_text(json.dumps(
        [{"date": f"2026-12-0{d}", "signals": {"degraded:x": "slow"}} for d in (6, 7)]))
    monkeypatch.setattr(ev, "ROOT", tmp_path)
    monkeypatch.setattr(ev, "propose", lambda branch, h, m, today=None: {"branch": branch})
    ev.propose_signals(today=LEDGER_DAY)
    assert any(a[0] == "push" for a in ledger_world["git"]) == (mode == "live")


# ── Shadow labels and the shadow report (fix pair 7: podcast audit #22; feed 17, E3) ─
# Identical block in both repos. No shadow row reads as a live outcome, and the
# summary carries the shadow week's counts and a false-revert backtest.

P7_SHADOW = {"merge": "would_merge", "proposal": "would_propose", "skip": "would_skip",
             "keep": "would_keep", "revert": "would_revert"}
P7_LIVE = {"merge": None, "proposal": "proposal", "skip": "skipped", "keep": "kept", "revert": "reverted"}


def _p7_measuring(mode, id_="chg", merged=EV_MERGED):
    return {"id": id_, "mode": mode, "knob": f"runtime.{id_}", "old": 1, "new": 2, "direction": 1,
            "signal": "run_health", "status": "measuring", "outcome": "would_merge" if mode == "shadow" else None,
            "pr": 0, "merged_at": merged.isoformat() + "T12:00:00Z", "merge_sha": "m0",
            "proposed_at": merged.isoformat() + "T06:00:00Z"}


def _p7_outcome(world, monkeypatch, mode, kind):
    world["env"]["mode"] = mode
    if mode == "live":
        _hub(world, monkeypatch)
    if kind == "merge":
        return _propose_live() if mode == "live" else ev.propose("auto-tune/a", "h", "m", today=LEDGER_DAY)
    if kind == "proposal":
        monkeypatch.setattr(ev, "validate_change",
                            lambda *a: dict(LEDGER_VERDICT, auto_ok=False, reasons=["too far"]))
        return ev.propose("auto-tune/a", "h", "m", today=LEDGER_DAY)
    if kind == "skip":
        ev.append_entry(_p7_measuring(mode, "holder"), ev.LEDGER_PATH)
        return ev.propose("auto-tune/a", "h", "m", today=LEDGER_DAY)
    ev.append_entry(_p7_measuring(mode), ev.LEDGER_PATH)
    verdict = ("kept", "no regression") if kind == "keep" else ("revert", "health regressed")
    monkeypatch.setattr(ev, "decide", lambda *a, **k: verdict)
    return ev.evaluate(today=EV_MERGED + timedelta(days=9))[0]


@pytest.mark.parametrize("kind", sorted(P7_SHADOW))
@pytest.mark.parametrize("mode", ["shadow", "live"])
def test_shadow_rows_read_would_and_live_rows_never_do(ledger_world, monkeypatch, mode, kind):
    # Feed audit 17: a shadow close was written `kept`, so the shadow week read as live.
    row = _p7_outcome(ledger_world, monkeypatch, mode, kind)
    assert row["outcome"] == (P7_SHADOW if mode == "shadow" else P7_LIVE)[kind]
    for r in ev.read_ledger(ev.LEDGER_PATH):
        label = str(r.get("outcome") or "")
        assert label.startswith("would_") == (r.get("mode") == "shadow" and bool(label)), r


def _p7_health(start, n, failed=()):
    return [dict(r, failed=_day in failed) for r, _day in
            ((r, date.fromisoformat(r["date"])) for r in _hrows(start, n))]


P7_START = date(2026, 12, 1)


def test_the_backtest_replays_no_op_windows():
    # Spec §9 / feed audit E3: with no change applied, how often would the rule revert?
    # The marker bounds which windows count; baselines read earlier rows, as decide() does
    # in evaluate (review-fix7 I1).
    s = P7_START
    health = _p7_health(s - timedelta(days=7), 27, failed={s + timedelta(days=18)})
    out = ev.false_revert_backtest([], health, s, s + timedelta(days=20), signal="run_health")
    # m = s..s+10 kept before the failed night; s+11..s+17 see it; s+18, s+19 still open.
    assert out == {"kept": 11, "regression": 7, "open": 2}


def test_the_backtest_counts_no_data_apart():
    s = P7_START
    out = ev.false_revert_backtest([], _p7_health(s - timedelta(days=7), 17), s, s + timedelta(days=22),
                                   signal="run_health")
    # s..s+2 kept; s+3..s+7 short of evidence by day 14; s+9..s+11 no rows past day 10.
    assert out == {"kept": 3, "inconclusive": 5, "no data": 3, "open": 11}


def test_clean_health_backtests_to_no_reverts_at_day_15():
    # Review-fix7 I1: bounding the baselines by the marker made the first windows
    # inconclusive by construction (62% "false reverts" on clean health at day 15).
    s = P7_START
    out = ev.false_revert_backtest([], _p7_health(s - timedelta(days=10), 25), s, s + timedelta(days=15),
                                   signal="run_health")
    assert out == {"kept": 8, "open": 7}   # only windows merged from the marker on count


def test_the_summary_counts_the_shadow_week_and_its_false_revert_rate(ledger_world, monkeypatch):
    monkeypatch.setattr(ev, "decide", _REAL_DECIDE)
    s = P7_START
    today = s + timedelta(days=20)
    ev.HEALTH_PATH.write_text("".join(json.dumps(r) + "\n" for r in
                                      _p7_health(s - timedelta(days=5), 25, failed={s + timedelta(days=18)})))
    old = dict(_p7_measuring("shadow", "old", s - timedelta(days=9)), status="closed",
               outcome="would_revert", reason="health regressed", decided_at=(s - timedelta(days=2)).isoformat())
    ev.append_entry(old, ev.LEDGER_PATH)
    ev.start_shadow(today=s)

    def closed(id_, outcome, reason):
        return dict(_p7_measuring("shadow", id_, today - timedelta(days=9)), status="closed", outcome=outcome,
                    reason=reason, decided_at=(today - timedelta(days=1)).isoformat() + "T17:00:00Z")
    for row in (_p7_measuring("shadow", "a", today - timedelta(days=9)),
                closed("a", "would_keep", "no regression over 7 days"),
                _p7_measuring("shadow", "b", today - timedelta(days=9)),
                closed("b", "would_revert", "failed run on 2026-12-19; the baseline week had none"),
                closed("c", "would_revert", "inconclusive: baseline has 2 health rows"),
                closed("d", "would_revert", "no data: no health rows in the 11 days since the merge"),
                dict(_p7_measuring("shadow", "e", today - timedelta(days=2)), status="closed",
                     outcome="would_skip", reason="lock held by a", merged_at=None)):
        ev.append_entry(row, ev.LEDGER_PATH)
    text = ev.summary(days=30, today=today)
    assert "Proposed since 2026-12-01:" in text
    assert "4 would_merge" in text and "1 would_skip" in text
    assert "1 would_keep" in text and "1 would_revert (regression)" in text
    assert "1 would_revert (inconclusive)" in text and "1 would_revert (no data)" in text
    assert "runtime.old" not in text   # before the newest shadow_start
    # The backtest: windows from the marker on; baselines read the 5 nights before it.
    assert "7 of 18 closed no-op windows would have reverted (39%)" in text
    assert "7 on a regression (39%)" in text and "2 still open" in text
    assert "run health only" in text   # no grades since the marker
def test_real_envelope_keeps_its_signal_sources():
    """The evaluator's inputs must survive load_envelope (2026-12-05: they were dropped,
    the podcast evaluator 404'd on the default workflow and this one read no grades)."""
    real = ev.load_envelope(ev.ENVELOPE_PATH)
    assert real["health_workflow"] == "generate-feed.yml"
    assert (ev.ROOT / ".github" / "workflows" / real["health_workflow"]).exists()
    assert real["cost_source"] == "calibration_stats"
    assert real["grades_source"].startswith("https://") and real["grades_source"].endswith("grades.jsonl")
