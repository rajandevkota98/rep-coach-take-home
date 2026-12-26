"""The coaching rules for one seller this week: which skills, how many lessons, and what is stuck."""

from datetime import datetime, timedelta

from rep_coach.constant import (
    FOCUS_LIST_SIZE,
    MIN_SCORED_CALLS,
    NEW_DAYS,
    STUCK_FROM_WEEK,
    UNFINISHED_LONG_LIMIT,
)
from rep_coach.seller.choose_skills import focus_list
from rep_coach.seller.history import skill_trends
from rep_coach.week_data.lessons import length, overdue, with_connected
from rep_coach.week_data.results import scored_at
from rep_coach.week_data.scores import call_count, score_sellers


def company_skills(company, skills):
    """For strong sellers: what the company weighs most, the seller's own lowest first when weights tie."""

    def order(skill):
        own_score = skills[skill]["score"] if skill in skills else 1
        return -company[skill]["card_weight"], own_score

    return sorted(company, key=order)[:FOCUS_LIST_SIZE]


def spare_skills(week_data, user_id, skills):
    """Where lessons come from when the seller's skills have none left: the skills themselves, then the
    connected ones, then what the company weighs most."""
    near = with_connected(week_data, skills)
    company = company_skills(week_data["company"], week_data["scores"].get(user_id, {}))
    return near + [skill for skill in company if skill not in near]


def only_short(week_data, record):
    """True when the seller has two or more unfinished long lessons: they first get only short ones.

    A long lesson counts as unfinished when it is overdue, or opened but not finished. Once the seller
    finishes it, even late, long lessons come back.
    """
    long_ids = {lesson["id"] for lesson in week_data["catalog"] if length(lesson) == "long"}
    half_done = {row["learning_content_id"] for row in record["progress"] if not row["completed_at"]}
    late = {task["learning_content"]["id"] for task in record["tasks"] if overdue(task, week_data["now"])}
    return len(long_ids & (half_done | late)) >= UNFINISHED_LONG_LIMIT


def calls_since_first_finished(week_data, tasks, rows, skill):
    """Sales calls scored on a skill since the seller first finished a lesson on it."""
    finished = [
        datetime.fromisoformat(task["completed_at"])
        for task in tasks
        if task["completed_at"] and week_data["labels"].get(task["learning_content"]["id"]) == skill
    ]
    if not finished:
        return 0
    return call_count(row for row in rows if row["skill"] == skill and scored_at(row) > min(finished))


def stuck_skills(week_data, weak_skills, observations, tasks):
    """Weak skills that were already weak two weeks ago and do not grow after a finished lesson."""
    if week_data["week"] < STUCK_FROM_WEEK or not weak_skills:
        return []
    two_weeks_ago = week_data["now"] - timedelta(days=NEW_DAYS)
    older = [row for row in observations if scored_at(row) < two_weeks_ago]
    older_scores = score_sellers(older).get(observations[0]["user_id"], {})
    weak_before = [row["skill"] for row in focus_list(older_scores)]
    trends = skill_trends(observations, week_data["now"])
    return [
        row["skill"]
        for row in weak_skills
        if row["skill"] in weak_before
        and trends[row["skill"]]["trend"] in ("not growing", "dropping")
        and calls_since_first_finished(week_data, tasks, observations, row["skill"]) >= MIN_SCORED_CALLS
    ]


def set_rules(week_data, skills, weak_skills, observations, record, practised=()):
    """What the planner may order this week. The guard and the baseline use the same rules.

    Args:
        week_data: The shared data from load_week.
        skills: The seller's scores, from score_sellers.
        weak_skills: The weak skills the seller works on, at most 3.
        observations: The seller's sales call marks.
        record: The seller's lessons, from lesson_record.
        practised: Skills from scored roleplays, lowest first, for a seller with too few calls.

    Returns:
        {"seller_type", "skills", "lessons", "only_short", "stuck_skills"}. The type is
        "weak skills", "strong" or "too few calls". Skills are most important first.
    """
    rules = {
        "seller_type": "weak skills",
        "skills": [row["skill"] for row in weak_skills],
        "lessons": week_data["week_cap"],
        "only_short": record["only_short"],
        "stuck_skills": [],
    }
    if weak_skills:
        rules["stuck_skills"] = stuck_skills(week_data, weak_skills, observations, record["tasks"])
        return rules
    if any(details["confidence"] == "high" for details in skills.values()):
        return rules | {"seller_type": "strong", "skills": company_skills(week_data["company"], skills)}
    return rules | {"seller_type": "too few calls", "skills": list(practised) or week_data["starters"]}
