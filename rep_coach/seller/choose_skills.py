"""Which weak skills a seller works on: what fails on calls first, then what the company wants."""

from datetime import timedelta

from rep_coach.constant import FOCUS_LIST_SIZE, OFTEN_WRONG, RECENT_DAYS, WEAK_BELOW
from rep_coach.week_data.calls import share_gone_wrong
from rep_coach.week_data.lessons import open_lessons
from rep_coach.week_data.results import scored_at


def focus_list(skills):
    """One seller's weak skills, lowest score first.

    A skill gets on the list when it has enough scored calls and is under 3 out of 5.

    Args:
        skills: skill -> its score details, from score_sellers.
    """
    sure = {skill: details for skill, details in skills.items() if details["confidence"] == "high"}
    rows = [{"skill": skill} | details for skill, details in sure.items() if details["score"] < WEAK_BELOW]
    return sorted(rows, key=lambda row: (row["score"], -row["scored_calls"], row["skill"]))


def workable_skills(week_data, weak_skills, observations, record):
    """Weak skills we can coach and measure: scored on a recent call, with a lesson left to give."""
    recently = week_data["now"] - timedelta(days=RECENT_DAYS)
    measured = {row["skill"] for row in observations if scored_at(row) >= recently}
    workable = [
        row
        for row in weak_skills
        if row["skill"] in measured and open_lessons(week_data, {"record": record}, [row["skill"]])
    ]
    return workable or weak_skills


def skills_to_rank(weak_skills, calls):
    """The 6 lowest skills, plus any other weak skill that went wrong on at least half of the calls."""
    often_wrong = [
        row for row in weak_skills[FOCUS_LIST_SIZE:] if share_gone_wrong(calls, row["skill"]) >= OFTEN_WRONG
    ]
    return weak_skills[:FOCUS_LIST_SIZE] + often_wrong


def rank_skills(weak_skills, weights, calls):
    """Order the lowest skills: the one that goes wrong on the most calls first.

    Skills with the same number of calls, also those that never went wrong on one, follow the
    company's priority, and then the lowest score.

    Args:
        weak_skills: The seller's lowest skills, from skills_to_rank.
        weights: skill -> company weight.
        calls: The seller's calls, from saved_calls.
    """
    return sorted(
        weak_skills,
        key=lambda row: (
            -share_gone_wrong(calls, row["skill"]),
            -weights[row["skill"]],
            row["score"],
            row["skill"],
        ),
    )


def company_weights(week_data):
    """Skill -> how much the company weighs it, 1 to 3."""
    return {skill: view["card_weight"] for skill, view in week_data["company"].items()}


def choose_skills(week_data, skills, observations, record, calls):
    """Rank the weak skills this seller can work on, most important first.

    Args:
        week_data: The shared data from load_week.
        skills: The seller's scores, from score_sellers.
        observations: The seller's sales call marks.
        record: The seller's lessons, from lesson_record.
        calls: The seller's calls, from saved_calls.

    Returns:
        One row per skill, with its score details. Empty when no skill is weak.
    """
    weak_skills = focus_list(skills)
    workable = workable_skills(week_data, weak_skills, observations, record)
    return rank_skills(skills_to_rank(workable, calls), company_weights(week_data), calls)
