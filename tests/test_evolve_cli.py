"""Tests for the evolution proposer and CLI. Every file lives in tmp_path; network and
Anthropic are fakes."""
import json
import subprocess
from dataclasses import asdict
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

import pytest

from evolution import evolve as ev

TODAY = date(2026, 12, 5)
TUNABLES_YAML = """tunables:
  - {id: retries, file: config/limits.json, path: [tunables, retries], type: int, min: 2, max: 5,
     max_step: 1, max_drift: 2, anchor: 3, direction: both, cost_when_raised: none}
  - {id: searches, file: config/limits.json, path: [tunables, searches], type: int, min: 4, max: 20,
     max_step: 4, max_drift: 8, anchor: 12, direction: both, cost_when_raised: up}
"""


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True).stdout


def _days(first: str, last: str):
    d = date.fromisoformat(first)
    while d <= date.fromisoformat(last):
        yield d
        d += timedelta(days=1)


def run_at(d: date, hh: int = 6, mm: int = 0, conclusion: str = "success",
           minutes: int = 20) -> dict:
    """One generate-feed.yml run row as `gh api` gives it, started at hh:mm UTC on d."""
    start = datetime.combine(d, time(hh, mm), tzinfo=timezone.utc)
    end = start + timedelta(minutes=minutes)
    return {"created_at": start.strftime("%Y-%m-%dT%H:%M:%SZ"), "conclusion": conclusion,
            "updated_at": end.strftime("%Y-%m-%dT%H:%M:%SZ")}


def make_runs(first: str = "2026-11-01", last: str = "2026-12-04") -> list[dict]:
    return [run_at(d) for d in _days(first, last)]


def make_feed_log(first: str = "2026-11-01", last: str = "2026-12-04", cost: float = 0.5) -> str:
    """Nights first..last (UTC dates): each logged under the Pacific evening before."""
    parts = ["# Feed Generation Log\n\n_Auto-updated._\n\n"]
    for d in sorted(_days(first, last), reverse=True):
        d -= timedelta(days=1)  # 10:14 PM Pacific on d-1 is 06:14 UTC on d
        parts.append(f"## {d.isoformat()} ({d.strftime('%A')})\n\n"
                     "#### 🔧 Manual Run (10:14 PM Pacific)\n"
                     f"- API calls: Claude:82 · 938,204 Claude tokens · est. cost ${cost:.4f}\n\n\n---\n\n")
    return "".join(parts)


def make_podcast_index(first: str = "2026-11-01", last: str = "2026-12-04",
                       cost: float = 0.5) -> list[dict]:
    return [{"date": d.isoformat(), "metrics": {"cost_usd": cost}, "summary": {"level": "ok"}}
            for d in _days(first, last)]


def make_grades(first: str, last: str, grade: float = 4.0, overrides: dict | None = None) -> str:
    rows = []
    for d in _days(first, last):
        g = (overrides or {}).get(d.isoformat(), grade)
        rows.append(json.dumps({"date": d.isoformat(), "grade": g, "grader": "h", "rubric_hash": "r",
                                "source": "nightly"}))
    return "\n".join(rows) + "\n"


class Net:
    """Fake network: sibling ledger, grades and the podcast's review index by URL."""

    def __init__(self) -> None:
        self.text = {ev.SIBLING_LEDGER_URL: "",
                     ev.GRADES_URL: make_grades("2026-11-01", "2026-12-04"),
                     ev.PODCAST_INDEX_URL: json.dumps(make_podcast_index())}

    def __call__(self, url: str, timeout: float = 15.0) -> str | None:
        return self.text.get(url, "")


def runs_path(root: Path) -> Path:
    return root.parent / "runs.json"


@pytest.fixture
def net(monkeypatch) -> Net:
    n = Net()
    monkeypatch.setattr(ev, "fetch_text", n)
    return n


@pytest.fixture
def repo(tmp_path, net):
    root = tmp_path / "repo"
    (root / "config").mkdir(parents=True)
    (root / "evolution").mkdir()
    (root / "config" / "limits.json").write_text(
        json.dumps({"x": 1, "tunables": {"retries": 3, "searches": 12}}, indent=2) + "\n")
    (root / "evolution" / "tunables.yaml").write_text(TUNABLES_YAML)
    (root / "evolution" / "ledger.jsonl").write_text("")
    (root / "FEED_LOG.md").write_text(make_feed_log())
    runs_path(root).write_text(json.dumps(make_runs()))
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.email", "t@t")
    git(root, "config", "user.name", "t")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "init")
    cands(root, ("retries", 4))
    return root


def cands(root: Path, *picks: tuple, made: str = "2026-12-05") -> None:
    """Write calibration_candidates.json: ranked (knob, new_value[, target_metric])."""
    rows = [{"knob": k[0], "new_value": k[1], "rationale": "h",
             "target_metric": k[2] if len(k) > 2 else "grade", "linked_issue": None} for k in picks]
    (root / "evolution" / "calibration_candidates.json").write_text(
        json.dumps({"date": made, "candidates": rows}))


def tunables():
    return [
        {"id": "a", "file": "c.json", "path": ["t", "a"], "type": "int", "min": 2, "max": 5,
         "max_step": 1, "max_drift": 1, "anchor": 3, "direction": "both", "cost_when_raised": "none"},
    ]


def ledger(root: Path) -> list[dict]:
    return ev.read_ledger((root / "evolution" / "ledger.jsonl").read_text())


def test_trailing_spend_unknown_podcast_uses_25():
    spans = ev.feed_log_spans(make_feed_log("2026-11-20", "2026-12-04", cost=1.0))  # 15 nights
    assert ev.trailing_spend(spans, None, TODAY) == pytest.approx(40.0)
    assert ev.trailing_spend(spans, 5.0, TODAY) == pytest.approx(20.0)
    old = ev.feed_log_spans(make_feed_log("2026-09-01", "2026-09-10", cost=1.0))
    assert ev.trailing_spend(old, 0.0, TODAY) == 0.0
    assert ev.trailing_spend(None, 0.0, TODAY) == ev.UNKNOWN_FEED_COST_USD  # no FEED_LOG.md


def test_podcast_cost_30d_reads_index_and_fails_to_none(net):
    assert ev._podcast_cost_30d(TODAY) == pytest.approx(29 * 0.5)  # dates after 11-05
    for bad in (None, "", "{not json", json.dumps({"a": 1}), json.dumps([]),
                json.dumps([{"date": "2026-12-01", "metrics": {"cost_usd": "x"}}])):
        net.text[ev.PODCAST_INDEX_URL] = bad
        assert ev._podcast_cost_30d(TODAY) is None
    net.text[ev.PODCAST_INDEX_URL] = None
    # unreadable podcast cost counts as $25: the feed's 29 nights x $0.5 + 25
    spans = ev.feed_log_spans(make_feed_log())
    assert ev.trailing_spend(spans, ev._podcast_cost_30d(TODAY), TODAY) == pytest.approx(39.5)


def test_effective_from_is_next_pacific_day():
    assert ev.effective_from(datetime(2026, 12, 5, 15, 0, tzinfo=timezone.utc)) == "2026-12-06"
    # 03:00 UTC Dec 6 is still Dec 5 evening in Pacific
    assert ev.effective_from(datetime(2026, 12, 6, 3, 0, tzinfo=timezone.utc)) == "2026-12-06"


def test_propose_writes_blocked_when_locked(repo, net):
    sib = json.dumps({"change_id": "pod-1", "event": "merged", "at": "2026-12-01T00:00:00+00:00"})
    net.text[ev.SIBLING_LEDGER_URL] = sib
    assert ev.propose("live", repo, today=TODAY, runs_json=runs_path(repo)) == 0
    rows = ledger(repo)
    assert rows[-1]["event"] == "blocked" and "pod-1" in rows[-1]["reason"]
    assert git(repo, "branch", "--list", "auto-tune/*").strip() == ""


def test_propose_blocked_when_sibling_unreachable(repo, net, capsys):
    net.text[ev.SIBLING_LEDGER_URL] = None
    ev.propose("live", repo, today=TODAY, runs_json=runs_path(repo))
    assert ledger(repo)[-1]["event"] == "blocked"
    assert capsys.readouterr().out.strip().splitlines()[-1] == "NONE"


def test_propose_shadow_writes_shadow_row_and_config_only_branch(repo, capsys):
    ev.propose("shadow", repo, today=TODAY, runs_json=runs_path(repo))
    out = capsys.readouterr().out.strip().splitlines()
    assert out[-1] == "auto-tune/retries-2026-12-05"
    row = ledger(repo)[-1]
    assert row["event"] == "shadow" and row["change_id"] == "retries-2026-12-05"
    assert row["effective_from"] == "2026-12-06" and row["baseline"]["grade_mean"] == 4.0
    assert git(repo, "diff", "--name-only", "main...auto-tune/retries-2026-12-05").split() == [
        "config/limits.json"]
    assert json.loads(git(repo, "show", "auto-tune/retries-2026-12-05:config/limits.json"))[
        "tunables"]["retries"] == 4
    assert git(repo, "rev-parse", "--abbrev-ref", "HEAD").strip() == "main"
    assert json.loads((repo / "config" / "limits.json").read_text())["tunables"]["retries"] == 3
    assert not (repo / "evolution" / "cross_repo.json").exists()
    body = git(repo, "log", "-1", "--format=%b", "auto-tune/retries-2026-12-05")
    assert "EVOLUTION_MODE: shadow" in body and "Hypothesis: h" in body
    # the shadow row holds the lock
    assert ev.lock_held(ledger(repo), "", 0)[0] is True


def test_propose_live_writes_proposed(repo):
    cands(repo, ("retries", 2))
    ev.propose("live", repo, today=TODAY, runs_json=runs_path(repo))
    assert ledger(repo)[-1]["event"] == "proposed"


def test_propose_no_proposal_is_blocked(repo, capsys):
    cands(repo, ("retries", 99))
    ev.propose("live", repo, today=TODAY, runs_json=runs_path(repo))
    assert ledger(repo)[-1]["event"] == "blocked"
    assert ledger(repo)[-1]["reason"] == "no legal candidate"
    assert capsys.readouterr().out.strip().splitlines()[-1] == "NONE"


def test_record_merge_freezes_baseline(repo, capsys):
    ev.propose("live", repo, today=TODAY, runs_json=runs_path(repo))
    merged = datetime(2026, 12, 5, 15, 0, tzinfo=timezone.utc)
    assert ev.record_merge(repo, "retries-2026-12-05", "abc123", merged, today=TODAY, runs_json=runs_path(repo)) == 0
    row = ledger(repo)[-1]
    assert row["event"] == "merged" and row["sha"] == "abc123"
    assert row["effective_from"] == "2026-12-06"
    assert row["baseline"]["dates"][-1] == "2026-12-04" and row["baseline"]["grade_mean"] == 4.0
    assert ev.record_merge(repo, "nope", "x", merged, today=TODAY, runs_json=runs_path(repo)) == 1


def _merged_row(root: Path, eff="2026-11-20", event="merged", baseline=True):
    b = ev.build_baseline(ev.nights_from(
        ev._read_grades(), ev._read_index(root, runs_path(root)), "2026-11-10", "2026-11-19"), eff)
    ev.append_event(root / "evolution" / "ledger.jsonl", {
        "change_id": "retries-x", "repo": "feed", "event": event, "tunable": "retries",
        "old": 3, "new": 4, "sha": "deadbeef", "effective_from": eff,
        "baseline": asdict(b) if baseline else None})


def test_evaluate_shadow_closes_after_window(repo, net, capsys):
    _merged_row(repo, eff="2026-11-27", event="shadow")  # 8 nights elapsed by yesterday
    net.text[ev.GRADES_URL] = (make_grades("2026-11-01", "2026-12-04", overrides={"2026-11-28": 4.0}))
    ev.evaluate_cmd("shadow", repo, today=TODAY, runs_json=runs_path(repo))
    closed = [r for r in ledger(repo) if r["event"] == "shadow-closed"]
    assert len(closed) == 1 and closed[0]["outcome"] in ("would_keep", "would_revert")
    assert ev.live_change(ledger(repo)) is None


def test_evaluate_never_uses_today_as_end(repo, monkeypatch):
    _merged_row(repo, eff="2026-11-20")
    seen = {}
    real = ev.nights_from

    def spy(grades, index, start, end, source_pref="nightly"):
        seen.setdefault("ends", []).append(end)
        return real(grades, index, start, end, source_pref)
    monkeypatch.setattr(ev, "nights_from", spy)
    ev.evaluate_cmd("live", repo, today=TODAY, runs_json=runs_path(repo))
    assert seen["ends"] and all(e < TODAY.isoformat() for e in seen["ends"])


def test_live_revert_prints_revert_line(repo, net, capsys):
    _merged_row(repo, eff="2026-11-20")
    bad = {f"2026-11-{d}": 1.0 for d in (20, 21, 22, 23)}
    net.text[ev.GRADES_URL] = (make_grades("2026-11-01", "2026-12-04", overrides=bad))
    ev.evaluate_cmd("live", repo, today=TODAY, runs_json=runs_path(repo))
    assert capsys.readouterr().out.strip().splitlines()[-1] == "REVERT retries-x deadbeef"
    assert ledger(repo)[-1]["event"] == "reverted" and ledger(repo)[-1]["outcome"] == "revert"
    assert ev.live_change(ledger(repo)) is None


def test_live_keep_and_inconclusive(repo, capsys):
    _merged_row(repo, eff="2026-11-20")
    ev.evaluate_cmd("live", repo, today=TODAY, runs_json=runs_path(repo))
    assert ledger(repo)[-1]["event"] == "kept"
    assert capsys.readouterr().out.strip().splitlines()[-1] == "OK"


def test_live_missing_baseline_reverts(repo, capsys):
    _merged_row(repo, eff="2026-11-20", baseline=False)
    ev.evaluate_cmd("live", repo, today=TODAY, runs_json=runs_path(repo))
    assert ledger(repo)[-1]["outcome"] == "inconclusive"
    assert capsys.readouterr().out.strip().splitlines()[-1].startswith("REVERT retries-x")


def test_live_pending_written_once_per_day(repo):
    _merged_row(repo, eff="2026-12-02")
    ev.evaluate_cmd("live", repo, today=TODAY, runs_json=runs_path(repo))
    ev.evaluate_cmd("live", repo, today=TODAY, runs_json=runs_path(repo))
    ev_rows = [r for r in ledger(repo) if r["event"] == "evaluated"]
    assert len(ev_rows) == 1 and ev_rows[0]["outcome"] == "pending"


def test_noise_rows_use_evaluated_and_never_hold_lock(repo):
    ev.evaluate_cmd("shadow", repo, today=TODAY, runs_json=runs_path(repo))
    ev.evaluate_cmd("shadow", repo, today=TODAY, runs_json=runs_path(repo))
    rows = ledger(repo)
    assert [r["change_id"] for r in rows] == ["noise-2026-12-05"]
    assert rows[0]["event"] == "evaluated" and rows[0]["effective_from"] == "2026-11-28"
    assert rows[0]["outcome"] in ("would_keep", "would_revert", "would_pending")
    assert ev.live_change(rows) is None
    assert ev.lock_held(rows, "", 0)[0] is False


def test_noise_baseline_never_before_index_start(repo):
    runs_path(repo).write_text(json.dumps(make_runs("2026-11-27")))
    ev.evaluate_cmd("shadow", repo, today=TODAY, runs_json=runs_path(repo))
    assert ledger(repo)[-1]["outcome"] == "inconclusive"  # < 5 baseline nights exist


def _branch_with(repo: Path, value: int, name="feat") -> None:
    git(repo, "checkout", "-q", "-b", name)
    cfg = json.loads((repo / "config" / "limits.json").read_text())
    cfg["tunables"]["retries"] = value
    (repo / "config" / "limits.json").write_text(json.dumps(cfg, indent=2) + "\n")
    git(repo, "commit", "-qam", "change")


def test_check_exit_codes(repo, capsys):
    _branch_with(repo, 4)
    assert ev.check_cmd(repo, "main", today=TODAY) == 0
    git(repo, "checkout", "-q", "main")
    git(repo, "branch", "-q", "-D", "feat")
    _branch_with(repo, 5)  # step of 2 > max_step
    assert ev.check_cmd(repo, "main", today=TODAY) == 1
    assert "max_step" in capsys.readouterr().out


def test_check_fails_on_empty_diff_and_protected(repo, capsys):
    git(repo, "checkout", "-q", "-b", "feat")
    (repo / "evolution" / "tunables.yaml").write_text(TUNABLES_YAML + "# x\n")
    git(repo, "commit", "-qam", "touch")
    assert ev.check_cmd(repo, "main", today=TODAY) == 1
    assert "protected" in capsys.readouterr().out


def test_check_revert_exact_inverse(repo, capsys):
    _branch_with(repo, 4)
    git(repo, "checkout", "-q", "main")
    git(repo, "merge", "-q", "--ff-only", "feat")
    sha = git(repo, "rev-parse", "HEAD").strip()
    ev.append_event(repo / "evolution" / "ledger.jsonl", {
        "change_id": "retries-x", "repo": "feed", "event": "merged", "sha": sha})
    git(repo, "checkout", "-q", "-b", "rev")
    git(repo, "revert", "--no-edit", "HEAD")
    assert ev.check_revert_cmd(repo, "retries-x", "main") == 0
    # a different edit is not the inverse
    git(repo, "reset", "-q", "--hard", "main")
    cfg = json.loads((repo / "config" / "limits.json").read_text())
    cfg["tunables"]["retries"] = 2
    (repo / "config" / "limits.json").write_text(json.dumps(cfg, indent=2) + "\n")
    git(repo, "commit", "-qam", "other")
    assert ev.check_revert_cmd(repo, "retries-x", "main") == 1


def test_summary_mentions_target_and_cap(repo, monkeypatch, capsys):
    ev.evaluate_cmd("shadow", repo, today=TODAY, runs_json=runs_path(repo))
    capsys.readouterr()
    monkeypatch.setattr(ev, "fetch_text", lambda url, timeout=15.0: None)
    assert ev.summary_cmd(repo, 7, today=TODAY, runs_json=runs_path(repo)) == 0
    out = capsys.readouterr().out
    assert "$25" in out and "$35" in out and "unreachable" in out and "would_keep" in out


def test_main_dispatch(repo, monkeypatch, capsys):
    assert ev.main(["summary", "--days", "3"], root=repo) == 0
    assert "Evolution summary" in capsys.readouterr().out


def test_propose_dirty_tree_blocks_and_keeps_uncommitted_row(repo, capsys):
    p = repo / "evolution" / "ledger.jsonl"
    ev.append_event(p, {"change_id": "prior", "repo": "feed", "event": "kept"})
    ev.propose("live", repo, today=TODAY, runs_json=runs_path(repo))
    rows = ledger(repo)
    assert rows[0]["change_id"] == "prior"
    assert rows[-1]["event"] == "blocked" and rows[-1]["reason"] == "dirty tree"
    assert capsys.readouterr().out.strip().splitlines()[-1] == "NONE"
    assert git(repo, "branch", "--list", "auto-tune/*").strip() == ""


def test_propose_rechecks_lock_after_proposer(repo, net, monkeypatch, capsys):
    calls = []
    live = json.dumps({"change_id": "pod-1", "event": "merged", "at": "2026-12-01T00:00:00+00:00"})

    def fetch(url, timeout=15.0):
        if url != ev.SIBLING_LEDGER_URL:
            return net(url)
        calls.append(url)
        return "" if len(calls) == 1 else live
    monkeypatch.setattr(ev, "fetch_text", fetch)
    ev.propose("live", repo, today=TODAY, runs_json=runs_path(repo))
    assert len(calls) == 2
    assert ledger(repo)[-1]["reason"] == "lock taken during proposal"
    assert capsys.readouterr().out.strip().splitlines()[-1] == "NONE"
    assert git(repo, "branch", "--list", "auto-tune/*").strip() == ""


def test_shadow_pending_at_day_seven_is_would_pending(repo, net):
    net.text[ev.GRADES_URL] = (make_grades("2026-11-01", "2026-12-01"))
    _merged_row(repo, eff="2026-11-28", event="shadow")
    ev.evaluate_cmd("live", repo, today=TODAY, runs_json=runs_path(repo))
    closed = [r for r in ledger(repo) if r["event"] == "shadow-closed"]
    assert len(closed) == 1 and closed[0]["outcome"] == "would_pending"
    assert closed[0]["reason"]


def test_summary_counts_would_pending(repo, capsys):
    ev.append_event(repo / "evolution" / "ledger.jsonl", {
        "change_id": "noise-2026-12-04", "repo": "feed", "event": "evaluated",
        "outcome": "would_pending", "at": "2026-12-04T12:00:00+00:00"})
    ev.summary_cmd(repo, 7, today=TODAY, runs_json=runs_path(repo))
    assert "would_pending: 1" in capsys.readouterr().out


def test_noise_row_with_missing_ledger_file(repo):
    (repo / "evolution" / "ledger.jsonl").unlink()
    ev.evaluate_cmd("shadow", repo, today=TODAY, runs_json=runs_path(repo))
    assert ledger(repo)[-1]["change_id"] == "noise-2026-12-05"


def test_propose_config_write_oserror_returns_to_main_and_blocks(repo, monkeypatch, capsys):
    real = ev.atomic_write_text

    def flaky(path, text):
        if Path(path).name == "limits.json":
            raise OSError("disk full")
        return real(path, text)
    monkeypatch.setattr(ev, "atomic_write_text", flaky)
    assert ev.propose("live", repo, today=TODAY, runs_json=runs_path(repo)) == 0
    assert git(repo, "rev-parse", "--abbrev-ref", "HEAD").strip() == "main"
    rows = ledger(repo)
    assert rows[-1]["event"] == "blocked" and "disk full" in rows[-1]["reason"]
    assert capsys.readouterr().out.strip().splitlines()[-1] == "NONE"
    assert json.loads((repo / "config" / "limits.json").read_text())["tunables"]["retries"] == 3


def test_summary_counts_real_pending_noise_row(repo, net, capsys):
    # Two ungraded nights in the noise window: 5 graded by day 7 -> pending.
    grades = make_grades("2026-11-01", "2026-12-04")
    keep = [ln for ln in grades.splitlines()
            if '"2026-12-01"' not in ln and '"2026-12-02"' not in ln]
    net.text[ev.GRADES_URL] = ("\n".join(keep) + "\n")
    ev.evaluate_cmd("shadow", repo, today=TODAY, runs_json=runs_path(repo))
    assert ledger(repo)[-1]["change_id"] == "noise-2026-12-05"
    capsys.readouterr()
    ev.summary_cmd(repo, 7, today=TODAY, runs_json=runs_path(repo))
    assert "would_pending: 1" in capsys.readouterr().out


def test_summary_counts_real_inconclusive_noise_row(repo, capsys):
    runs_path(repo).write_text(json.dumps(make_runs("2026-11-27")))
    ev.evaluate_cmd("shadow", repo, today=TODAY, runs_json=runs_path(repo))
    capsys.readouterr()
    ev.summary_cmd(repo, 7, today=TODAY, runs_json=runs_path(repo))
    assert "inconclusive: 1" in capsys.readouterr().out


# --- Feed adapters: generate-feed.yml runs and FEED_LOG.md -> synthetic review index ---

def test_feed_log_spans_attribute_cost_to_utc_night():
    text = (
        "# Feed Generation Log\n\n"
        "## 2026-12-03 (Thursday)\n\n#### 🔧 Manual Run (10:14 PM Pacific)\n"
        "- API calls: Claude:82 · est. cost $0.2000\n\n#### 🔧 Manual Run (11:30 PM Pacific)\n"
        "- API calls: Claude:10 · est. cost $0.0500\n\n"
        "#### 🌅 4:30 AM Pacific (4:31 AM Pacific)\n- API calls: Claude:5 · est. cost $0.0100\n\n---\n\n"
        "## 2026-12-02 (Wednesday)\n\n#### 🔧 Manual Run (10:16 PM Pacific)\n"
        "- Fetched **2020**\n\n---\n\n"
        "## Week of 2026-11-25–2026-11-25\n- 1 runs\n- API calls: Claude:82 · est. cost $0.1926.\n\n---\n\n"
        "## Week of 2026-11-10–2026-11-16\n- 7 runs\n- API calls: Claude:500 · est. cost $1.4000\n"
    )
    spans = ev.feed_log_spans(text)
    # evening Pacific runs are the next UTC night (the episode they feed); 4:31 AM stays on 12-03
    costs = ev.feed_night_costs(spans)
    assert costs == {"2026-12-04": pytest.approx(0.25), "2026-12-03": pytest.approx(0.01),
                     "2026-11-26": pytest.approx(0.1926)}  # time-less fold: +1 day
    assert ("2026-11-11", "2026-11-17", pytest.approx(1.4)) in spans  # multi-day fold shifted too
    assert ev.feed_cost_30d(spans, date(2026, 12, 5)) == pytest.approx(0.26 + 0.1926 + 1.4)
    assert ev.feed_cost_30d(spans, date(2026, 12, 20)) == pytest.approx(0.26 + 0.1926)


def test_feed_log_cost_regex_needs_digits():
    spans = ev.feed_log_spans("## 2026-12-03 (Thursday)\n#### Run (10:00 PM Pacific)\n"
                              "- est. cost $.\n- est. cost $0.30.\n")
    assert ev.feed_night_costs(spans) == {"2026-12-04": pytest.approx(0.30)}


def test_runs_index_dates_by_utc_and_repairs():
    d = date(2026, 12, 1)
    runs = [
        run_at(d),                                               # 12-01 clean
        run_at(d + timedelta(days=1), 6, 0, "failure"),          # 12-02 primary fails ...
        run_at(d + timedelta(days=1), 7, 0, "success"),          # ... 07:00 rung repairs it
        run_at(d + timedelta(days=2), 6, 0, "failure"),          # 12-03 fails, backstop too
        run_at(d + timedelta(days=2), 10, 0, "failure"),
        # 12-04: no run at all
        run_at(d + timedelta(days=4), 6, 0, "cancelled"),        # 12-05 superseded, then ok
        run_at(d + timedelta(days=4), 6, 5, "success"),
    ]
    spans = [("2026-12-01", "2026-12-01", 0.2), ("2026-12-02", "2026-12-02", 0.3)]
    idx = {e["date"]: e for e in ev.runs_index(runs, spans)}
    assert sorted(idx) == ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-05"]
    assert [idx[k]["failed"] for k in sorted(idx)] == [False, False, True, True, False]
    assert idx["2026-12-02"]["metrics"] == {"cost_usd": 0.3, "repair_minutes": 80.0}
    assert idx["2026-12-01"]["metrics"] == {"cost_usd": 0.2, "repair_minutes": 0.0}  # clean
    assert idx["2026-12-03"]["metrics"]["repair_minutes"] is None  # never repaired
    assert idx["2026-12-04"]["metrics"]["repair_minutes"] is None
    assert idx["2026-12-05"]["metrics"]["repair_minutes"] == 0.0  # a cancel is not a failure
    nights = ev.nights_from([], ev.runs_index(runs, spans), "2026-12-01", "2026-12-06")
    assert [n.failed for n in nights] == [False, False, True, True, False, True]
    assert nights[1].repair_minutes == 80.0 and nights[0].cost_usd == 0.2


def test_backstop_repair_is_same_night():
    # PDT: the 06:00 UTC primary fails, the 10:00 UTC backstop succeeds: one night, repaired.
    d = date(2026, 7, 10)
    idx = ev.runs_index([run_at(d, 6, 0, "failure"), run_at(d, 10, 0, "success", minutes=30)], [])
    assert len(idx) == 1 and idx[0]["date"] == "2026-07-10" and not idx[0]["failed"]
    assert idx[0]["metrics"]["repair_minutes"] == 270.0


def test_clean_nights_feed_the_repair_baseline(repo):
    idx = ev._read_index(repo, runs_path(repo))
    grades = ev._read_grades()
    b = ev._baseline_for(idx, grades, "2026-11-20", "2026-11-19")
    assert b is not None and b.repair_median == 0.0


def test_runs_index_accepts_gh_api_envelope(repo):
    runs_path(repo).write_text(json.dumps({"total_count": 1, "workflow_runs": make_runs()}))
    idx = ev._read_index(repo, runs_path(repo))
    assert idx and idx[-1]["date"] == "2026-12-04" and idx[-1]["metrics"]["cost_usd"] == 0.5


def test_read_index_unavailable_is_none(repo):
    assert ev._read_index(repo, None) is None
    assert ev._read_index(repo, repo / "nope.json") is None
    for empty in ([], {"workflow_runs": []}, [{"created_at": "garbage"}]):
        runs_path(repo).write_text(json.dumps(empty))
        assert ev._read_index(repo, runs_path(repo)) is None
    runs_path(repo).write_text("{broken")
    assert ev._read_index(repo, runs_path(repo)) is None


def _tree(repo: Path) -> str:
    return git(repo, "status", "--porcelain", "--untracked-files=all")


def test_evaluate_without_runs_json_writes_nothing(repo, capsys):
    _merged_row(repo, eff="2026-11-28")
    before = (repo / "evolution" / "ledger.jsonl").read_text()
    assert ev.evaluate_cmd("live", repo, today=TODAY, runs_json=None) == 0
    assert ev.evaluate_cmd("shadow", repo, today=TODAY, runs_json=None) == 0
    assert (repo / "evolution" / "ledger.jsonl").read_text() == before
    assert capsys.readouterr().out.strip().splitlines()[-1] == "OK"


def test_no_data_reverts_merged_change_after_inconclusive_days(repo, net, capsys):
    _merged_row(repo, eff="2026-11-27")  # day 8 by yesterday: not yet
    net.text[ev.GRADES_URL] = None
    before = (repo / "evolution" / "ledger.jsonl").read_text()
    ev.evaluate_cmd("live", repo, today=TODAY, runs_json=runs_path(repo))
    assert (repo / "evolution" / "ledger.jsonl").read_text() == before
    assert capsys.readouterr().out.strip().splitlines()[-1] == "OK"
    ev.evaluate_cmd("shadow", repo, today=date(2026, 12, 7), runs_json=None)  # day 10
    row = ledger(repo)[-1]
    assert row["event"] == "reverted" and row["outcome"] == "inconclusive"
    assert row["reason"] == "no data" and row["repo"] == "feed"
    assert capsys.readouterr().out.strip().splitlines()[-1] == "REVERT retries-x deadbeef"
    assert ev.live_change(ledger(repo)) is None
    assert not any(r["change_id"].startswith("noise-") for r in ledger(repo))


def test_no_data_closes_stale_shadow_change(repo, net, capsys):
    _merged_row(repo, eff="2026-11-20", event="shadow")
    net.text[ev.GRADES_URL] = None
    ev.evaluate_cmd("shadow", repo, today=TODAY, runs_json=runs_path(repo))
    row = ledger(repo)[-1]
    assert row["event"] == "shadow-closed" and row["outcome"] == "would_revert"
    assert row["reason"] == "no data"
    assert capsys.readouterr().out.strip().splitlines()[-1] == "OK"


def test_evaluate_with_unreadable_grades_writes_nothing(repo, net, capsys):
    _merged_row(repo, eff="2026-11-28")  # day 7: short of the no-data revert
    before = (repo / "evolution" / "ledger.jsonl").read_text()
    for bad in (None, "", "{broken"):
        net.text[ev.GRADES_URL] = bad
        assert ev.evaluate_cmd("live", repo, today=TODAY, runs_json=runs_path(repo)) == 0
        assert capsys.readouterr().out.strip().splitlines()[-1] == "OK"
    assert (repo / "evolution" / "ledger.jsonl").read_text() == before


def test_propose_without_data_writes_nothing(repo, net, capsys):
    before = _tree(repo)
    assert ev.propose("live", repo, today=TODAY, runs_json=None) == 0
    assert capsys.readouterr().out.strip().splitlines()[-1] == "NONE"
    net.text[ev.GRADES_URL] = None
    assert ev.propose("live", repo, today=TODAY, runs_json=runs_path(repo)) == 0
    assert capsys.readouterr().out.strip().splitlines()[-1] == "NONE"
    assert _tree(repo) == before and ledger(repo) == []
    assert git(repo, "branch", "--list", "auto-tune/*").strip() == ""


def test_failed_feed_night_triggers_run_health_revert(repo, capsys):
    _merged_row(repo, eff="2026-11-20")
    runs = [r for r in make_runs() if not r["created_at"].startswith("2026-11-22")]  # 11-21 Pacific
    runs_path(repo).write_text(json.dumps(runs))
    ev.evaluate_cmd("live", repo, today=TODAY, runs_json=runs_path(repo))
    row = ledger(repo)[-1]
    assert row["event"] == "reverted" and "failed nights 1 > baseline 0" in row["reason"]


def test_ledger_rows_say_feed(repo):
    ev.propose("live", repo, today=TODAY, runs_json=runs_path(repo))
    ev.evaluate_cmd("shadow", repo, today=TODAY, runs_json=runs_path(repo))
    assert {r["repo"] for r in ledger(repo)} == {"feed"}


def test_main_passes_runs_json(repo, monkeypatch, capsys):
    monkeypatch.setattr(ev, "_today", lambda: TODAY)
    assert ev.main(["evaluate", "--mode", "shadow"], root=repo) == 0
    assert ledger(repo) == []  # no --runs-json: nothing written
    assert ev.main(["evaluate", "--mode", "shadow", "--runs-json", str(runs_path(repo))], root=repo) == 0
    assert ledger(repo)[-1]["change_id"] == "noise-2026-12-05"
    assert ev.main(["summary", "--runs-json", str(runs_path(repo))], root=repo) == 0
    assert "Evolution summary" in capsys.readouterr().out


def test_podcast_cost_imputes_missing_rows(net):
    idx = make_podcast_index("2026-11-20", "2026-12-04", cost=1.0)  # 15 rows in window
    for e in idx[:5]:
        del e["metrics"]["cost_usd"]
    net.text[ev.PODCAST_INDEX_URL] = json.dumps(idx)
    assert ev._podcast_cost_30d(TODAY) == pytest.approx(15.0)  # 10 carried + 5 imputed at 1.0
    for e in idx[:9]:
        e["metrics"].pop("cost_usd", None)
    net.text[ev.PODCAST_INDEX_URL] = json.dumps(idx)
    assert ev._podcast_cost_30d(TODAY) is None  # 6 carrying rows < 7
    assert ev.trailing_spend([], ev._podcast_cost_30d(TODAY), TODAY) == ev.UNKNOWN_PODCAST_COST_USD


def test_index_cost_30d_shared_rule():
    idx = make_podcast_index("2026-11-28", "2026-12-04", cost=2.0)  # exactly 7
    assert ev.index_cost_30d(idx, TODAY) == pytest.approx(14.0)
    idx.append({"date": "2026-11-27", "metrics": {}})
    assert ev.index_cost_30d(idx, TODAY) == pytest.approx(16.0)
    assert ev.index_cost_30d(idx[1:-1], TODAY) is None


# -- Task 9: propose picks from calibration candidates, then discovery sources ----------

SOURCES_YAML = """  - {id: sources.add, file: feeds.opml, path: [outline], type: opml_add, min: 0, max: 2,
     max_step: 2, max_drift: 2, anchor: 0, direction: up_only, cost_when_raised: up}
"""
OPML = """<?xml version='1.0' encoding='utf-8'?>
<opml version="2.0">
  <head><title>t</title></head>
  <body>
    <outline type="rss" text="A" title="A" xmlUrl="https://a.example/feed" htmlUrl="" />
  </body>
</opml>"""


def with_sources(repo: Path, net: Net, cost: float = 0.1) -> None:
    """Add sources.add, feeds.opml and source candidates; cheap nights so cost_up may pass."""
    (repo / "evolution" / "tunables.yaml").write_text(TUNABLES_YAML + SOURCES_YAML)
    (repo / "feeds.opml").write_text(OPML)
    (repo / "FEED_LOG.md").write_text(make_feed_log(cost=cost))
    (repo / "evolution" / "source_candidates.json").write_text(json.dumps([
        {"xmlUrl": "https://a.example/feed", "title": "A", "score": 99, "htmlUrl": ""},
        {"xmlUrl": "https://mid.example/feed", "title": "Mid & Co", "score": 70, "htmlUrl": ""},
        {"xmlUrl": "https://top.example/feed", "title": "Top", "score": 90, "htmlUrl": "https://top.example"},
        {"xmlUrl": "https://third.example/feed", "title": "Third", "score": 66, "htmlUrl": ""},
    ]))
    git(repo, "add", "-A", "evolution/tunables.yaml", "feeds.opml", "FEED_LOG.md",
        "evolution/source_candidates.json")
    git(repo, "commit", "-qm", "sources")
    net.text[ev.PODCAST_INDEX_URL] = json.dumps(make_podcast_index(cost=cost))


def test_propose_takes_first_candidate_that_passes(repo, capsys):
    cands(repo, ("retries", 99), ("searches", 8, "cost_usd"), ("retries", 4))
    ev.propose("live", repo, today=TODAY, runs_json=runs_path(repo))
    assert capsys.readouterr().out.strip().splitlines()[-1] == "auto-tune/searches-2026-12-05"
    row = ledger(repo)[-1]
    assert (row["tunable"], row["old"], row["new"]) == ("searches", 12, 8)
    assert row["target_metric"] == "cost_usd" and row["hypothesis"] == "h"


def test_propose_ignores_stale_or_unreadable_candidates(repo, capsys):
    cands(repo, ("retries", 4), made="2026-12-02")  # 3 days old
    ev.propose("live", repo, today=TODAY, runs_json=runs_path(repo))
    assert ledger(repo)[-1]["reason"] == "no legal candidate"
    git(repo, "commit", "-qam", "blocked row")  # the workflow commits each ledger row
    (repo / "evolution" / "calibration_candidates.json").write_text("{broken")
    ev.propose("live", repo, today=TODAY, runs_json=runs_path(repo))
    assert ledger(repo)[-1]["reason"] == "no legal candidate"
    git(repo, "commit", "-qam", "blocked row")
    cands(repo, ("retries", 4), made="2026-12-03")  # 2 days old: still fresh
    ev.propose("live", repo, today=TODAY, runs_json=runs_path(repo))
    assert capsys.readouterr().out.strip().splitlines()[-1] == "auto-tune/retries-2026-12-05"


def test_propose_falls_back_to_sources(repo, net, capsys):
    with_sources(repo, net)
    cands(repo, ("retries", 99))
    ev.propose("shadow", repo, today=TODAY, runs_json=runs_path(repo))
    branch = "auto-tune/sources.add-2026-12-05"
    assert capsys.readouterr().out.strip().splitlines()[-1] == branch
    assert git(repo, "diff", "--name-only", f"main...{branch}").split() == ["feeds.opml"]
    new = git(repo, "show", f"{branch}:feeds.opml")
    assert "https://top.example/feed" in new and "https://mid.example/feed" in new
    assert "https://third.example/feed" not in new and "Mid &amp; Co" in new
    assert new.startswith(OPML.split("  </body>")[0])  # the rest of the file untouched
    row = ledger(repo)[-1]
    assert row["event"] == "shadow" and row["tunable"] == "sources.add"
    assert row["target_metric"] == "grade" and (row["old"], row["new"]) == (1, 3)
    assert "top.example" in row["hypothesis"]
    assert (repo / "feeds.opml").read_text() == OPML
    git(repo, "checkout", "-q", branch)
    assert ev.check_cmd(repo, "main", today=TODAY) == 0
    git(repo, "checkout", "-q", "main")


def test_propose_sources_blocked_when_cost_is_high(repo, net):
    with_sources(repo, net, cost=0.5)  # trailing $30 > $25 target: adding sources raises cost
    (repo / "evolution" / "calibration_candidates.json").unlink()
    ev.propose("live", repo, today=TODAY, runs_json=runs_path(repo))
    assert ledger(repo)[-1]["reason"] == "no legal candidate"
    assert git(repo, "branch", "--list", "auto-tune/*").strip() == ""


def test_propose_makes_no_anthropic_call() -> None:
    src = Path(ev.__file__).read_text()
    assert "anthropic" not in src.lower().replace("anthropic.com", "")
    assert not hasattr(ev, "ask_proposer") and not hasattr(ev, "_make_client")
