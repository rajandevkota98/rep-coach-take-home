"""How one lesson turned out, and what all sellers together show about it."""

import json
from datetime import datetime, timedelta

from rep_coach.week_data.results import change, split_rows, track_record, verdict
from tests.fakes import LISTENING, NOW, make_week_data, obs


def at(days):
    return (NOW + timedelta(days=days)).isoformat()


def score(user, day, value):
    return {"user_id": user, "skill": "Active Listening", "started": at(day), "value": value}


def task(done=-15, due=-13):
    return {
        "created_at": at(-20),
        "completed_at": at(done) if done is not None else None,
        "due_date": at(due),
    }


def test_lesson_results():
    before = [score("hugo", -25, 0.2), score("hugo", -24, 0.2)]
    ctrl = [score("x", -25, 0.5), score("x", -5, 0.5)]
    up = before + [score("hugo", -6, 0.5), score("hugo", -2, 0.5)]
    assert verdict(task(), up, ctrl, NOW) == ("helped", 1.5)
    flat = before + [score("hugo", -6, 0.2), score("hugo", -2, 0.2)]
    assert verdict(task(), flat, ctrl, NOW)[0] == "no change"
    assert verdict(task(done=-3), up, ctrl, NOW)[0] == "too early"
    assert verdict(task(done=None), up, ctrl, NOW)[0] == "not finished"
    assert verdict(task(done=None, due=2), up, ctrl, NOW)[0] == "open"
    assert verdict(task(), before + [score("hugo", -2, 0.5)], ctrl, NOW)[0] == "unclear"


def test_control_group_is_everyone_not_coached_on_that_skill():
    rows = [obs("hugo", "e1"), obs("ana", "e2"), obs("samir", "e3"), obs("samir", "e4", skill="Demo")]
    coached = {("hugo", "Active Listening"), ("ana", "Active Listening"), ("samir", "Demo")}
    mine, control = split_rows(rows, "hugo", "Active Listening", coached)
    assert [row["evidence_id"] for row in mine] == ["e1"]
    assert [row["evidence_id"] for row in control] == ["e3"]


def test_lessons_and_types_are_counted_over_all_sellers(tmp_path):
    week_data = make_week_data(tmp_path)
    lesson = {"id": "L0", "title": "Lesson L0", "content_type": "asset"}
    past, future = "2026-11-10T09:00:00-08:00", "2026-12-10T09:00:00-08:00"
    dates = [(past, past), (None, past), (None, future)]  # finished, overdue, still open
    tasks = [{"learning_content": lesson, "completed_at": done, "due_date": due} for done, due in dates]
    (tmp_path / "list_tasks.json").write_text(json.dumps(tasks))
    given = {"title": "Lesson L0", "type": "asset"}
    week_data["our_lessons"] = {"ann": {LISTENING: [given | {"lift_5": 0.4}, given | {"lift_5": None}]}}

    counts = {"given": 2, "finished": 1, "lifts_measured": 1, "average_lift_5": 0.4}
    record = track_record(week_data)
    assert record["lessons"]["Lesson L0", "asset"] == counts
    assert record["types"][LISTENING, "asset"] == counts


def test_change_skips_the_settling_weeks():
    marks = [("11-20", 0.2), ("12-05", 1.0), ("12-20", 0.6)]
    rows = [{"started": f"2026-{day} 10:00:00+00:00", "value": value} for day, value in marks]
    moved = change(rows, datetime.fromisoformat("2026-11-30T09:00:00-08:00"), 14)
    assert moved == {"before": 1.0, "after": 3.0, "change": 2.0, "n_after": 1}
