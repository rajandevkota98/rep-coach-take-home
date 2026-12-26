"""One seller's picture: what the planner reads about them, and what our own checks need."""

from collections import Counter, defaultdict

from rep_coach.constant import SKILLS_AT_ONCE
from rep_coach.seller.choose_skills import choose_skills
from rep_coach.seller.diagnosis import roleplay_scores
from rep_coach.seller.history import (
    finishes_by_type,
    lesson_record,
    past_lessons,
    past_roleplays,
    skill_trends,
)
from rep_coach.seller.set_rules import only_short, set_rules
from rep_coach.week_data.calls import bad_moments, saved_calls
from rep_coach.week_data.load_week import name_of


def skills_weakest_first(skills):
    """The seller's scores, out of 5, as the planner reads them."""
    rows = [
        {
            "skill": skill,
            "score_5": round(details["score"] * 5, 2),
            "scored_calls": details["scored_calls"],
            "confidence": details["confidence"],
        }
        for skill, details in skills.items()
    ]
    return sorted(rows, key=lambda row: skills[row["skill"]]["score"])


def scorecards_by_type(observations):
    """How many scorecards of each type the seller has."""
    cards = {(row["evidence_id"], row["group"][0]) for row in observations}
    return dict(Counter(card_type for _, card_type in cards))


def evidence_by_skill(observations):
    """Skill -> the IDs of this seller's own scorecards for it."""
    evidence = defaultdict(set)
    for row in observations:
        evidence[row["skill"]].add(row["evidence_id"])
    return dict(evidence)


def weakest_roleplay_skills(week_data, user_id):
    """The skills of the seller's lowest scored roleplays."""
    marks = roleplay_scores(week_data, user_id)
    return sorted(marks, key=lambda skill: marks[skill]["score"])[:SKILLS_AT_ONCE]


def seller_facts(week_data, user_id, record, calls, moments):
    """What the planner reads about one seller."""
    user = week_data["users"][user_id]
    observations = week_data["obs"].get(user_id, [])
    return {
        "name": user["full_name"],
        "job_title": user["job_position"],
        "manager": name_of(week_data, user["manager_id"]),
        "started_job": user["start_date"],
        "active": user["is_active"],
        "scorecards_by_type": scorecards_by_type(observations),
        "skills_weakest_first": skills_weakest_first(week_data["scores"].get(user_id, {})),
        "skill_trends": skill_trends(observations, week_data["now"]),
        "calls_read": len(calls),
        "went_wrong_on_calls": {
            skill: len({row["call_id"] for row in rows}) for skill, rows in moments.items()
        },
        "roleplays": past_roleplays(week_data, user_id),
        "lessons_already_assigned": past_lessons(week_data, record["tasks"]),
        "our_lessons_and_results": week_data["our_lessons"].get(user_id, {}),
    }


def build_profile(week_data, user_id, earlier_plans=()):
    """Everything about one seller: their history, the skills to work on and the rules.

    Args:
        week_data: The shared data from load_week.
        user_id: The seller.
        earlier_plans: The planner's earlier plans for this seller, oldest first.

    Returns:
        A dict. The planner reads "facts", "rules" and "earlier_plans". "weak_skills" are the up to 3
        skills to work on, "workable" the names they were chosen from. "moments" is what went wrong
        on the calls, per skill. "finishes" is how many lessons of each type the seller finishes.
    """
    observations = week_data["obs"].get(user_id, [])
    skills = week_data["scores"].get(user_id, {})

    record = lesson_record(week_data, user_id)
    record["only_short"] = only_short(week_data, record)
    calls = saved_calls(week_data, user_id)
    moments = bad_moments(calls)

    ranked = choose_skills(week_data, skills, observations, record, calls)
    weak_skills = ranked[:SKILLS_AT_ONCE]
    practised = weakest_roleplay_skills(week_data, user_id)
    rules = set_rules(week_data, skills, weak_skills, observations, record, practised)

    return {
        "user_id": user_id,
        "rules": rules,
        "earlier_plans": list(earlier_plans),
        "record": record,
        "finishes": finishes_by_type(week_data["content"], record),
        "weak_skills": weak_skills,
        "workable": [row["skill"] for row in ranked],
        "calls": calls,
        "moments": moments,
        "evidence": evidence_by_skill(observations),
        "facts": seller_facts(week_data, user_id, record, calls, moments),
    }
