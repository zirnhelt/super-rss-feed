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
import os
import ssl
import urllib.request
from datetime import date, timedelta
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


# ── Hard-stop validator: the diff is the authority ───────────────────────────

def json_changes(old_doc: Any, new_doc: Any, prefix: Optional[list[str]] = None) -> list[tuple[list[str], Any, Any]]:
    """Leaf-level differences between two JSON documents: (path, old, new); None = absent."""
    prefix = prefix or []
    if isinstance(old_doc, dict) and isinstance(new_doc, dict):
        out: list[tuple[list[str], Any, Any]] = []
        for key in sorted(set(old_doc) | set(new_doc), key=str):
            out += json_changes(old_doc.get(key), new_doc.get(key), prefix + [str(key)])
        return out
    if isinstance(old_doc, dict) and new_doc is None:
        return [c for c in json_changes(old_doc, {}, prefix)]
    if old_doc is None and isinstance(new_doc, dict):
        return [c for c in json_changes({}, new_doc, prefix)]
    return [] if old_doc == new_doc else [(prefix, old_doc, new_doc)]


def _matches_any(path: str, patterns: list[str]) -> bool:
    from fnmatch import fnmatch
    return any(fnmatch(path, p) for p in patterns)


def _get_path(doc: Any, path: list[str]) -> Any:
    for part in path:
        if not isinstance(doc, dict) or part not in doc:
            return None
        doc = doc[part]
    return doc


def validate_change(env: dict, changed_files: list[str], file_docs: dict[str, tuple[dict, dict]],
                    projected_monthly_usd: Optional[float]) -> dict:
    """Is this change auto-mergeable? Anything doubtful makes it a proposal.

    `file_docs` maps each changed JSON file to (old, new) parsed content. Returns
    {auto_ok, knob, old, new, signal, reasons}.
    """
    reasons: list[str] = []
    touched: dict[str, tuple[Any, Any]] = {}   # knob/group name -> (old, new)
    proposal_only_files = {k["file"]: n for n, k in env["knobs"].items() if k.get("proposal_only")}

    if not changed_files:
        reasons.append("no change")
    for path in changed_files:
        if _matches_any(path, env["forbidden_paths"]):
            reasons.append(f"forbidden path: {path}")
        elif path in proposal_only_files:
            reasons.append(f"proposal_only knob: {proposal_only_files[path]}")
        elif path not in file_docs:
            reasons.append(f"file not in the envelope: {path}")

    for path, (old_doc, new_doc) in file_docs.items():
        if _matches_any(path, env["forbidden_paths"]):
            continue
        for key_path, old, new in json_changes(old_doc, new_doc):
            name = _owner(env, path, key_path)
            if name is None:
                reasons.append(f"key not in the envelope: {path}:{'.'.join(key_path)}")
                continue
            if name in env["groups"]:
                gpath = env["groups"][name]["path"]
                touched[name] = (_get_path(old_doc, gpath) or {}, _get_path(new_doc, gpath) or {})
            else:
                knob = env["knobs"][name]
                touched[name] = (knob.get("baseline") if old is None else old, new)

    if len(touched) > 1:
        reasons.append(f"more than one envelope entry changed: {sorted(touched)}")

    knob_name = old_value = new_value = signal = None
    if len(touched) == 1:
        knob_name, (old_value, new_value) = next(iter(touched.items()))
        if knob_name in env["groups"]:
            group = env["groups"][knob_name]
            signal = group["signal"]
            reasons += check_group(group, old_value, new_value)
        else:
            knob = env["knobs"][knob_name]
            signal = knob["signal"]
            reasons += check_knob(knob, old_value, new_value)
            reasons += _cost_reasons(env, knob, old_value, new_value, projected_monthly_usd)

    return {"auto_ok": not reasons, "knob": knob_name, "old": old_value, "new": new_value,
            "signal": signal, "reasons": reasons}


def _owner(env: dict, path: str, key_path: list[str]) -> Optional[str]:
    """The knob or group that owns a changed key, or None when the key is unlisted."""
    for name, knob in env["knobs"].items():
        if knob.get("file") == path and list(knob.get("path") or []) == key_path:
            return name
    for name, group in env["groups"].items():
        gpath = list(group["path"])
        if group["file"] == path and key_path[:len(gpath)] == gpath and len(key_path) == len(gpath) + 1 \
                and key_path[-1] in group["members"]:
            return name
    return None


def _cost_reasons(env: dict, knob: dict, old: Any, new: Any, projected: Optional[float]) -> list[str]:
    """Hard stop 3: a cost-raising change that would or might break the monthly cap."""
    if not knob.get("cost_bearing"):
        return []
    per_unit = knob.get("cost_per_unit_usd_month")
    if per_unit is None:
        return ["cost-bearing knob has no cost estimate"]
    if not isinstance(old, (int, float)) or not isinstance(new, (int, float)):
        return []
    delta = per_unit * (new - old)
    if delta <= 0:
        return []
    if projected is None:
        return ["cost-bearing change with no spend projection"]
    if projected + delta > env["spend_cap_usd"] + TOLERANCE:
        return [f"projected ${projected + delta:.2f}/month exceeds the ${env['spend_cap_usd']:g} cap"]
    return []


# ── Ledger, lock, retry block ────────────────────────────────────────────────
# The ledger is append-only: a change is re-appended under the same id each time
# its status moves (measuring → closed), so the file keeps the whole story and
# `current_entries` reads the latest row per id.

GRADE_SIGNALS = ("grade", "both")


def _atomic_write_text(path: Path, text: str) -> None:
    """Write via a temp file and rename (both repos' helpers do the same)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def read_ledger(path: Path = LEDGER_PATH) -> list[dict]:
    """Every row, oldest first; unreadable lines are skipped, a missing file is empty."""
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    rows = []
    for line in lines:
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def append_entry(entry: dict, path: Path = LEDGER_PATH) -> None:
    """Append one row (read and rewrite whole, atomically: CI commits what is on disk)."""
    path = Path(path)
    existing = path.read_text(encoding="utf-8") if path.exists() else ""
    if existing and not existing.endswith("\n"):
        existing += "\n"
    _atomic_write_text(path, existing + json.dumps(entry, sort_keys=True, ensure_ascii=False) + "\n")


def current_entries(rows: list[dict]) -> list[dict]:
    """The latest row per id, in first-seen order."""
    latest: dict[str, dict] = {}
    for row in rows:
        latest[str(row.get("id"))] = row
    return list(latest.values())


def fetch_peer_ledger(url: str, timeout: float = 10) -> Optional[list[dict]]:
    """The other repo's ledger, or None on any failure (the caller treats None as locked)."""
    if not url:
        return None
    try:
        cafile = os.environ.get("SSL_CERT_FILE") or os.environ.get("REQUESTS_CA_BUNDLE") or None
        ctx = ssl.create_default_context(cafile=cafile)
        with urllib.request.urlopen(url, timeout=timeout, context=ctx) as resp:
            text = resp.read().decode("utf-8")
    except Exception:  # noqa: BLE001 -- network, 404, TLS: all mean "can't tell"
        return None
    rows = []
    for line in text.splitlines():
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            return None   # a half-served file is not evidence the lock is free
        if isinstance(row, dict):
            rows.append(row)
    return rows


def lock_holder(own: list[dict], peer: Optional[list[dict]], signal: str) -> Optional[dict]:
    """The entry that blocks a new change with this signal, or None when free.

    One change at a time per repo, whatever its signal. Grade-measured changes are
    also one at a time across both repos, because the episode grade depends on both.
    An unreachable peer ledger blocks grade-measured changes.
    """
    for entry in current_entries(own):
        if entry.get("status") == "measuring":
            return entry
    if signal not in GRADE_SIGNALS:
        return None
    if peer is None:
        return {"id": "peer-unreachable", "reason": "peer ledger could not be read"}
    for entry in current_entries(peer):
        if entry.get("status") == "measuring" and entry.get("signal") in GRADE_SIGNALS:
            return entry
    return None


def retry_blocked(ledger: list[dict], knob: str, direction: int, today: date) -> Optional[date]:
    """The date a reverted knob+direction may be tried again, if that is still ahead."""
    until: Optional[date] = None
    for entry in current_entries(ledger):
        if entry.get("knob") != knob or entry.get("direction") != direction:
            continue
        if entry.get("outcome") not in ("reverted", "would_revert") or not entry.get("blocked_until"):
            continue
        blocked = date.fromisoformat(entry["blocked_until"])
        if blocked > today and (until is None or blocked > until):
            until = blocked
    return until
