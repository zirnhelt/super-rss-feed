"""Evolution policy: envelope, hard-stop validator, ledger/lock, evaluator, GitHub ops.

Everything here is offline: the GitHub API and the peer ledger are stubbed.
"""
import json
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
    low_local = {"w_quality": 0.21, "w_relevance": 0.61, "w_local": 0.18}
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
    new = {"general": {"w_quality": 0.22, "w_relevance": 0.58, "w_local": 0.20}, "news": old["news"]}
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


def _decide(grades=(), health=(), sd=0.1, days_after=3, signal="both", confounders=()):
    entry = {"id": "e", "merged_at": MERGED.isoformat() + "T12:00:00Z", "signal": signal}
    return ev.decide(entry, BASE_GRADES + list(grades), BASE_HEALTH + list(health), sd,
                     MERGED + timedelta(days=days_after), list(confounders))


AFTER = MERGED + timedelta(days=1)


def test_baseline_window_excludes_days_and_merge_day():
    rows = _grades(MERGED - timedelta(days=8), [1, 2, 3, 4, 5, 6, 7, 8, 9])
    window = ev.baseline_window(rows, MERGED, {MERGED - timedelta(days=2)})
    assert [r["overall"] for r in window] == [2, 3, 4, 5, 6, 8]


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
    assert _decide(_grades(AFTER, [3.3, None, 3.3, 3.3]), days_after=4)[0] == "revert"


def test_window_extends_max_10_days():
    sparse = _grades(AFTER, [3.8, None, None, 3.8, None, None, None, 3.8, None, None])
    assert _decide(sparse, days_after=7)[0] == "continue"
    assert _decide(sparse, days_after=10)[0] == "kept"


def test_too_few_grades_at_end_inconclusive():
    sparse = _grades(AFTER, [3.8, None, None, None, None, None, None, None, None, 3.8])
    assert _decide(sparse, days_after=10)[0] == "inconclusive"


def test_new_failed_day_reverts():
    assert _decide(health=_health(AFTER, [{"failed": True}]), days_after=1)[0] == "revert"


def test_failed_day_ignored_for_grade_signal():
    assert _decide(health=_health(AFTER, [{"failed": True}]), days_after=1, signal="grade")[0] == "continue"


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
    assert _decide(_grades(AFTER, [3.8] * 7), _health(AFTER, [{}] * 7), days_after=7)[0] == "kept"


def test_fixer_touched_envelope_file_inconclusive():
    conf = [{"sha": "abc", "kind": "fixer", "paths": ["config/limits.json"], "envelope": True}]
    out = _decide(_grades(AFTER, [3.8] * 7), _health(AFTER, [{}] * 7), days_after=7, confounders=conf)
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
