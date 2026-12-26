"""Which skills are weak, and which of them can be coached this week."""

from rep_coach.seller.choose_skills import focus_list, workable_skills
from rep_coach.week_data.lessons import lesson_catalog
from tests.fakes import DEMO, LISTENING, lesson, make_week_data, obs


def test_a_workable_skill_was_scored_lately_and_has_a_lesson(tmp_path):
    week_data, record = make_week_data(tmp_path), {"taken": set()}
    weak = [{"skill": LISTENING}, {"skill": DEMO}]  # there is no Demo lesson
    recent = [obs("hugo", "e1"), obs("hugo", "e2", DEMO)]
    old = [row | {"started": "2026-10-01T10:00:00-08:00"} for row in recent]
    assert workable_skills(week_data, weak, recent, record) == [{"skill": LISTENING}]
    assert workable_skills(week_data, weak, old, record) == weak


def test_a_skill_with_only_long_lessons_left_needs_long_lessons_to_be_allowed(tmp_path):
    long_one, short_one = lesson("long", "course", minutes=60), lesson("short")
    week_data = make_week_data(tmp_path, items=[long_one, short_one])
    week_data["labels"]["long"] = DEMO
    week_data["catalog"] = lesson_catalog(tmp_path, week_data["labels"])
    weak, recent = [{"skill": LISTENING}, {"skill": DEMO}], [obs("hugo", "e1"), obs("hugo", "e2", DEMO)]
    assert workable_skills(week_data, weak, recent, {"taken": set()}) == weak
    assert workable_skills(week_data, weak, recent, {"taken": set(), "only_short": True}) == [weak[0]]


def skills(**scores):
    """Skill -> details for scores out of 5, each from enough calls."""
    return {
        name: {"score": score / 5, "scored_calls": 5, "confidence": "high"} for name, score in scores.items()
    }


def names(details):
    return [row["skill"] for row in focus_list(details)]


def test_the_lowest_score_comes_first():
    assert names(skills(Closing=2, Demo=1, Pain=2.2, Strong=4, Stronger=4.5)) == ["Demo", "Closing", "Pain"]


def test_every_skill_under_3_counts():
    assert names(skills(A=1, B=1.5, C=2, D=2.5, E=2.9)) == ["A", "B", "C", "D", "E"]


def test_a_skill_at_3_is_not_weak():
    assert names(skills(A=3, B=4)) == []


def test_too_few_calls_never_get_on_the_list():
    details = skills(Demo=2, Closing=4)
    details["Negotiation"] = {"score": 0.0, "scored_calls": 2, "confidence": "low"}
    assert names(details) == ["Demo"]
    assert focus_list({"Negotiation": details["Negotiation"]}) == []
