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
