"""Agent 2, the course picker: takes the planner's order and searches the catalog for this week's lessons."""

import json

from langchain_core.tools import tool

from rep_coach.agents.responses import PickerAnswer
from rep_coach.constant import PATTERN_FROM
from rep_coach.llms.client import run_agent
from rep_coach.llms.prompts import COURSE_PICKER
from rep_coach.week_data.lessons import open_lessons, shortlist, with_connected


def picker_tools(week_data, profile, order):
    """The tools for one seller and one order. They only show lessons this seller may still get.

    The model reads the docstrings of the tools below, so changing them changes how it behaves.
    """
    lessons = open_lessons(week_data, profile, with_connected(week_data, order["skills"]))

    @tool
    def search_lessons(skill: str) -> list:
        """The best open lessons for one skill from the order, or from its connected_skills. Empty means
        there are none left.
        "about" is what the lesson teaches. For a roleplay it is the situation the seller practises.
        "seller_finishes_this_type" shows how many lessons of this type this seller finished.
        "unfinished" is true when the seller was given it before and did not finish it.
        "covers" shows how much a lesson helps each skill in the order: 1 is fully, 0.5 is half.
        "track_record" shows how all sellers did with this lesson, and with this type on this skill."""
        fields = ("id", "title", "type", "minutes", "about", "unfinished")
        finishes, results = profile["finishes"], week_data["track_record"]
        on_skill = [lesson for lesson in lessons if lesson["skill"] == skill]
        rows = []
        for lesson in shortlist(on_skill, profile["moments"].get(skill, []), finishes):
            kind = lesson["type"]

            # Does this seller finish lessons of this type? A few lessons say nothing yet.
            seen = finishes.get(kind, {"given": 0})
            known = seen["given"] >= PATTERN_FROM
            finished = f"{seen['finished']} of {seen['given']}" if known else "not known yet"

            # Which skills in the order does it help? Its own fully, a connected one by half.
            connected = week_data["links"][skill]
            helps = {
                wanted: 1 if wanted == skill else 0.5
                for wanted in order["skills"]
                if wanted == skill or wanted in connected
            }

            # How did all sellers do with this lesson, and with this type on this skill?
            same_lesson = results["lessons"].get(week_data["content"][lesson["id"]], "never given")
            same_type = results["types"].get((skill, kind), "never given")

            rows.append(
                {field: lesson[field] for field in fields}
                | {
                    "seller_finishes_this_type": finished,
                    "covers": helps,
                    "track_record": {"this_lesson": same_lesson, "this_type_on_this_skill": same_type},
                }
            )
        return rows

    @tool
    def get_past_lessons() -> dict:
        """Lessons this seller was given before, how the coach's own ones turned out, and past roleplays."""
        facts = profile["facts"]
        return {
            "lessons": facts["lessons_already_assigned"],
            "our_lessons_and_results": facts["our_lessons_and_results"],
            "roleplays": facts["roleplays"],
        }

    return [search_lessons, get_past_lessons]


def with_habits(week_data, order, problems):
    """The order plus what goes wrong on each skill, with quotes from calls, and the connected skills."""
    fields = ("skill", "habit", "watch")
    said = ("buyer", "seller", "missing")
    habits = [
        {field: problem[field] for field in fields if field in problem}
        | {"on_calls": [{field: moment[field] for field in said} for moment in problem["moments"]]}
        for problem in problems
    ]
    connected = with_connected(week_data, order["skills"])[len(order["skills"]) :]
    return order | {
        "connected_skills": connected,
        "habits": [habit for habit in habits if habit["skill"] in order["skills"]],
    }


def pick_lessons(week_data, profile, order, model):
    """Fill one order for one seller.

    Args:
        week_data: The shared data from load_week.
        profile: The seller, from build_profile.
        order: {"skills", "lessons", "why", "habits", "connected_skills"}: the skills, most important first,
            how many lessons, and what goes wrong on each skill.
        model: The chat model.

    Returns:
        (answer, conversation). The answer is {"found", "picks", "missing"}, not checked yet.
    """
    tools = picker_tools(week_data, profile, order)
    messages = [("user", json.dumps(order))]
    answer, messages = run_agent(model, tools, COURSE_PICKER, messages, PickerAnswer)
    for pick in answer["picks"]:
        pick["skill"] = week_data["labels"].get(pick["lesson_id"])
    return answer, messages
