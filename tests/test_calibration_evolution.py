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
THREE = {"proposed_changes": [
    {"knob": "limits.min_claude_score", "new_value": CONFIG["limits"]["min_claude_score"] + 1, "rationale": "a"},
    {"knob": "limits.haiku_scrub_floor", "new_value": CONFIG["limits"]["haiku_scrub_floor"] + 1, "rationale": "b"},
    {"knob": "limits.max_per_story_cluster", "new_value": CONFIG["limits"]["max_per_story_cluster"] + 1, "rationale": "c"},
]}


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
