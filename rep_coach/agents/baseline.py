"""The coach without AI: the same rules, used when an agent fails."""

from rep_coach.agents.guard import check_picks
from rep_coach.seller.set_rules import spare_skills
from rep_coach.week_data.lessons import open_lessons


def heard_on_calls(profile, skill):
    """What was missing the last time this skill went wrong on a call. Empty when no call shows it."""
    moments = profile["moments"].get(skill)
    return moments[0]["missing"] if moments else ""


def baseline_plan(profile):
    """The planner's plan without AI: the top of the focus list, and the normal order.

    It has fewer fields than the planner's plan: it leaves out what only the AI can write."""
    rules = profile["rules"]
    problems = [
        {
            "skill": weak["skill"],
            "evidence": weak["evidence"],
            "habit": heard_on_calls(profile, weak["skill"]),
        }
        for weak in profile["weak_skills"]
    ]
    return {
        "goal": "raise the skills that matter most",
        "problems": problems,
        "order": {"skills": rules["skills"]},
        "manager_watch": f"{rules['skills'][0]} on this week's calls",
        "manager_ask": f"What makes {rules['skills'][0]} hard on your calls?",
    }


def baseline_picks(order, lessons, taught=(), why="one of this week's skills"):
    """The picker without AI: one lesson per skill in the order, in turn: first one they did not
    finish, then the shortest."""
    left, taught, picks = list(lessons), list(taught), []

    def turn(lesson):
        place = order["skills"].index(lesson["skill"])
        return taught.count(lesson["skill"]), place, not lesson.get("unfinished")

    while left and len(picks) < order["lessons"]:
        lesson = min(left, key=turn)
        reason = f"More practice on {lesson['skill']}, {why}."
        if lesson.get("unfinished"):
            reason = f"Given before but not finished, and {lesson['skill']} still needs it."
        picks.append({"lesson_id": lesson["id"], "skill": lesson["skill"], "reason": reason})
        taught.append(lesson["skill"])
        left.remove(lesson)
    return picks


def top_up(picks, skills, count, lessons, why="one of this week's skills"):
    """Add lessons until the week is full, first for skills without one. An offer may hold too few.

    Args:
        picks: The checked picks, each with its "title".
        skills: The skills to add lessons for, most important first.
        count: How many lessons the week needs.
        lessons: Every open lesson for these skills.
        why: Why these skills, for the reason that the seller's plan shows.
    """
    titles = [pick["title"] for pick in picks]
    left = [lesson for lesson in lessons if lesson["title"] not in titles]
    order = {"skills": skills, "lessons": count - len(picks)}
    more = baseline_picks(order, left, [pick["skill"] for pick in picks], why)
    return picks + check_picks(more, order, left)[0]


def fill_week(week_data, profile, picks):
    """Add what is missing: first on the seller's own skills, then on the nearest others."""
    own, count = profile["rules"]["skills"], profile["rules"]["lessons"]
    picks = top_up(picks, own, count, open_lessons(week_data, profile, own))
    spare = spare_skills(week_data, profile["user_id"], own)
    why = "because this week's skills have no lesson left"
    return top_up(picks, spare, count, open_lessons(week_data, profile, spare), why)


def baseline_trace(step, output):
    """The trace of a step where the baseline took over."""
    return {"step": f"{step}: baseline, no AI", "input": "", "tools": [], "output": output, "guard": []}
