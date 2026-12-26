"""Skill scores: scorecards become marks on real sales calls, and the plain average of those is the score."""

from collections import defaultdict
from statistics import mean

from rep_coach.constant import CRITERIA_FILE, EVIDENCE_PER_GAP, MIN_SCORED_CALLS, SCORECARDS_FILE
from rep_coach.helpers.files import read_saved


def saved_criteria(data_folder):
    """Scorecard line -> {"weight", "skills"}."""
    return read_saved(data_folder.parent, CRITERIA_FILE)["criteria"]


def card_observations(cards, criteria):
    """Turn scorecards into observations. A line with two skills counts fully for both.

    Args:
        cards: The scorecards from the server.
        criteria: scorecard line -> its skills, from label_scorecard_lines.

    Returns:
        One observation per scorecard line and skill.
    """
    observations = []
    for card in cards:
        reviewer = card["reviewer_user"] or {}
        for line in card["evaluation"]["evaluations"]:
            if line["score"] is None:
                continue
            for skill in criteria.get(line["criterion"], {}).get("skills", []):
                observations.append(
                    {
                        "user_id": card["reviewed_user"]["id"],
                        "skill": skill,
                        "value": line["score"] / line["max_score"],
                        "evidence_id": card["id"],
                        "call": card["url"],
                        "group": (card["scorecard_title"], line["criterion"]),
                        "reviewer": reviewer.get("id"),
                        "started": card["call_started"],
                        "comment": line.get("comment") or "",
                    }
                )
    return observations


def averages(rows, key):
    """Group observations by one field and average their marks.

    Example: averages(observations, "skill") gives each skill's average score.
    """
    groups = defaultdict(list)
    for row in rows:
        groups[row[key]].append(row["value"])
    return {name: mean(values) for name, values in groups.items()}


def week_observations(data_folder):
    """Every sales call mark in one saved week. Roleplays are kept apart, in history.py."""
    return card_observations(read_saved(data_folder, SCORECARDS_FILE), saved_criteria(data_folder))


def call_count(rows):
    """How many different calls the marks come from. One call can have several scorecards."""
    return len({row["call"] for row in rows})


def best_evidence(rows):
    """IDs of the lowest scores, newest first when scores tie."""
    newest_first = sorted(rows, key=lambda row: row["started"], reverse=True)
    lowest_first = sorted(newest_first, key=lambda row: row["value"])
    unique_ids = dict.fromkeys(row["evidence_id"] for row in lowest_first)
    return list(unique_ids)[:EVIDENCE_PER_GAP]


def score_sellers(observations):
    """Score every seller on every skill they have observations for.

    Returns:
        user id -> skill -> {"score", "scored_calls", "confidence", "evidence"}.
    """
    by_seller_and_skill = defaultdict(list)
    for observation in observations:
        by_seller_and_skill[observation["user_id"], observation["skill"]].append(observation)

    scores = defaultdict(dict)
    for (user_id, skill), rows in by_seller_and_skill.items():
        calls = call_count(rows)
        scores[user_id][skill] = {
            "score": round(mean(row["value"] for row in rows), 4),
            "scored_calls": calls,
            "confidence": "high" if calls >= MIN_SCORED_CALLS else "low",
            "evidence": best_evidence(rows),
        }
    return scores
