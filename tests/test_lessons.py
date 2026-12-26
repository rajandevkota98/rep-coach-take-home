"""Which lessons a seller may get, how long they are, and which few the picker reads."""

from datetime import UTC, datetime

from rep_coach.constant import SHORTLIST_SIZE
from rep_coach.week_data.lessons import candidates, minutes, shortlist, title_and_type


def lesson(lesson_id, title, expiry=None):
    return {"id": lesson_id, "title": title, "type": "course", "skill": "Demo", "expiry": expiry}


def open_ids(lessons, taken):
    content = {row["id"]: title_and_type(row | {"content_type": row["type"]}) for row in lessons}
    week_data = {"catalog": lessons, "content": content, "now": datetime(2026, 12, 1, tzinfo=UTC)}
    return [row["id"] for row in candidates(week_data, {"record": {"taken": taken}}, "Demo")]


def test_a_copy_of_a_lesson_they_had_is_not_offered():
    lessons = [lesson("old", "Demo 101"), lesson("copy", "Demo 101"), lesson("new", "Demo 201")]
    assert open_ids(lessons, taken={"old"}) == ["new"]


def test_practice_and_roleplay_of_one_situation_are_copies():
    lessons = [lesson("old", "Roleplay: A pitch"), lesson("copy", "Practice: A pitch"), lesson("new", "Demo")]
    assert open_ids(lessons, taken={"old"}) == ["new"]


def test_old_versions_are_copies_and_the_current_one_is_offered():
    lessons = [lesson("old", "Closing (old)"), lesson("2024", "Closing - 2024"), lesson("now", "Closing")]
    assert open_ids(lessons, taken=set()) == ["now"]
    assert open_ids(lessons, taken={"old"}) == []


def test_only_one_copy_is_offered_and_never_the_expired_one():
    expired = lesson("expired", "Demo 101", "2026-11-01T00:00:00+00:00")
    assert open_ids([expired, lesson("a", "Demo 101"), lesson("b", "Demo 101")], set()) == ["a"]


def test_the_length_in_the_description_wins():
    roleplay = {"estimated_duration": 60, "description": "<p>Plan on about 8 minutes.</p>"}
    assert minutes(roleplay) == 8
    assert minutes({"estimated_duration": 20, "description": "Covers demos."}) == 20


FINISHES = {"asset": {"finished": 9, "given": 9}, "course": {"finished": 1, "given": 5}}
MOMENTS = [{"buyer": "We never sized the problem.", "missing": "Did not ask about the cost."}]


def listed_lesson(lesson_id, kind="asset", about="turning problems into impact", unfinished=False):
    return {"id": lesson_id, "title": "Lesson", "type": kind, "about": about, "unfinished": unfinished}


def ids(lessons, moments=(), finishes=FINISHES):
    return [row["id"] for row in shortlist(lessons, moments, finishes)]


def test_a_big_catalog_becomes_a_short_mixed_list():
    documents = [listed_lesson(f"a{n}") for n in range(200)]
    others = [
        listed_lesson("c", "course"),
        listed_lesson("r", "roleplayscenario"),
        listed_lesson("old", unfinished=True),
    ]
    found = ids(documents + others)
    assert len(found) == SHORTLIST_SIZE
    assert found[0] == "old"
    assert {"c", "r"} <= set(found)


def test_the_best_match_in_a_type_comes_first():
    lessons = [listed_lesson(f"r{n}", "roleplayscenario") for n in range(20)]
    lessons.append(listed_lesson("match", "roleplayscenario", about="A buyer who has not sized the cost"))
    assert ids(lessons, MOMENTS)[0] == "match"


def test_the_type_this_seller_finishes_comes_first():
    lessons = [listed_lesson("c", "course"), listed_lesson("r", "roleplayscenario"), listed_lesson("a")]
    assert ids(lessons) == ["a", "r", "c"]  # a type we know nothing about sits in between
