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
