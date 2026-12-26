"""Which kind of week each seller gets."""

from datetime import timedelta

from rep_coach.seller.set_rules import company_skills, only_short, stuck_skills
from tests.fakes import LISTENING, NOW


def progress(lesson_id, finished):
    return {"learning_content_id": lesson_id, "completed_at": "2026-11-01" if finished else None}


def late(lesson_id, finished=False):
    done = "2026-11-20" if finished else None
    return {
        "learning_content": {"id": lesson_id},
        "completed_at": done,
        "due_date": "2026-11-10T09:00:00-08:00",
    }


def short_week(*rows, tasks=()):
    lessons = [{"id": f"C{n}", "type": "course", "minutes": 60} for n in range(3)]
    week_data = {"catalog": [*lessons, {"id": "A", "type": "asset", "minutes": 5}], "now": NOW}
    return only_short(week_data, {"progress": rows, "tasks": tasks})


def test_two_half_done_long_lessons_mean_only_short_ones():
    assert not short_week(progress("C0", finished=True), progress("C1", finished=False))
    assert short_week(progress("C0", finished=False), progress("C1", finished=False))


def test_two_overdue_long_lessons_mean_short_ones_until_one_is_finished():
    assert not short_week(tasks=[late("C0"), late("A")])
    assert short_week(tasks=[late("C0"), late("C1")])
    assert not short_week(progress("C0", finished=False), tasks=[late("C0")])
    assert not short_week(tasks=[late("C0"), late("C1", finished=True)])


def test_strong_sellers_work_on_what_the_company_weighs_most():
    company = {"A": {"card_weight": 1}, "B": {"card_weight": 3}, "C": {"card_weight": 3}}
    assert company_skills(company, {"B": {"score": 0.9}, "C": {"score": 0.7}}) == ["C", "B", "A"]


def mark(days_ago, score):
    started = (NOW - timedelta(days=days_ago)).isoformat()
    return {"user_id": "hugo", "skill": LISTENING, "started": started, "value": score / 5}


def stuck(new_score=1, week=2, finished_days_ago=12):
    days_and_scores = [(30, 1), (29, 1), (28, 1), (9, new_score), (8, new_score), (7, new_score)]
    rows = [mark(*pair) | {"call": f"c{n}", "evidence_id": f"e{n}"} for n, pair in enumerate(days_and_scores)]
    finished = (NOW - timedelta(days=finished_days_ago)).isoformat()
    task = {"completed_at": finished, "learning_content": {"id": "L1"}}
    week_data = {
        "week": week,
        "now": NOW,
        "company": {LISTENING: {"card_weight": 1}},
        "labels": {"L1": LISTENING},
    }
    return stuck_skills(week_data, [{"skill": LISTENING}], rows, [task])


def test_stuck_needs_two_weeks_a_finished_lesson_newer_calls_and_no_growth():
    assert stuck() == [LISTENING]
    assert stuck(week=1) == []
    assert stuck(new_score=2) == []
    assert stuck(finished_days_ago=8.5) == []
