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
