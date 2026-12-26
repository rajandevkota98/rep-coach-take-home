"""What the course picker can see."""

from datetime import UTC, datetime

from rep_coach.agents.course_picker import picker_tools
from rep_coach.week_data.lessons import title_and_type

ORDER = {"skills": ["Closing", "Action Plans"], "lessons": 3, "why": ""}


def lesson(lesson_id, title, skill="Closing", kind="course", minutes=60):
    details = {"id": lesson_id, "title": title, "skill": skill, "type": kind, "minutes": minutes}
    return details | {"about": f"About {title}", "expiry": None}


def tools(lessons, taken=(), finishes=None):
    week_data = {
        "catalog": lessons,
        "content": {row["id"]: title_and_type(row | {"content_type": row["type"]}) for row in lessons},
        "track_record": {"lessons": {}, "types": {("Closing", "course"): {"given": 4, "finished": 1}}},
        "now": datetime(2026, 12, 1, tzinfo=UTC),
        "links": {
            "Closing": {"Action Plans", "Negotiation"},
            "Action Plans": {"Closing"},
            "Negotiation": {"Closing"},
        },
    }
    profile = {
        "record": {"taken": set(taken)},
        "moments": {},
        "finishes": finishes or {},
        "facts": {"lessons_already_assigned": ["old"], "roleplays": [], "our_lessons_and_results": {}},
    }
    return {tool.name: tool for tool in picker_tools(week_data, profile, ORDER)}


def search(lessons, skill, taken=()):
    return tools(lessons, taken)["search_lessons"].invoke({"skill": skill})


def test_a_cheat_sheet_that_claims_an_hour_is_left_out():
    lessons = [lesson("c", "Closing 101"), lesson("a", "Cheat Sheet", kind="asset")]
    assert [row["id"] for row in search(lessons, "Closing")] == ["c"]


def test_covers_counts_linked_skills_from_the_order_as_half():
    row = search([lesson("c", "Closing 101")], "Closing")[0]
    assert row["covers"] == {"Closing": 1, "Action Plans": 0.5}


def test_search_hides_lessons_they_had_and_skills_outside_the_order():
    lessons = [lesson("c", "Closing 101"), lesson("d", "Demo 101", skill="Demo")]
    assert search(lessons, "Closing", taken=["c"]) == []
    assert search(lessons, "Demo") == []


def test_lessons_on_a_connected_skill_can_be_found_and_count_as_half():
    row = search([lesson("n", "Negotiation 101", skill="Negotiation")], "Negotiation")[0]
    assert row["covers"] == {"Closing": 0.5}


def test_search_shows_how_all_sellers_did_with_a_lesson_and_its_type():
    record = search([lesson("c", "Closing 101")], "Closing")[0]["track_record"]
    assert record["this_lesson"] == "never given"
    assert record["this_type_on_this_skill"] == {"given": 4, "finished": 1}


def test_search_shows_the_text_and_how_often_the_seller_finishes_this_type():
    lessons = [lesson("c", "Closing 101"), lesson("p", "Closing Path", kind="learningpath")]
    finishes = {"course": {"finished": 2, "given": 5}, "learningpath": {"finished": 1, "given": 1}}
    rows = tools(lessons, finishes=finishes)["search_lessons"].invoke({"skill": "Closing"})
    shown = {row["id"]: (row["about"], row["seller_finishes_this_type"]) for row in rows}
    assert shown == {"c": ("About Closing 101", "2 of 5"), "p": ("About Closing Path", "not known yet")}
