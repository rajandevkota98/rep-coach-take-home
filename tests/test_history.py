"""How a seller's history reads: trends, past lessons, roleplay marks, and what may come back."""

import json
from datetime import datetime

import pytest

from rep_coach.seller.history import finishes_by_type, lesson_record, past_lessons, past_roleplays, trend
from rep_coach.week_data.lessons import open_lessons
from tests.fakes import LISTENING, lesson, make_week_data

NOW = datetime.fromisoformat("2026-12-28T09:00:00-08:00")
OLD = [("2026-12-01", 2), ("2026-12-02", 2)]


def marks(*days_and_scores):
    return [
        {"started": f"{day}T10:00:00-08:00", "value": score / 5, "call": f"call-{number}"}
        for number, (day, score) in enumerate(days_and_scores)
    ]


@pytest.mark.parametrize(
    ("new_scores", "expected"),
    [
        ((2.3, 2.3, 2.3), "growing"),
        ((2.2, 2.2, 2.2), "not growing"),
        ((1.7, 1.7, 1.7), "dropping"),
        ((5, 5), "can't tell yet"),
    ],
)
def test_trend_compares_two_weeks_with_before(new_scores, expected):
    rows = marks(*OLD, *[("2026-12-20", score) for score in new_scores])
    assert trend(rows, NOW)["trend"] == expected


def test_two_scorecards_on_one_call_are_one_call():
    rows = marks(*OLD, ("2026-12-20", 5), ("2026-12-21", 5), ("2026-12-21", 5))
    rows[-1]["call"] = rows[-2]["call"]
    assert trend(rows, NOW) == {
        "trend": "can't tell yet",
        "before_5": 2.0,
        "last_2_weeks_5": 5.0,
        "new_calls": 2,
    }


def test_nothing_before_means_no_trend():
    assert trend(marks(*[("2026-12-20", 3)] * 3), NOW)["trend"] == "can't tell yet"


def test_past_lessons_say_what_is_finished_and_overdue():
    def task(created, completed, due):
        lesson = {"id": "L1", "title": "Demo 101", "content_type": "course"}
        dates = {"created_at": created, "completed_at": completed, "due_date": due}
        return dates | {"learning_content": lesson, "added_by": "coach"}

    late = task("2026-12-08T09:00:00-08:00", None, "2026-12-15T09:00:00-08:00")
    done = task("2026-12-01T09:00:00-08:00", "2026-12-20T09:00:00-08:00", "2026-12-08T09:00:00-08:00")
    week_data = {"users": {}, "me": "coach", "labels": {"L1": "Demo"}, "now": NOW}
    rows = past_lessons(week_data, [late, done])
    assert [(row["finished"], row["overdue"]) for row in rows] == [("2026-12-20", False), (None, True)]
    assert rows[0]["assigned_by"] == "this coach"


def test_roleplays_show_every_mark_and_skip_practice(tmp_path):
    def session(date, practice=False):
        lines = [{"criterion": "Opens with purpose", "score": 2, "max_score": 5}]
        details = {"created_at": date, "is_practice": practice, "score": None if practice else "0.40"}
        return details | {
            "user": {"id": "hugo"},
            "learning_content_id": "r1",
            "evaluation": {"evaluations": lines},
        }

    sessions = [session("2026-12-09"), session("2026-12-01"), session("2026-12-10", practice=True)]
    (tmp_path / "list_roleplay_sessions.json").write_text(json.dumps(sessions))
    week_data = {"data_folder": tmp_path, "content": {"r1": ("A pitch", "roleplayscenario")}, "labels": {}}
    rows = past_roleplays(week_data, "hugo")
    assert [row["date"] for row in rows] == ["2026-12-01", "2026-12-09"]
    assert rows[0]["topic"] == "A pitch" and rows[0]["marks_5"] == {"Opens with purpose": 2}


PAST, FUTURE = "2026-11-20T09:00:00-08:00", "2026-12-07T09:00:00-08:00"


def task(lesson_id="L0", due=PAST, done=None, updated="2026-11-10T09:00:00-08:00"):
    row = {"user_id": "hugo", "learning_content": {"id": lesson_id}, "due_date": due, "completed_at": done}
    return row | {"created_at": "2026-11-10T09:00:00-08:00", "last_updated": updated}


def offered(folder, items=None, **saved):
    week_data = make_week_data(folder, items=items)
    for name, rows in saved.items():
        (folder / f"{name}.json").write_text(json.dumps(rows))
    record = lesson_record(week_data, "hugo")
    return {row["id"]: row["unfinished"] for row in open_lessons(week_data, {"record": record}, [LISTENING])}


def test_an_overdue_unfinished_lesson_comes_back(tmp_path):
    assert offered(tmp_path, list_tasks=[task()])["L0"] is True
    assert offered(tmp_path, list_tasks=[task()])["L1"] is False


@pytest.mark.parametrize(
    "tasks",
    [
        [task(done=PAST)],
        [task(due=FUTURE)],
        [task(), task()],
        [task(updated="2026-11-17T10:00:00-08:00")],  # the server renewed the old task
        [task(done=PAST), task()],  # finished once, then given again by a manager
    ],
)
def test_finished_open_or_twice_given_lessons_do_not(tmp_path, tasks):
    assert "L0" not in offered(tmp_path, list_tasks=tasks)


def test_finished_without_a_task_counts_too(tmp_path):
    person = {"user": {"id": "hugo"}, "learning_content_id": "L0"}
    progress = [person | {"completed_at": PAST}]
    assert "L0" not in offered(tmp_path, list_learning_content_progress=progress)
    assert "L0" not in offered(tmp_path, list_roleplay_sessions=[person])


def test_a_finished_copy_blocks_the_unfinished_one(tmp_path):
    items = [lesson("L0"), lesson("copy") | {"title": "Lesson L0 (old)"}, lesson("L1")]
    assert list(offered(tmp_path, items, list_tasks=[task(), task("copy", done=PAST)])) == ["L1"]


def test_the_finish_pattern_counts_own_work_and_skips_open_lessons(tmp_path):
    items = [lesson(f"L{n}") for n in range(4)] + [lesson("r", "roleplayscenario")]
    week_data = make_week_data(tmp_path, items=items)
    me = {"user": {"id": "hugo"}}
    saved = {
        "list_tasks": [task("L0", done=PAST), task("L1"), task("L2", due=FUTURE)],
        "list_learning_content_progress": [me | {"learning_content_id": "L3", "completed_at": PAST}],
        "list_roleplay_sessions": [me | {"learning_content_id": "r"}],
    }
    for name, rows in saved.items():
        (tmp_path / f"{name}.json").write_text(json.dumps(rows))
    assert finishes_by_type(week_data["content"], lesson_record(week_data, "hugo")) == {
        "asset": {"finished": 2, "given": 3},
        "roleplayscenario": {"finished": 1, "given": 1},
    }
