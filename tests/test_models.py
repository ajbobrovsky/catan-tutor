import json

from catan_tutor.models import Analysis, Resources


def test_resources_total():
    assert Resources(wood=1, brick=2, ore=3).total() == 6


def test_analysis_roundtrip():
    payload = {
        "board": {
            "phase": "my_turn_build",
            "is_my_turn": True,
            "read_confidence": 0.8,
            "me": {"victory_points": 4, "resources": {"ore": 3, "wheat": 2}},
            "opponents": [{"name": "Red", "victory_points": 6, "threat_level": "high"}],
        },
        "advice": {"priority": "urgent", "headline": "Build a city on the 6-ore spot.", "reasoning": "Ore and wheat are in hand."},
    }
    a = Analysis.model_validate(payload)
    assert list(a.model_dump()) == ["advice", "board"]  # advice streams first
    assert a.board.me.resources.ore == 3
    assert a.advice.alternatives == []
    assert json.loads(a.model_dump_json())["board"]["phase"] == "my_turn_build"
