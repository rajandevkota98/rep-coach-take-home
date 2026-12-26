import json

import pytest

from rep_coach import true_effect
from rep_coach.helpers.errors import RepCoachError
from rep_coach.true_effect import coached_pairs, compare_runs

BEFORE, AFTER = "2026-11-20 10:00:00+00:00", "2026-12-20 10:00:00+00:00"


def saved_run(coached, **after):
    marks = {pair.replace("_", "|"): [[BEFORE, 0.4], [AFTER, value]] for pair, value in after.items()}
    return {"start": "2026-11-30T09:00:00-08:00", "coached": coached, "marks": marks}


def test_coached_pairs_come_from_the_lessons_we_gave():
    week_data = {"our_lessons": {"hugo": {"Demo": [{"result": "helped"}], "Closing": [{"result": "open"}]}}}
    assert coached_pairs(week_data) == {("hugo", "Demo"), ("hugo", "Closing")}


def test_only_the_difference_between_the_runs_counts():
    with_coach = saved_run(["ann|Demo", "hugo|Demo"], ann_Demo=0.8, bob_Demo=0.6, hugo_Demo=1.0)
    without = saved_run(["hugo|Demo"], ann_Demo=0.6, bob_Demo=0.6, hugo_Demo=0.2)
    assert compare_runs(with_coach, without) == {"effects": {"ann|Demo": 1.0}, "identical": 1, "others": 1}


@pytest.mark.parametrize("files", [[], ["with_coach.json"], ["with_coach.json", "without_coach.json"]])
def test_missing_or_empty_runs_give_a_clear_message(tmp_path, monkeypatch, files):
    monkeypatch.setattr(true_effect, "EVALUATION_DIR", tmp_path)
    monkeypatch.setattr(true_effect, "save_logs", lambda command: None)
    for name in files:
        (tmp_path / name).write_text(json.dumps(saved_run([])))
    with pytest.raises(RepCoachError, match="missing" if len(files) < 2 else "nothing to compare"):
        true_effect.main()
