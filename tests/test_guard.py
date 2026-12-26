"""What the guard, the baseline and the last check make of plans, orders, picks and saved weeks."""

import pytest

from rep_coach.agents.baseline import baseline_picks, top_up
from rep_coach.agents.guard import check_order, check_picks, check_problems, final_check, seller_problems
from rep_coach.helpers.errors import RepCoachError
from rep_coach.helpers.files import save_json
from rep_coach.steps import assign_lessons
from rep_coach.steps.coach_sellers import coach_seller
from tests.fakes import broken, make_week_data

RULES = {"skills": ["Closing", "Demo"], "lessons": 3}


def order(**changes):
    return {"skills": ["Closing", "Demo"], "lessons": 3, "why": ""} | changes


def lesson(lesson_id, skill="Closing", size="short", title=None):
    return {"id": lesson_id, "skill": skill, "size": size, "title": title or lesson_id}


def pick(lesson_id, skill="Closing"):
    return {"lesson_id": lesson_id, "skill": skill, "reason": ""}


def test_only_own_weak_skills_with_own_evidence_are_problems():
    profile = {
        "weak_skills": [{"skill": "Closing"}],
        "evidence": {"Closing": {"e1"}, "Demo": {"d1"}},
        "moments": {},
    }
    problems = [
        {"skill": "Closing", "evidence": ["e1", "made-up"]},
        {"skill": "Demo", "evidence": ["d1"]},
    ]
    kept, drops = check_problems(problems, profile)
    assert kept == [{"skill": "Closing", "evidence": ["e1"], "moments": []}] and len(drops) == 1


def test_an_order_holds_every_skill_when_there_are_at_most_three():
    checked, drops = check_order(order(skills=["Demo", "Pain"]), RULES)
    assert checked["skills"] == ["Closing", "Demo"] and len(drops) == 1


def test_with_more_skills_the_planner_chooses_and_the_ranking_stays():
    many = RULES | {"skills": ["A", "B", "C", "D"]}
    assert check_order(order(skills=["D", "B"]), many)[0]["skills"] == ["B", "D"]


def test_every_skill_gets_its_own_lesson_before_a_related_or_second_one():
    lessons = [lesson("c1"), lesson("c2"), lesson("d", "Demo"), lesson("v", "Value")]
    kept, filled, drops = check_picks([pick("v"), pick("c1"), pick("c2"), pick("d")], order(), lessons)
    assert [row["lesson_id"] for row in kept] == ["v", "c1", "d"] and filled and len(drops) == 1
    three = order(skills=["Closing", "Demo", "Value"])
    kept, filled, _ = check_picks([pick("c1"), pick("c2"), pick("d")], three, lessons)
    assert [row["lesson_id"] for row in kept] == ["c1", "d"] and not filled


def test_the_same_title_under_two_skills_is_given_once():
    lessons = [lesson("a", title="Win Story"), lesson("b", "Demo", title="Win Story")]
    kept, _, drops = check_picks([pick("a"), pick("b", "Demo")], order(), lessons)
    assert [row["lesson_id"] for row in kept] == ["a"] and "repeated" in drops[0]


def test_the_baseline_takes_turns_and_a_top_up_starts_with_the_skill_that_got_nothing():
    lessons = [lesson("c1"), lesson("c2"), lesson("d1", "Demo"), lesson("d2", "Demo")]
    assert [row["lesson_id"] for row in baseline_picks(order(), lessons)] == ["c1", "d1", "c2"]
    given = [pick("c1") | {"title": "c1"}, pick("c2") | {"title": "c2"}]
    assert [row["lesson_id"] for row in top_up(given, RULES["skills"], 3, lessons)] == ["c1", "c2", "d1"]


@pytest.fixture
def week(tmp_path):
    week_data = make_week_data(tmp_path)
    return week_data, coach_seller(week_data, "hugo", [], broken(), broken())


def saved_lesson(lesson_id):
    return {"lesson_id": lesson_id, "title": lesson_id}


def test_a_good_week_passes(week):
    week_data, row = week
    assert seller_problems(week_data, row) == []


@pytest.mark.parametrize(
    ("lesson_ids", "problem"),
    [
        (["long", "L0", "L1", "L2"], "4 lessons, the limit is 3"),
        (["L0", "L0"], "the same lesson twice"),
        (["made-up"], "'made-up' is not open to this seller"),
    ],
)
def test_bad_lessons_are_named(week, lesson_ids, problem):
    week_data, row = week
    assert seller_problems(week_data, row | {"lessons": [saved_lesson(i) for i in lesson_ids]}) == [problem]


def test_a_seller_who_left_gets_nothing(week):
    week_data, row = week
    week_data["users"]["hugo"]["is_active"] = False
    assert seller_problems(week_data, row) == ["lessons for a seller who left"]


def test_a_swapped_skill_stops_the_run(week):
    week_data, row = week
    with pytest.raises(RepCoachError, match="Demo is not a workable weak skill"):
        final_check(week_data, {"hugo": row | {"plan": row["plan"] | {"focus": ["Demo"]}}})


def test_nothing_is_sent_when_the_check_fails(week, tmp_path, monkeypatch):
    week_data, row = week
    save_json(tmp_path / "coach.json", {"hugo": row | {"lessons": [saved_lesson("made-up")]}})
    monkeypatch.setattr(assign_lessons, "on_server", lambda work: pytest.fail("the server was called"))
    with pytest.raises(RepCoachError, match="nothing was sent"):
        assign_lessons.assign_lessons(week_data, tmp_path)
