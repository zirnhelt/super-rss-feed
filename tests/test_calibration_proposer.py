"""Task 9: the feed envelope, calibration as proposer, discovery as a candidate list.

Calibration and discovery no longer write config/ or feeds.opml: they write candidate
files, and `evolution/evolve.py propose` picks one change under the cross-repo lock.
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import pytest
import yaml

import calibration_agent
import config_loader
import integrate_discoveries
from evolution import evolve
from evolution.evolve import Spend, check_change, load_tunables

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests" / "fixtures" / "calibration_bounds_1c37a9c.json"
TODAY = date(2026, 12, 5)
UP_ONLY = ("limits.min_claude_score", "limits.min_score_by_category.*", "limits.quality_gate.*",
           "limits.haiku_scrub_floor", "podcast.schedule.*.min_score",
           "podcast.theme_routing_min_score")
WEIGHTS = {"general": ("w_quality", "w_relevance"), "news": ("w_quality", "w_relevance"),
           "podcast": ("w_quality", "w_relevance", "w_theme")}


def _old_bounds() -> dict:
    return json.loads(FIXTURE.read_text())


def _get(doc, path):
    for k in path:
        if not isinstance(doc, dict) or k not in doc:
            return None
        doc = doc[k]
    return doc


def _num(x, typ):
    return int(round(x)) if typ == "int" else round(float(x), 6)


def _tunables() -> dict[str, dict]:
    return {t["id"]: t for t in load_tunables()}


# --- envelope -------------------------------------------------------------------

def test_fixture_is_the_retired_bounds_file() -> None:
    """The frozen copy equals 1c37a9c's file wherever that commit is reachable (CI is shallow)."""
    res = subprocess.run(["git", "show", "1c37a9c:config/calibration_bounds.json"], cwd=ROOT,
                         capture_output=True, text=True)
    if res.returncode != 0:
        pytest.skip("1c37a9c not in this clone (shallow checkout)")
    assert json.loads(res.stdout) == _old_bounds()


def test_feed_tunables_cover_calibration_knobs() -> None:
    """Every carried knob is re-derived here by the envelope rule, not hand-copied."""
    tun = _tunables()
    for kid, spec in _old_bounds()["knobs"].items():
        t = tun[kid]
        doc = json.loads((ROOT / spec["file"]).read_text())
        anchor = _get(doc, spec["path"])
        if anchor is None:
            anchor = _get(doc, [spec["inherits_default"]])
        drift = _num(2 * spec["max_step"], spec["type"])
        if any(fnmatch.fnmatchcase(kid, g) for g in UP_ONLY):
            direction = "up_only"
        elif kid == "scoring_modifiers.wire_quality_penalty":
            direction = "down_only"
        else:
            direction = "both"
        want = {
            "file": spec["file"], "path": spec["path"], "type": spec["type"],
            "anchor": anchor, "max_step": spec["max_step"], "max_drift": drift,
            "min": _num(max(spec["min"], anchor - drift), spec["type"]),
            "max": _num(min(spec["max"], anchor + drift), spec["type"]),
            "direction": direction,
            "cost_when_raised": "down" if kid == "limits.cohere_prefilter_threshold" else "none",
        }
        assert {k: t[k] for k in want} == want, kid
        assert not t.get("fitting_only")
    assert "holdover_threshold" in json.loads((ROOT / "config/podcast_schedule.json").read_text())
    assert tun["podcast.schedule.monday.holdover_threshold"]["anchor"] == 15


def test_keyword_lists_not_carried() -> None:
    ids = set(_tunables())
    assert not any("keywords" in i for i in ids)


def test_tunable_set_is_exactly_knobs_weights_and_sources() -> None:
    weights = {f"scoring_weights.{b}.{k}" for b, ks in WEIGHTS.items() for k in ks}
    assert set(_tunables()) == set(_old_bounds()["knobs"]) | weights | {"sources.add"}


def test_every_tunable_file_unprotected_and_present() -> None:
    for t in load_tunables():
        assert not any(fnmatch.fnmatch(t["file"], g) for g in evolve.PROTECTED), t["id"]
        assert (ROOT / t["file"]).exists(), t["id"]


def test_quality_floor_cannot_drop() -> None:
    tun = load_tunables()
    old = (ROOT / "config/limits.json").read_text()
    doc = json.loads(old)
    doc["min_claude_score"] -= 3
    r = check_change({"config/limits.json": (old, json.dumps(doc))}, tun, [], Spend(0.0), TODAY)
    assert not r.ok and any("up_only" in x for x in r.reasons)
    doc["min_claude_score"] += 6
    assert check_change({"config/limits.json": (old, json.dumps(doc))}, tun, [], Spend(0.0), TODAY).ok


def test_slot_at_max_can_only_fall() -> None:
    tun = load_tunables()
    old = (ROOT / "config/feed_slots.json").read_text()
    doc = json.loads(old)
    assert doc["local"]["max_slots"] == _tunables()["feed_slots.max_slots.local"]["max"]
    doc["local"]["max_slots"] += 2
    assert not check_change({"config/feed_slots.json": (old, json.dumps(doc))}, tun, [], Spend(0.0), TODAY).ok
    doc["local"]["max_slots"] -= 4
    assert check_change({"config/feed_slots.json": (old, json.dumps(doc))}, tun, [], Spend(0.0), TODAY).ok


def test_weights_rejected_without_fit_ref() -> None:
    tun = load_tunables()
    old = (ROOT / "config/scoring_weights.json").read_text()
    for block, keys in WEIGHTS.items():
        for key in keys:
            doc = json.loads(old)
            doc[block][key] = round(doc[block][key] + 0.05, 6)
            r = check_change({"config/scoring_weights.json": (old, json.dumps(doc))}, tun, [],
                             Spend(0.0), TODAY)
            assert not r.ok
            assert any(evolve.FITTING_ONLY_REASON in x for x in r.reasons), (block, key)


def test_fitting_only_paths_exist_in_scoring_weights() -> None:
    weights = json.loads((ROOT / "config/scoring_weights.json").read_text())
    fit = [t for t in load_tunables() if t.get("fitting_only")]
    assert len(fit) == 7
    for t in fit:
        assert t["file"] == "config/scoring_weights.json"
        assert _get(weights, t["path"]) == t["anchor"], t["id"]


def test_w_local_not_tunable() -> None:
    tun = load_tunables()
    assert not any("w_local" in t["id"] or "w_local" in t["path"] for t in tun)
    old = (ROOT / "config/scoring_weights.json").read_text()
    doc = json.loads(old)
    doc["general"]["w_local"] = 0.15
    r = check_change({"config/scoring_weights.json": (old, json.dumps(doc))}, tun, [], Spend(0.0), TODAY)
    assert not r.ok and any("not a listed tunable" in x for x in r.reasons)


def test_opml_add_limited_to_candidates() -> None:
    tun = load_tunables()
    old = (ROOT / "feeds.opml").read_text()
    cands = [{"xmlUrl": f"https://n{i}.example/feed", "title": f"N{i}", "score": 70, "htmlUrl": ""}
             for i in range(3)]

    def add(*urls: str) -> str:
        rows = "".join(f'    <outline type="rss" text="x" title="x" xmlUrl="{u}" htmlUrl="" />\n'
                       for u in urls)
        return old.replace("  </body>", rows + "  </body>")

    def chk(new: str) -> bool:
        return check_change({"feeds.opml": (old, new)}, tun, [], Spend(0.0), TODAY,
                            source_candidates=cands).ok

    assert chk(add(cands[0]["xmlUrl"], cands[1]["xmlUrl"]))
    assert not chk(add(*(c["xmlUrl"] for c in cands)))
    assert not chk(add("https://unlisted.example/feed"))
    first = old.index("<outline")
    removed = old[:first] + old[old.index("/>", first) + 2:]
    assert not chk(removed)


def test_shipped_calibration_block() -> None:
    raw = yaml.safe_load((ROOT / "evolution/tunables.yaml").read_text())
    old = _old_bounds()
    assert raw["calibration"] == {k: old[k] for k in ("forbidden", "global_caps", "flip_flop_guard")}


# --- config_loader.load_calibration_bounds (article_review_audit's reader) -----------

def test_load_calibration_bounds_shape() -> None:
    b = config_loader.load_calibration_bounds()
    assert set(b) == {"knobs", "keyword_lists", "forbidden", "global_caps", "flip_flop_guard"}
    assert b["keyword_lists"] == {}
    old = _old_bounds()
    assert set(b["knobs"]) == set(old["knobs"])  # no weights, no sources.add
    tun = _tunables()
    for kid, spec in b["knobs"].items():
        t = tun[kid]
        assert spec == {"file": t["file"], "path": t["path"], "type": t["type"], "min": t["min"],
                        "max": t["max"], "max_step": t["max_step"], "default": t["anchor"]}
    assert b["forbidden"] == old["forbidden"]


def test_article_review_audit_still_loads_knobs(tmp_path, monkeypatch) -> None:
    import article_review_audit as audit
    history = tmp_path / "change_history.json"
    current = json.loads((ROOT / "config/limits.json").read_text())["min_claude_score"]
    history.write_text(json.dumps({"changes": [
        {"run_date": "2026-09-06", "knob": "limits.min_claude_score", "old_value": current - 3,
         "new_value": current}]}))
    monkeypatch.setattr(audit, "CHANGE_HISTORY_FILE", history)
    rows = audit.calibration_followthrough([])
    assert rows[0]["status"] == "in config" and rows[0]["current"] == current


def test_retired_bounds_file_is_gone() -> None:
    assert not (ROOT / "config/calibration_bounds.json").exists()


# --- calibration_agent: proposes, never applies -----------------------------------

def _config_digest() -> dict[str, str]:
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted((ROOT / "config").rglob("*")) if p.is_file()}


@pytest.fixture
def cal_tmp(tmp_path, monkeypatch):
    mem = tmp_path / "calibration_memory"
    mem.mkdir()
    monkeypatch.setattr(calibration_agent, "MEMORY_DIR", mem)
    monkeypatch.setattr(calibration_agent, "CALIBRATION_LOG_FILE", tmp_path / "CALIBRATION_LOG.md")
    monkeypatch.setattr(calibration_agent, "RECURRING_ISSUES_FILE", mem / "recurring_issues.json")
    monkeypatch.setattr(calibration_agent, "CHANGE_HISTORY_FILE", mem / "change_history.json")
    monkeypatch.setattr(calibration_agent, "NOTES_FILE", mem / "notes.md")
    monkeypatch.setattr(calibration_agent, "BENCHMARKS_FILE", mem / "benchmarks.json")
    monkeypatch.setattr(calibration_agent, "CALIBRATION_CANDIDATES_FILE", tmp_path / "calibration_candidates.json")
    monkeypatch.setattr(calibration_agent, "gather_audit_data", lambda: {
        "run_count": 4, "date_range": {"first": "2026-11-21", "last": "2026-12-04"},
        "noise_to_signal": {}, "run_ids": []})
    monkeypatch.setattr(calibration_agent, "compact_notes", lambda api_key: False)
    monkeypatch.setattr(calibration_agent, "gather_feedback_audit", lambda: None)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    return tmp_path


def _stub_result() -> dict:
    return {
        "analysis": "a",
        "proposed_changes": [
            {"knob": "limits.min_claude_score", "new_value": 28, "rationale": "r1",
             "target_metric": "grade", "linked_issue": "floor-drift"},
            {"knob": "limits.haiku_scrub_floor", "new_value": 16, "rationale": "bad metric",
             "target_metric": "vibes", "linked_issue": None},
            {"knob": "scoring_weights.general.w_quality", "new_value": 0.25, "rationale": "w",
             "target_metric": "grade", "linked_issue": None},
            {"knob": "feed_slots.max_slots.news", "new_value": 12, "rationale": "r2",
             "target_metric": "cost_usd", "linked_issue": None, "extra": "dropped"},
        ],
        "proposed_keyword_changes": [
            {"knob": "podcast.schedule.saturday.anti_keywords", "additions": ["stray word"],
             "rationale": "k"}],
        "issue_updates": [],
        "human_recommendations": ["look at prompts"],
    }


def test_calibration_run_returns_candidates_and_writes_no_config(cal_tmp, monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(calibration_agent, "call_claude_with_memory",
                        lambda s, u, k: (calls.append((s, u)), (_stub_result(), None))[1])
    before = _config_digest()
    calibration_agent._run()
    assert _config_digest() == before
    assert len(calls) == 1
    out = json.loads((cal_tmp / "calibration_candidates.json").read_text())
    assert out["date"] == datetime.now(timezone.utc).date().isoformat()
    assert out["candidates"] == [
        {"knob": "limits.min_claude_score", "new_value": 28, "rationale": "r1",
         "target_metric": "grade", "linked_issue": "floor-drift"},
        {"knob": "feed_slots.max_slots.news", "new_value": 12, "rationale": "r2",
         "target_metric": "cost_usd", "linked_issue": None},
    ]
    log = (cal_tmp / "CALIBRATION_LOG.md").read_text()
    assert "stray word" in log and "look at prompts" in log
    history = json.loads((cal_tmp / "calibration_memory" / "change_history.json").read_text())
    assert history["changes"] == []


def test_calibration_failure_writes_empty_candidates(cal_tmp, monkeypatch) -> None:
    monkeypatch.setattr(calibration_agent, "call_claude_with_memory", lambda s, u, k: (None, "boom"))
    before = _config_digest()
    calibration_agent._run()
    assert _config_digest() == before
    assert json.loads((cal_tmp / "calibration_candidates.json").read_text())["candidates"] == []


def test_calibration_prompt_names_tunables_and_target_metric() -> None:
    system, user = calibration_agent.build_audit_prompt(
        {}, {}, {}, config_loader.load_calibration_bounds(), "interests")
    assert "calibration_bounds" not in system + user
    assert "evolution/tunables.yaml" in user
    for metric in ("grade", "failed_nights", "cost_usd", "repair_minutes"):
        assert metric in system
    assert "target_metric" in system and "linked_issue" in system


def test_calibration_never_applies() -> None:
    src = (ROOT / "calibration_agent.py").read_text()
    assert not hasattr(calibration_agent, "apply_bounded_adjustments")
    assert "CALIBRATION_DRY_RUN" not in src
    assert calibration_agent.TARGET_METRICS == ("grade", "failed_nights", "cost_usd", "repair_minutes")


# --- discovery: candidates, never feeds.opml -----------------------------------------

def test_auto_add_writes_candidates_and_never_touches_opml(tmp_path, monkeypatch) -> None:
    opml = (ROOT / "feeds.opml").read_text()
    (tmp_path / "feeds.opml").write_text(opml)
    existing = "https://www.aljazeera.com/xml/rss/all.xml"
    report = {"recommended_feeds": 4, "min_score_threshold": 50, "categories": {
        "science": {"count": 4, "feeds": [
            {"title": "Hi", "url": "https://hi.example/feed", "html_url": "https://hi.example",
             "average_score": 80.0, "sample_articles": 3, "reason": "r"},
            {"title": "Mid", "url": "https://mid.example/feed", "average_score": 66.0,
             "sample_articles": 3, "reason": "r"},
            {"title": "Low", "url": "https://low.example/feed", "average_score": 50.0,
             "sample_articles": 3, "reason": "r"},
            {"title": "Known", "url": existing, "average_score": 90.0, "sample_articles": 3,
             "reason": "r"},
            {"title": "Comments", "url": "https://blog.example/comments/feed/",
             "average_score": 90.0, "sample_articles": 3, "reason": "r"},
        ]}}}
    (tmp_path / "feed_discovery_report.json").write_text(json.dumps(report))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["integrate_discoveries.py", "--auto-add-threshold", "65",
                                      "--summary-file", "summary.md", "--actions-file", "actions.json"])
    integrate_discoveries.main()
    assert (tmp_path / "feeds.opml").read_text() == opml
    cands = json.loads((tmp_path / "evolution" / "source_candidates.json").read_text())
    assert cands == [
        {"xmlUrl": "https://hi.example/feed", "title": "Hi", "score": 80.0, "htmlUrl": "https://hi.example"},
        {"xmlUrl": "https://mid.example/feed", "title": "Mid", "score": 66.0, "htmlUrl": ""},
    ]
    assert json.loads((tmp_path / "actions.json").read_text()) == []
    assert "source_candidates.json" in (tmp_path / "summary.md").read_text()


# --- workflow ---------------------------------------------------------------------

def _jobs() -> dict:
    return yaml.safe_load((ROOT / ".github/workflows/weekly-maintenance.yml").read_text())["jobs"]


def _runs(job: dict) -> str:
    return "\n".join(s.get("run", "") for s in job["steps"])


def test_weekly_maintenance_never_commits_config_or_merges() -> None:
    text = (ROOT / ".github/workflows/weekly-maintenance.yml").read_text()
    assert "gh pr merge" not in text
    assert "git add config/" not in text and "git add -A config" not in text
    assert "CALIBRATION_DRY_RUN" not in text and "calibration_dry_run" not in text
    jobs = _jobs()
    disc = _runs(jobs["discovery"])
    assert "git add evolution/source_candidates.json" in disc
    assert "feeds.opml" not in disc
    assert "git_push_retry.sh main" in disc
    assert not any("create-pull-request" in str(s.get("uses", "")) for s in jobs["discovery"]["steps"])
    cal = _runs(jobs["calibration"])
    assert "git add evolution/calibration_candidates.json calibration_memory/ CALIBRATION_LOG.md" in cal
    assert "config/" not in cal.split("git add", 1)[1].split("\n", 1)[0]


def test_compacted_log_line_keeps_candidates(cal_tmp, monkeypatch) -> None:
    monkeypatch.setattr(calibration_agent, "call_claude_with_memory", lambda s, u, k: (_stub_result(), None))
    calibration_agent._run()
    text = (cal_tmp / "CALIBRATION_LOG.md").read_text()
    later = datetime(2027, 6, 1, tzinfo=timezone.utc)
    compact = calibration_agent.compact_calibration_log(text, later)
    assert "proposed `limits.min_claude_score` → 28 (grade); `feed_slots.max_slots.news` → 12 (cost_usd)" in compact
