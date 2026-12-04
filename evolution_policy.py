#!/usr/bin/env python3
"""Evolution policy: bounded auto-tuning with measurement and automatic rollback.

The same file lives in super-rss-feed and curated-podcast-generator (keep the two
copies identical; `__version__` is pinned in each repo's tests). Data lives in
`evolution/`: `tunables.yaml` (the envelope, producer-owned), `ledger.jsonl`
(every change and its outcome) and `health.jsonl` (one run-health row a day).

Why this shape: the calibration agent already proposes bounded changes, but it
committed up to six a week straight to main and never checked the result. This
module puts one change at a time (across both repos, for grade-measured changes)
through a PR, proves CI green on the exact head, measures it against a 7-day
baseline and reverts it when the grade or run health regresses. In `shadow`
mode every step runs except the merge and the revert, which become ledger rows.

Spec: docs/superpowers/specs/2026-12-04-evolution-policy-design.md (super-rss-feed).

    python evolution_policy.py propose --branch auto-tune/2026-12-05-x --hypothesis "…" --metric grade
    python evolution_policy.py evaluate
    python evolution_policy.py summary --days 7
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Optional

import yaml

__version__ = "1.0.0"

ROOT = Path(__file__).resolve().parent
EVOLUTION_DIR = ROOT / "evolution"
ENVELOPE_PATH = EVOLUTION_DIR / "tunables.yaml"
LEDGER_PATH = EVOLUTION_DIR / "ledger.jsonl"
HEALTH_PATH = EVOLUTION_DIR / "health.jsonl"
CALIBRATION_BOUNDS_PATH = ROOT / "config" / "calibration_bounds.json"

TOLERANCE = 1e-9


# ── Envelope ─────────────────────────────────────────────────────────────────

def _tighten_from_calibration(knobs: dict[str, dict]) -> None:
    """Where calibration_bounds.json also lists a knob, the stricter limit wins."""
    if not CALIBRATION_BOUNDS_PATH.exists():
        return
    try:
        bounds = json.loads(CALIBRATION_BOUNDS_PATH.read_text()).get("knobs", {})
    except (json.JSONDecodeError, OSError):
        return
    for name, cb in bounds.items():
        knob = knobs.get(name)
        if not knob or knob.get("proposal_only"):
            continue
        knob["min"] = max(knob["min"], cb.get("min", knob["min"]))
        knob["max"] = min(knob["max"], cb.get("max", knob["max"]))
        knob["max_step"] = min(knob["max_step"], cb.get("max_step", knob["max_step"]))


def load_envelope(path: Path = ENVELOPE_PATH) -> dict:
    """The envelope with defaults filled in. Missing or unreadable means nothing is tunable."""
    raw = yaml.safe_load(Path(path).read_text()) or {}
    env = {
        "mode": raw.get("mode", "shadow"),
        "repo": raw.get("repo", ""),
        "peer_repo": raw.get("peer_repo", ""),
        "peer_ledger_url": raw.get("peer_ledger_url", ""),
        "spend_cap_usd": float(raw.get("spend_cap_usd", 0)),
        "measurement_days": int(raw.get("measurement_days", 7)),
        "retry_block_days": int(raw.get("retry_block_days", 14)),
        "forbidden_paths": list(raw.get("forbidden_paths") or []),
        "allowed_paths": list(raw.get("allowed_paths") or []),
        "knobs": {},
        "groups": {},
    }
    for name, spec in (raw.get("knobs") or {}).items():
        knob = dict(spec)
        knob.setdefault("proposal_only", False)
        knob.setdefault("cost_bearing", False)
        knob.setdefault("cost_per_unit_usd_month", None)
        knob.setdefault("signal", "both")
        if not knob["proposal_only"]:
            knob.setdefault("drift_budget", 2 * knob["max_step"])
        env["knobs"][name] = knob
    for name, spec in (raw.get("groups") or {}).items():
        group = dict(spec)
        group.setdefault("floors", {})
        group.setdefault("signal", "both")
        group.setdefault("drift_budget", 2 * group["max_step"])
        env["groups"][name] = group
    _tighten_from_calibration(env["knobs"])
    return env


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def check_knob(knob: dict, old: float, new: float) -> list[str]:
    """Violations of one knob's bounds, step and drift budget; empty means in bounds."""
    if knob.get("proposal_only"):
        return ["proposal_only knob"]
    out: list[str] = []
    if not isinstance(new, (int, float)) or isinstance(new, bool):
        return [f"not a number: {new!r}"]
    if knob.get("type") == "int" and not _is_int(new):
        return [f"expected int, got {new!r}"]
    if new < knob["min"] - TOLERANCE:
        out.append(f"{new} below min {knob['min']}")
    if new > knob["max"] + TOLERANCE:
        out.append(f"{new} above max {knob['max']}")
    if isinstance(old, (int, float)) and abs(new - old) > knob["max_step"] + TOLERANCE:
        out.append(f"step {abs(new - old):g} exceeds max_step {knob['max_step']}")
    baseline = knob.get("baseline")
    if isinstance(baseline, (int, float)) and abs(new - baseline) > knob["drift_budget"] + TOLERANCE:
        out.append(f"drift {abs(new - baseline):g} from baseline {baseline} exceeds drift_budget {knob['drift_budget']}")
    return out


def check_group(group: dict, old: dict[str, float], new: dict[str, float]) -> list[str]:
    """Violations for a weight profile: members' bounds, steps, drift, floors and sum."""
    out: list[str] = []
    members = group["members"]
    if set(new) != set(members):
        return [f"members changed: {sorted(set(new) ^ set(members))}"]
    for name, spec in members.items():
        value = new[name]
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            out.append(f"{name} not a number")
            continue
        if value < spec["min"] - TOLERANCE or value > spec["max"] + TOLERANCE:
            out.append(f"{name}={value} outside [{spec['min']}, {spec['max']}]")
        if abs(value - old.get(name, value)) > group["max_step"] + TOLERANCE:
            out.append(f"{name} step {abs(value - old.get(name, value)):g} exceeds max_step {group['max_step']}")
        if abs(value - spec["baseline"]) > group["drift_budget"] + TOLERANCE:
            out.append(f"{name} drift from baseline {spec['baseline']} exceeds drift_budget {group['drift_budget']}")
        floor = group["floors"].get(name)
        if floor is not None and value < floor - TOLERANCE:
            out.append(f"{name}={value} below floor {floor}")
    total = sum(v for v in new.values() if isinstance(v, (int, float)))
    if not math.isclose(total, group.get("sum", 1.0), abs_tol=1e-6):
        out.append(f"members sum to {total:g}, not {group.get('sum', 1.0)}")
    return out
