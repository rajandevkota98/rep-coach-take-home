"""diagnosis.json: weakest first, and something for everyone with any scores."""

import json

from rep_coach.seller.diagnosis import diagnosis_row
from tests.fakes import DEMO, make_week_data


def gap_ids(week_data):
    return [gap["skill_id"] for gap in diagnosis_row(week_data, "hugo")["gaps"]]


def test_gaps_are_weakest_first_and_sure_scores_beat_unsure_ones(tmp_path):
    week_data = make_week_data(tmp_path)
    scores = week_data["scores"]["hugo"]
    scores[DEMO] = {"score": 0.1, "confidence": "high", "evidence": ["e9"]}
    assert gap_ids(week_data) == ["s2", "s1"]
    scores[DEMO]["confidence"] = "low"
    assert gap_ids(week_data) == ["s1"]


def test_a_seller_without_scored_calls_is_diagnosed_from_roleplays(tmp_path):
    week_data = make_week_data(tmp_path)
    week_data["scores"] = {}
    assert gap_ids(week_data) == []
    session = {"id": "r1", "user": {"id": "hugo"}, "learning_content_id": "L0", "score": "0.64"}
    (tmp_path / "list_roleplay_sessions.json").write_text(json.dumps([session]))
    assert diagnosis_row(week_data, "hugo")["gaps"] == [{"skill_id": "s1", "evidence": ["r1"]}]
