"""The saved calls of each seller: which ones to read, and what went wrong on them."""

import re
from datetime import timedelta

from rep_coach.constant import CALLS_FOLDER, CALLS_TO_READ, RECENT_DAYS
from rep_coach.helpers.files import load_json
from rep_coach.week_data.results import scored_at


def call_id(observation):
    """The call's id inside a scorecard's link, or None."""
    found = re.search(r"callId=([\w-]+)", observation["call"] or "")
    return found and found.group(1)


def call_file(week_data, call):
    """Where one call is saved."""
    return week_data["data_folder"].parent / CALLS_FOLDER / f"{call}.json"


def choose_calls(week_data, user_id):
    """The seller's newest scored calls, newest first."""
    recently = week_data["now"] - timedelta(days=RECENT_DAYS)
    rows = [row for row in week_data["obs"].get(user_id, []) if call_id(row) and scored_at(row) >= recently]
    newest_first = sorted(rows, key=scored_at, reverse=True)
    return list(dict.fromkeys(call_id(row) for row in newest_first))[:CALLS_TO_READ]


def saved_calls(week_data, user_id):
    """The seller's saved calls that the AI has read, newest first."""
    saved = [load_json(call_file(week_data, call), {}) for call in choose_calls(week_data, user_id)]
    return [call for call in saved if "moments" in call]


def bad_moments(calls):
    """Skill -> the moments where it went wrong, newest first."""
    by_skill = {}
    for call in calls:
        for moment in call["moments"]:
            if not moment["went_well"]:
                row = {"call_id": call["id"], "date": call["date"]} | moment
                by_skill.setdefault(moment["skill"], []).append(row)
    return by_skill


def share_gone_wrong(calls, skill):
    """On what share of the calls this skill went wrong, 0 to 1."""
    if not calls:
        return 0
    return len({moment["call_id"] for moment in bad_moments(calls).get(skill, [])}) / len(calls)
