"""diagnosis.json: every seller's weakest skills, with the scorecards or roleplays that show them."""

from collections import defaultdict
from statistics import mean

from rep_coach.constant import EVIDENCE_PER_GAP, MAX_GAPS, ROLEPLAYS_FILE
from rep_coach.helpers.files import read_saved


def roleplay_scores(week_data, user_id):
    """Skill -> score and evidence from scored roleplays, for a seller without scored calls."""
    by_skill = defaultdict(list)
    for session in read_saved(week_data["data_folder"], ROLEPLAYS_FILE):
        skill = week_data["labels"].get(session["learning_content_id"])
        if session["user"]["id"] == user_id and session["score"] is not None and skill:
            by_skill[skill].append((float(session["score"]), session["id"]))
    return {
        skill: {
            "score": mean(score for score, _ in marks),
            "evidence": [session_id for _, session_id in sorted(marks)[:EVIDENCE_PER_GAP]],
        }
        for skill, marks in by_skill.items()
    }


def diagnosis_row(week_data, user_id):
    """One seller in the brief's format: up to 3 gaps, weakest first.

    This is only how weak the seller is. The skills to coach also depend on what the company weighs.
    """
    scores = week_data["scores"].get(user_id, {})
    sure = {skill: details for skill, details in scores.items() if details["confidence"] == "high"}
    pool = sure or scores or roleplay_scores(week_data, user_id)
    weakest = sorted(pool, key=lambda skill: (pool[skill]["score"], skill))[:MAX_GAPS]
    gaps = [
        {"skill_id": week_data["skills"][skill], "evidence": pool[skill]["evidence"]} for skill in weakest
    ]
    return {"user_id": user_id, "week": week_data["week"], "gaps": gaps}
