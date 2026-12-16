"""Evolution policy: envelope, hard-stop validator, ledger/lock, evaluator, GitHub ops.

Everything here is offline: the GitHub API and the peer ledger are stubbed.
"""
import json
import math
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
    # A row that frees the lock must be a decision (evaluate stamps `decided_at`).
    path = tmp_path / "ledger.jsonl"
    done = _entry(id="a", status="closed", outcome="kept", decided_at="2026-12-15T00:00:00Z")
    ev.append_entry(_entry(id="a"), path)
    ev.append_entry(done, path)
    assert ev.current_entries(ev.read_ledger(path)) == [done]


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
    monkeypatch.setattr(ev, "branch_diff", lambda branch: (["config/limits.json"], _limits_change(min_claude_score=28)))
    git_calls = []
    monkeypatch.setattr(ev, "git", lambda *a: git_calls.append(a) or "")
    state = {"env": dict(env, repo=REPO, peer_repo=PEER), "git": git_calls}
    monkeypatch.setattr(ev, "load_envelope", lambda path=None: state["env"])
    return state


def _live(world):
    world["env"] = dict(world["env"], mode="live")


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
    entry = ev.propose("auto-tune/x", "raise the floor", "grade", today=date(2026, 12, 5))
    assert entry["outcome"] is None and entry["status"] == "measuring"
    assert entry["pr"] == 7 and entry["merge_sha"] == "m1"
    merge = gh.called("PUT", "/merge")[0]
    assert merge[2]["sha"] == "abc" and merge[2]["merge_method"] == "squash"
    assert gh.called("POST", "actions/workflows/tests.yml/dispatches")


def test_moved_head_is_not_merged(world, monkeypatch):
    _live(world)
    gh = _green_gh(head_sha="zzz")
    monkeypatch.setattr(ev, "gh", gh)
    entry = ev.propose("auto-tune/x", "h", "grade", today=date(2026, 12, 5))
    assert entry["outcome"] == "proposal"
    assert not gh.called("PUT", "/merge")


def test_red_ci_becomes_proposal(world, monkeypatch):
    _live(world)
    gh = _green_gh(conclusion="failure")
    monkeypatch.setattr(ev, "gh", gh)
    entry = ev.propose("auto-tune/x", "h", "grade", today=date(2026, 12, 5))
    assert entry["outcome"] == "proposal" and "CI" in entry["reason"]
    assert not gh.called("PUT", "/merge")


def test_ci_timeout_becomes_proposal(world, monkeypatch):
    _live(world)
    gh = _green_gh()
    gh.on("GET", f"repos/{REPO}/commits/abc/check-runs", lambda p, b: {"check_runs": []})
    monkeypatch.setattr(ev, "gh", gh)
    entry = ev.propose("auto-tune/x", "h", "grade", today=date(2026, 12, 5))
    assert entry["outcome"] == "proposal"


def test_conflicting_pr_becomes_proposal(world, monkeypatch):
    _live(world)
    gh = _green_gh(merge_ok=False)
    monkeypatch.setattr(ev, "gh", gh)
    entry = ev.propose("auto-tune/x", "h", "grade", today=date(2026, 12, 5))
    assert entry["outcome"] == "proposal" and "merge" in entry["reason"]
    assert gh.called("PATCH", f"repos/{REPO}/pulls/7")   # closed


def test_out_of_envelope_change_becomes_proposal(world, monkeypatch):
    _live(world)
    monkeypatch.setattr(ev, "branch_diff", lambda b: (["config/limits.json"], _limits_change(min_claude_score=40)))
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
    assert entry["outcome"] == "skipped" and "2026-12-15" in entry["reason"]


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
    monkeypatch.setattr(ev, "branch_diff", lambda b: (["CLAUDE.md"], {}))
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
    assert raw["cost_source"] == "billed" and raw["estimate_source"] == "calibration_stats"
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
    monkeypatch.setattr(ev, "branch_diff", lambda b: (["config/limits.json"], _limits_change(min_claude_score=40)))
    assert ev.propose("auto-tune/x", "h", "grade", today=date(2026, 12, 5))["outcome"] == "proposal"
    assert len(gh.called("DELETE", "git/refs/heads/auto-tune/x")) == 1
    ev.append_entry(_entry(id="busy", repo=REPO), ev.LEDGER_PATH)
    monkeypatch.setattr(ev, "branch_diff", lambda b: (["config/limits.json"], _limits_change(min_claude_score=28)))
    assert ev.propose("auto-tune/x", "h", "grade", today=date(2026, 12, 5))["outcome"] == "skipped"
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
SHARED_MODULE_VERSION = "1.0.5"


def test_module_copy_version():
    assert ev.__version__ == SHARED_MODULE_VERSION


def test_real_envelope_keeps_its_signal_sources():
    """The evaluator's inputs must survive load_envelope (2026-12-05: they were dropped,
    the podcast evaluator 404'd on the default workflow and this one read no grades)."""
    real = ev.load_envelope(ev.ENVELOPE_PATH)
    assert real["health_workflow"] == "generate-feed.yml"
    assert (ev.ROOT / ".github" / "workflows" / real["health_workflow"]).exists()
    assert real["cost_source"] == "billed" and real["estimate_source"] == "calibration_stats"
    assert real["grades_source"].startswith("https://") and real["grades_source"].endswith("grades.jsonl")


# ── Review fixes (CodeRabbit on #425 / #629) ─────────────────────────────────

def test_no_grade_baseline_is_inconclusive_not_kept():
    entry = {"id": "e", "merged_at": MERGED.isoformat() + "T12:00:00Z", "signal": "both"}
    out = ev.decide(entry, _grades(AFTER, [3.8] * 7), BASE_HEALTH + _health(AFTER, [{}] * 7), 0.1,
                    MERGED + timedelta(days=7), [])
    assert out[0] == "inconclusive" and "baseline" in out[1]


def test_health_only_change_needs_no_grade_baseline():
    entry = {"id": "e", "merged_at": MERGED.isoformat() + "T12:00:00Z", "signal": "run_health"}
    out = ev.decide(entry, [], BASE_HEALTH + _health(AFTER, [{}] * 7), 0.1, MERGED + timedelta(days=7), [])
    assert out[0] == "kept"


def test_load_grades_drops_rows_without_a_date_or_grade(tmp_path, capsys):
    path = tmp_path / "grades.jsonl"
    path.write_text('{"date": "2026-12-05", "overall": 4.0}\n{"date": "soon", "overall": 4.0}\n'
                    '{"overall": 3.0}\n{"date": "2026-12-06", "overall": "high"}\n')
    rows = ev.load_grades({"grades_source": str(path)})
    assert [r["date"] for r in rows] == ["2026-12-05"]
    assert "3 grade row(s) skipped" in capsys.readouterr().out


def test_stale_nights_cannot_raise_a_knob(env):
    # Reviews stopped: the 7 newest entries are a month old and two of them fired.
    old = _nights(TIMEOUT, {}, TIMEOUT, start=date(2026, 11, 1))
    assert ev.propose_from_signals(old, _signal_env(env), {"runtime.storyboard_batch_timeout_s": 300},
                                   today=date(2026, 12, 4)) is None
    fresh = _nights(TIMEOUT, {}, TIMEOUT, start=date(2026, 12, 4))
    assert ev.propose_from_signals(fresh, _signal_env(env), {"runtime.storyboard_batch_timeout_s": 300},
                                   today=date(2026, 12, 4)) is not None


# ── Ledger integrity (gap PR 1: audits X1, #10/f10, X3, rf5-I2) ──────────────
# Identical block in both repos: a synthetic envelope, no network, so the shared
# module's ledger behaviour is pinned wherever the module ships.

LEDGER_DAY = date(2026, 12, 8)
LEDGER_ENV = {"repo": "o/r", "mode": "shadow", "peer_ledger_url": "", "measurement_days": 7,
              "retry_block_days": 14, "health_workflow": "w"}
LEDGER_VERDICT = {"auto_ok": True, "knob": "runtime.k", "old": 1, "new": 2, "signal": "run_health",
                  "reasons": []}


@pytest.fixture
def ledger_world(monkeypatch, tmp_path):
    state = {"env": dict(LEDGER_ENV)}
    monkeypatch.setattr(ev, "LEDGER_PATH", tmp_path / "ledger.jsonl")
    monkeypatch.setattr(ev, "HEALTH_PATH", tmp_path / "health.jsonl")
    monkeypatch.setattr(ev, "load_envelope", lambda path=None: state["env"])
    monkeypatch.setattr(ev, "branch_diff", lambda branch: ([], {}))
    monkeypatch.setattr(ev, "projected_monthly_usd", lambda env: 0.0)
    monkeypatch.setattr(ev, "validate_change", lambda *a: dict(LEDGER_VERDICT))
    monkeypatch.setattr(ev, "fetch_peer_ledger", lambda url, timeout=10: [])
    monkeypatch.setattr(ev, "git", lambda *a: "")
    monkeypatch.setattr(ev, "gh", lambda *a, **k: {})
    monkeypatch.setattr(ev, "collect_health", lambda repo, day, wf: {
        "date": day.isoformat(), "failed": False, "repair_minutes": None, "cost_per_episode": 1.0})
    monkeypatch.setattr(ev, "load_grades", lambda env: [])
    monkeypatch.setattr(ev, "collect_confounders", lambda *a, **k: [])
    monkeypatch.setattr(ev, "decide", lambda *a, **k: ("continue", ""))
    return state


def test_same_day_rerun_never_masks_a_measuring_change(ledger_world):
    # X1: the second run's `skipped` row used to share the id and release the lock.
    first = ev.propose("auto-tune/a", "h", "m", today=LEDGER_DAY)
    second = ev.propose("auto-tune/a", "h", "m", today=LEDGER_DAY)
    assert first["status"] == "measuring" and second["outcome"] == "skipped"
    assert second["id"] != first["id"]
    assert ev.lock_holder(ev.read_ledger(ev.LEDGER_PATH), [], "run_health")["id"] == first["id"]


def test_every_proposal_gets_its_own_id(ledger_world):
    ids = [ev.propose("auto-tune/a", "h", "m", today=LEDGER_DAY)["id"] for _ in range(3)]
    assert ids == ["2026-12-08:runtime.k:1", "2026-12-08:runtime.k:2", "2026-12-08:runtime.k:3"]


def test_a_stray_row_never_frees_a_holding_id():
    # A pre-1.0.3 ledger can already hold a `skipped` row under a measuring change's id.
    rows = [{"id": "d:k", "status": "measuring"}, {"id": "d:k", "status": "closed", "outcome": "skipped"}]
    assert [e["status"] for e in ev.current_entries(rows)] == ["measuring"]
    assert ev.lock_holder(rows, [], "run_health")["id"] == "d:k"
    decided = rows + [{"id": "d:k", "status": "closed", "outcome": "kept", "decided_at": "2026-12-15T00:00:00Z"}]
    assert ev.current_entries(decided)[0]["outcome"] == "kept"
    assert ev.lock_holder(decided, [], "run_health") is None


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
    own = [{"id": "a", "status": "measuring"},
           {"id": "a", "status": "closed", "outcome": "kept", "decided_at": "2026-12-08T00:00:00Z"}]
    peer = [{"id": "p", "status": "measuring", "signal": "run_health"}, {"id": "q", "status": "closed"}]
    assert ev.lock_holder(own, peer, "both") is None


def test_evaluate_exits_nonzero_while_a_revert_is_stuck(ledger_world, capsys):
    # X3: a stuck revert used to leave the job green for up to six days.
    assert ev.main(["evaluate"]) == 0
    ev.append_entry({"id": "s", "knob": "runtime.k", "status": "stuck", "outcome": "proposal",
                     "reason": "revert failed (CI failure)", "decided_at": "2026-12-08T00:00:00Z"},
                    ev.LEDGER_PATH)
    assert ev.main(["evaluate"]) == ev.EXIT_STUCK == 3   # 1 is a crash: nothing published
    assert "::error::evolution change s is stuck" in capsys.readouterr().out
    # The producer clears it with a closed copy of the row (runbook): green again.
    ev.append_entry({"id": "s", "knob": "runtime.k", "status": "closed", "outcome": "reverted",
                     "decided_at": "2026-12-08T00:00:00Z"}, ev.LEDGER_PATH)
    assert ev.main(["evaluate"]) == 0


def test_pr_body_survives_rows_never_merged():
    # rf5-I2: an earlier skipped/proposal row has merged_at None.
    history = [{"merged_at": None, "old": 1, "new": 2, "outcome": "skipped"},
               {"old": 1, "new": 2, "outcome": "proposal"},
               {"merged_at": "2026-12-01T12:00:00Z", "old": 1, "new": 2, "outcome": "kept"}]
    body = ev._pr_body("h", "m", dict(LEDGER_VERDICT), history)
    assert "- 2026-12-01 1 → 2: kept" in body and "skipped" in body


@pytest.mark.parametrize("own, peer", [
    ([{"status": "measuring"}], []),                          # own row with no id
    ([], [{"status": "closed", "signal": "grade"}]),          # peer row with no id
])
def test_an_id_less_holder_skips_without_crashing(ledger_world, monkeypatch, own, peer):
    # Review I2: `holder['id']` raised KeyError, so the caller's commit step never ran.
    for row in own:
        ev.append_entry(row, ev.LEDGER_PATH)
    monkeypatch.setattr(ev, "fetch_peer_ledger", lambda url, timeout=10: peer)
    monkeypatch.setattr(ev, "validate_change", lambda *a: dict(LEDGER_VERDICT, signal="both"))
    entry = ev.propose("auto-tune/a", "h", "m", today=LEDGER_DAY)
    assert entry["outcome"] == "skipped" and "no id" in entry["reason"]


@pytest.mark.parametrize("row", [{"id": "x", "status": "Closed"}, {"status": "closed"}])
def test_evaluate_warns_about_a_row_that_holds_silently(ledger_world, capsys, row):
    # A hand-row typo holds the lock forever while the run stays green: name it.
    ev.append_entry(row, ev.LEDGER_PATH)
    assert ev.main(["evaluate"]) == 0
    assert "::warning::" in capsys.readouterr().out


def test_an_empty_row_holds_the_lock_without_crashing(ledger_world):
    # CodeRabbit on #634: `{}` is falsy, so it fell into the retry-blocked branch.
    ev.append_entry({}, ev.LEDGER_PATH)
    entry = ev.propose("auto-tune/a", "h", "m", today=LEDGER_DAY)
    assert entry["outcome"] == "skipped" and "no id" in entry["reason"]


def test_an_id_less_measuring_row_never_aborts_evaluate(ledger_world, monkeypatch):
    # CodeRabbit on #634: `entry["id"]` raised KeyError and blocked every other verdict.
    merged = "2026-12-01T12:00:00Z"
    ev.append_entry({"status": "measuring", "merged_at": merged, "signal": "run_health"}, ev.LEDGER_PATH)
    ev.append_entry({"id": "chg", "mode": "shadow", "knob": "runtime.k", "direction": 1, "signal": "run_health",
                     "status": "measuring", "merged_at": merged}, ev.LEDGER_PATH)
    monkeypatch.setattr(ev, "decide", lambda *a, **k: ("kept", "no regression"))
    assert [(r["id"], r["outcome"]) for r in ev.evaluate(today=LEDGER_DAY)] == [("chg", "kept")]
    assert ev.lock_holder(ev.read_ledger(ev.LEDGER_PATH), [], "run_health") is not None   # still holds



def test_an_id_less_row_never_shrinks_another_changes_baseline():
    # CodeRabbit on #634: id-less rows no longer collapse, so an old one with a merge
    # date must not cut days out of a real change's baseline window.
    from datetime import date
    rows = [{"knob": "runtime.k", "status": "closed", "merged_at": "2026-12-01T00:00:00Z"},
            {"id": "a", "knob": "runtime.j", "status": "measuring", "merged_at": "2026-12-05T00:00:00Z"}]
    assert ev._excluded_days(rows, "a", 7) == set()
    rows.append({"id": "b", "knob": "runtime.m", "status": "closed", "merged_at": "2026-12-01T00:00:00Z"})
    assert date(2026, 12, 1) in ev._excluded_days(rows, "a", 7)


# ── Validator holes (gap PR 3: audits #8, #1/f1, #2/f2, #24/f24) ─────────────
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
    (work / "bad.json").write_text("{}")
    _git(work, "add", "-A")
    _git(work, "commit", "--quiet", "-m", "base")
    _git(work, "remote", "add", "origin", str(origin))
    _git(work, "push", "--quiet", "origin", "main")
    _git(work, "checkout", "--quiet", "-b", "auto-tune/x")
    _git(work, "mv", "CLAUDE.md", "notes.json")
    (work / "bad.json").write_bytes(b'{"n": "\xff"}')   # not UTF-8: unparseable, never a crash
    _git(work, "commit", "--quiet", "-am", "rename")
    _git(work, "push", "--quiet", "origin", "auto-tune/x")
    monkeypatch.setattr(ev, "ROOT", work)
    files, docs = ev.branch_diff("auto-tune/x")
    assert "CLAUDE.md" in files and "notes.json" in files
    v = ev.validate_change(VAL_ENV, files, docs, 0.0)
    assert not v["auto_ok"]
    assert "forbidden path: CLAUDE.md" in v["reasons"]
    assert "not valid JSON: notes.json" in v["reasons"]
    assert "not valid JSON: bad.json" in v["reasons"]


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
    monkeypatch.setattr(ev, "branch_diff", lambda branch: (["c.json"], {"c.json": (VAL_DOC, dict(VAL_DOC))}))
    entry = ev.propose("auto-tune/x", "h", "grade", today=LEDGER_DAY)
    assert entry["outcome"] == "proposal" and entry["status"] == "closed"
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


# Review minors on gap PR 3 (review-gap3.md M1-M7).

def test_non_finite_old_value_is_rejected():   # M1
    v = _val(dict(VAL_DOC, n=310), old=dict(VAL_DOC, n=float("nan")))
    assert not v["auto_ok"] and any(r.startswith("old value not a finite number") for r in v["reasons"]), v["reasons"]
    v = _val(dict(VAL_DOC, cost=12), old=dict(VAL_DOC, cost=float("nan")), projected=None)
    assert not v["auto_ok"] and any(r.startswith("old value not a finite number") for r in v["reasons"]), v["reasons"]


def test_absent_old_value_without_a_baseline_is_rejected():   # M1
    env = {**VAL_ENV, "knobs": dict(VAL_ENV["knobs"], **{"c.nb": {
        "file": "c.json", "path": ["nb"], "type": "int", "min": 0, "max": 20, "max_step": 2,
        "drift_budget": 4, "signal": "grade", "cost_bearing": True, "cost_per_unit_usd_month": 0.5}})}
    v = ev.validate_change(env, ["c.json"], {"c.json": (VAL_DOC, dict(VAL_DOC, nb=20))}, None)
    assert not v["auto_ok"] and "old value not a finite number: None" in v["reasons"], v["reasons"]


def test_a_knob_without_a_baseline_is_refused_but_the_envelope_still_loads(tmp_path):   # M1
    # Refused per knob, never a crash: the evaluator loads this envelope too, and a
    # producer's config slip must not block the rollback of a live change.
    path = tmp_path / "tunables.yaml"
    path.write_text("knobs:\n  a.b:\n    file: c.json\n    path: [b]\n    type: int\n"
                    "    min: 0\n    max: 9\n    max_step: 1\n")
    knob = ev.load_envelope(path)["knobs"]["a.b"]
    assert ev.check_knob(knob, 1, 2) == ["knob a.b has no finite baseline"]
    path.write_text("knobs:\n  a.b:\n    file: c.json\n    proposal_only: true\n")
    assert ev.load_envelope(path)["knobs"]["a.b"]["proposal_only"]
    assert ev.load_envelope()["knobs"]   # this repo's real tunables.yaml still loads


def _branch_repo(tmp_path, monkeypatch, base: dict) -> Path:
    import os
    for key, value in {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                       "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
                       "GIT_COMMITTER_EMAIL": "t@t"}.items():
        monkeypatch.setenv(key, value)
    origin, work = tmp_path / "origin.git", tmp_path / "work"
    _git(tmp_path, "init", "--quiet", "--bare", "-b", "main", str(origin))
    _git(tmp_path, "init", "--quiet", "-b", "main", str(work))
    for name, doc in base.items():
        (work / name).write_text(json.dumps(doc))
    _git(work, "add", "-A")
    _git(work, "commit", "--quiet", "-m", "base")
    _git(work, "remote", "add", "origin", str(origin))
    _git(work, "push", "--quiet", "origin", "main")
    _git(work, "checkout", "--quiet", "-b", "auto-tune/x")
    monkeypatch.setattr(ev, "ROOT", work)
    return work


def _push_branch(work: Path) -> dict:
    _git(work, "add", "-A")
    _git(work, "commit", "--quiet", "-m", "change")
    _git(work, "push", "--quiet", "origin", "auto-tune/x")
    files, docs = ev.branch_diff("auto-tune/x")
    return ev.validate_change(VAL_ENV, files, docs, 0.0)


def test_a_symlink_in_place_of_a_json_file_is_rejected(tmp_path, monkeypatch):   # M2
    import os
    work = _branch_repo(tmp_path, monkeypatch, {"c.json": VAL_DOC})
    (work / "c.json").unlink()
    os.symlink(json.dumps(dict(VAL_DOC, n=330)), work / "c.json")   # git show prints the target text
    v = _push_branch(work)
    assert not v["auto_ok"] and "file mode 120000: c.json" in v["reasons"], v["reasons"]


def test_a_mode_change_riding_with_a_knob_change_is_rejected(tmp_path, monkeypatch):   # M2
    work = _branch_repo(tmp_path, monkeypatch, {"c.json": VAL_DOC})
    (work / "c.json").write_text(json.dumps(dict(VAL_DOC, n=330)))
    (work / "c.json").chmod(0o755)
    v = _push_branch(work)
    assert not v["auto_ok"] and "file mode 100755: c.json" in v["reasons"], v["reasons"]


def test_an_added_json_file_outside_the_envelope_is_rejected(tmp_path, monkeypatch):   # M3
    work = _branch_repo(tmp_path, monkeypatch, {"c.json": VAL_DOC, "w.json": {"w": {"a": 0.5, "b": 0.5}}})
    (work / "c.json").write_text(json.dumps(dict(VAL_DOC, n=330)))
    (work / "x.json").write_text("{}")
    v = _push_branch(work)
    assert not v["auto_ok"] and v["reasons"] == ["JSON file added or removed outside the envelope: x.json"]


@pytest.mark.parametrize("docs", [{"x.json": ({}, "ABSENT")}, {"x.json": ("ABSENT", {})},
                                  {"x.json": ("ABSENT", None)}], ids=["deleted", "added", "added-null"])
def test_a_json_file_appearing_or_disappearing_is_rejected(docs):   # M3
    docs = {p: tuple(ev.ABSENT if side == "ABSENT" else side for side in sides) for p, sides in docs.items()}
    docs["c.json"] = (VAL_DOC, dict(VAL_DOC, n=330))
    v = ev.validate_change(VAL_ENV, list(docs), docs, 0.0)
    assert not v["auto_ok"] and v["reasons"] == ["JSON file added or removed outside the envelope: x.json"]


def test_an_envelope_file_may_appear_or_disappear():   # M3: the knob checks judge it
    v = ev.validate_change(VAL_ENV, ["c.json"], {"c.json": (VAL_DOC, ev.ABSENT)}, 0.0)
    assert not v["auto_ok"] and not any("added or removed" in r for r in v["reasons"])
    assert any(r.startswith("more than one envelope entry") for r in v["reasons"]), v["reasons"]


def test_huge_group_members_never_crash():   # M4
    out = ev.check_group(VAL_ENV["groups"]["w"], {"a": 0.5, "b": 0.5}, {"a": 10 ** 308, "b": 10 ** 308})
    assert any("a not a finite number" in r for r in out), out


def test_huge_cost_rows_never_crash():   # M4
    assert ev._costs([{"cost_per_episode": 10 ** 308}] * 6 + [{"cost_per_episode": 1.0}]) is None


def test_deeply_nested_json_is_unparseable(monkeypatch):   # M4
    monkeypatch.setattr(ev, "git", lambda *a: "[" * 100000)
    assert ev._parsed("origin/main", "c.json") is ev.UNPARSEABLE


@pytest.mark.parametrize("old,new", [([1], [1.0]), ([True], [1]), ([{"k": 1}], [{"k": 1.0}])],
                         ids=["int-float", "bool-int", "nested"])
def test_type_flips_inside_lists_are_changes(old, new):   # M5
    assert ev.json_changes({"l": old}, {"l": new}) == [(["l"], old, new)]
    v = _val(dict(VAL_DOC, n=330, l=new), old=dict(VAL_DOC, l=old))
    assert not v["auto_ok"] and "key not in the envelope: c.json:l" in v["reasons"], v["reasons"]


def test_group_total_counts_only_finite_members():   # M6
    out = ev.check_group(VAL_ENV["groups"]["w"], {"a": 0.5, "b": 0.5}, {"a": float("nan"), "b": 0.5})
    assert "members sum to 0.5, not 1.0" in out, out


def test_negative_cost_rows_are_not_spend():   # M7
    good = [{"cost_per_episode": 1.0}] * 7
    assert ev._costs(good + [{"cost_per_episode": -1.0}] * 3) == pytest.approx(1.0)
    assert ev._costs(good[:6] + [{"cost_per_episode": -1.0}]) is None
    assert ev._costs([{"cost_per_episode": 0.0}] * 7) == 0.0


def test_a_negative_projection_blocks_a_cost_raise():   # M7
    v = _val(dict(VAL_DOC, cost=12), projected=-1e9)
    assert not v["auto_ok"] and v["reasons"] == ["cost-bearing change with no spend projection"]


def test_a_json_file_too_deep_to_compare_is_refused():   # CodeRabbit on #431: never a crash
    deep: dict = {}
    for _ in range(5000):
        deep = {"x": deep}
    v = ev.validate_change(VAL_ENV, ["c.json"], {"c.json": (VAL_DOC, dict(VAL_DOC, deep=deep))}, 0.0)
    assert not v["auto_ok"] and "JSON too deeply nested to compare: c.json" in v["reasons"], v["reasons"]


def test_modes_are_checked_at_the_refs_the_json_is_read_from(tmp_path, monkeypatch):   # CodeRabbit on #431
    work = _branch_repo(tmp_path, monkeypatch, {"c.json": VAL_DOC})
    _git(work, "checkout", "--quiet", "main")   # main turns c.json executable after the branch point
    (work / "c.json").chmod(0o755)
    _git(work, "commit", "--quiet", "-am", "chmod on main")
    _git(work, "push", "--quiet", "origin", "main")
    _git(work, "checkout", "--quiet", "auto-tune/x")
    (work / "c.json").write_text(json.dumps(dict(VAL_DOC, n=330)))
    v = _push_branch(work)
    assert not v["auto_ok"] and "file mode 100755: c.json" in v["reasons"], v["reasons"]


def test_a_path_that_is_not_utf8_is_refused_not_a_crash(tmp_path, monkeypatch):   # CodeRabbit on #431
    import os
    work = _branch_repo(tmp_path, monkeypatch, {"c.json": VAL_DOC})
    (work / os.fsdecode(b"x\xff.json")).write_text("{}")
    v = _push_branch(work)
    assert not v["auto_ok"] and "a changed path is not UTF-8" in v["reasons"], v["reasons"]


def test_a_json_filename_with_pathspec_magic_is_read_literally(tmp_path, monkeypatch):   # CodeRabbit on #431
    work = _branch_repo(tmp_path, monkeypatch, {"c.json": VAL_DOC})
    (work / ":(bad.json").write_text("{}")
    v = _push_branch(work)
    assert not v["auto_ok"] and "JSON file added or removed outside the envelope: :(bad.json" in v["reasons"], v["reasons"]


def test_a_carriage_return_in_a_json_filename_is_kept_not_folded(tmp_path, monkeypatch):   # CodeRabbit on #431
    # Text-mode capture turned "x\r.json" into "x\n.json": an unchanged file by that
    # name was read in its place, and the added file rode along with a tunable change.
    work = _branch_repo(tmp_path, monkeypatch, {"c.json": VAL_DOC, "x\n.json": {}})
    (work / "c.json").write_text(json.dumps(dict(VAL_DOC, n=310)))
    (work / "x\r.json").write_text("{}")
    v = _push_branch(work)
    assert not v["auto_ok"] and "JSON file added or removed outside the envelope: x\r.json" in v["reasons"], v["reasons"]


def test_curator_day_cost_is_billed_first(monkeypatch, tmp_path):
    """Policy 1.0.5: curator-data costs/ first, then the run cache's estimate x the 'all' ratio."""
    root, data = tmp_path / "repo", tmp_path / "data"
    root.mkdir()
    (data / "costs").mkdir(parents=True)
    monkeypatch.setattr(ev, "ROOT", root)
    monkeypatch.setenv("CURATOR_DATA_DIR", str(data))
    (root / "calibration_stats_cache.json").write_text(json.dumps([
        {"timestamp": "2026-12-12T06:00:00+00:00", "api_usage": {"est_cost_usd": 0.20}}]))
    (data / "costs/billed_daily.json").write_text(json.dumps([
        {"date": "2026-12-10", "repo": "curator", "provider": "anthropic", "billed_usd": 0.08, "estimated_usd": 0.1},
        {"date": "2026-12-10", "repo": "podcast", "provider": "openai", "billed_usd": 0.3, "estimated_usd": None}]))
    (data / "costs/calibration.json").write_text(json.dumps({"as_of": "2026-12-10", "providers": {
        "curator": {"all": {"ratio": 0.5, "applied": True}}}}))
    env = {"repo": "zirnhelt/super-rss-feed", "cost_source": "billed", "estimate_source": "calibration_stats"}
    assert ev.day_cost_basis(env, date(2026, 12, 10)) == (pytest.approx(0.08), "billed")
    assert ev.day_cost_basis(env, date(2026, 12, 12)) == (pytest.approx(0.10), "calibrated")
