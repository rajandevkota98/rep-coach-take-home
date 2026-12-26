"""Did a lesson help? For one seller against sellers not coached on that skill, and over all sellers."""

from collections import defaultdict
from datetime import datetime, timedelta
from functools import cache
from statistics import fmean, mean

from rep_coach.constant import HELP_MIN_5, LESSON_WAIT_DAYS, MIN_AFTER_SCORES, TASKS_FILE
from rep_coach.helpers.files import read_saved
from rep_coach.week_data.lessons import overdue, plain_title, title_and_type

SECONDS_PER_DAY = 86400


@cache
def moment_of(text):
    """The server's date text as a date. Saved, because we read the same dates many times."""
    return datetime.fromisoformat(text.replace(" ", "T"))


def scored_at(observation):
    """When the call happened."""
    return moment_of(observation["started"])


def average_out_of_5(rows):
    """The plain average out of 5, or None without scores."""
    if not rows:
        return None
    return round(fmean(row["value"] for row in rows) * 5, 2)


def change(rows, start, wait_days):
    """How a score moved around a date.

    Args:
        rows: Observations of one skill.
        start: Scores before this date count as before.
        wait_days: Scores in this many days after the start are skipped, so the lesson has time to work.

    Returns:
        {"before", "after", "change", "n_before", "n_after"}. Scores are out of 5.
    """
    settled = start + timedelta(days=wait_days)
    before = [row for row in rows if scored_at(row) < start]
    after = [row for row in rows if scored_at(row) >= settled]
    average_before = average_out_of_5(before)
    average_after = average_out_of_5(after)
    return {
        "before": average_before,
        "after": average_after,
        "change": round(average_after - average_before, 2) if before and after else None,
        "n_before": len(before),
        "n_after": len(after),
    }


def compare(coached_rows, control_rows, start, wait_days):
    """Compare coached scores with a control group over the same dates.

    Returns:
        {"coached", "uncoached", "lift"}. The lift is the coached change minus the control change,
        out of 5, or None when either side has no scores before or after.
    """
    coached = change(coached_rows, start, wait_days)
    control = change(control_rows, start, wait_days)
    lift = None
    if coached["change"] is not None and control["change"] is not None:
        lift = round(coached["change"] - control["change"], 2)
    return {"coached": coached, "uncoached": control, "lift": lift}


def split_rows(observations, user_id, skill, coached_pairs):
    """One skill's observations: this seller's, and the control group's.

    The control group is every seller not coached on this skill. They may be coached on another one,
    so there is still a control group when the whole company is coached.
    """
    same_skill = [row for row in observations if row["skill"] == skill]
    seller_rows = [row for row in same_skill if row["user_id"] == user_id]
    control_rows = [row for row in same_skill if (row["user_id"], skill) not in coached_pairs]
    return seller_rows, control_rows


def verdict(task, seller_rows, control_rows, now):
    """How one lesson turned out.

    Returns:
        (result, lift). The result is "open", "not finished", "too early", "unclear", "helped",
        "no change" or "worse". The lift is None for the first four.
    """
    if not task["completed_at"]:
        return ("not finished" if overdue(task, now) else "open"), None

    given = datetime.fromisoformat(task["created_at"])
    done = datetime.fromisoformat(task["completed_at"])
    if now < done + timedelta(days=LESSON_WAIT_DAYS):
        return "too early", None

    days_to_finish = (done - given).total_seconds() / SECONDS_PER_DAY
    result = compare(seller_rows, control_rows, given, days_to_finish + LESSON_WAIT_DAYS)
    lift = result["lift"]
    if lift is None or result["coached"]["n_after"] < MIN_AFTER_SCORES:
        return "unclear", None
    if lift >= HELP_MIN_5:
        return "helped", lift
    if lift <= -HELP_MIN_5:
        return "worse", lift
    return "no change", lift


def our_lessons(week_data):
    """The lessons this coach gave, each with its verdict: user id -> skill -> list of lessons."""
    all_tasks = read_saved(week_data["data_folder"], TASKS_FILE)
    our_tasks = [task for task in all_tasks if task["added_by"] == week_data["me"]]
    labels = week_data["labels"]
    coached_pairs = {(task["user_id"], labels.get(task["learning_content"]["id"])) for task in our_tasks}

    by_skill = defaultdict(list)
    for row in week_data["all_obs"]:
        by_skill[row["skill"]].append(row)

    results = defaultdict(lambda: defaultdict(list))
    for task in our_tasks:
        user_id, lesson = task["user_id"], task["learning_content"]
        skill = labels.get(lesson["id"])
        if not skill:
            continue
        seller_rows, control_rows = split_rows(by_skill[skill], user_id, skill, coached_pairs)
        result, lift = verdict(task, seller_rows, control_rows, week_data["now"])
        results[user_id][skill].append(
            {
                "title": lesson["title"],
                "type": lesson["content_type"],
                "given": task["created_at"][:10],
                "result": result,
                "lift_5": lift,
            }
        )
    return {user_id: dict(lessons) for user_id, lessons in results.items()}


def summary(row):
    """The numbers the course picker reads."""
    lifts = row["lifts"]
    average = {"average_lift_5": round(mean(lifts), 2)} if lifts else {}
    return {"given": row["given"], "finished": row["finished"], "lifts_measured": len(lifts)} | average


def track_record(week_data):
    """How lessons did so far, over all sellers.

    Returns:
        "lessons": (plain title, type) -> summary, and "types": (skill, type) -> summary.
        Lessons that are still open don't count yet.
    """
    lessons = defaultdict(lambda: {"given": 0, "finished": 0, "lifts": []})
    types = defaultdict(lambda: {"given": 0, "finished": 0, "lifts": []})
    for task in read_saved(week_data["data_folder"], TASKS_FILE):
        lesson = task["learning_content"]
        if not task["completed_at"] and not overdue(task, week_data["now"]):
            continue
        skill = week_data["labels"].get(lesson["id"])
        for row in (lessons[title_and_type(lesson)], types[skill, lesson["content_type"]]):
            row["given"] += 1
            row["finished"] += bool(task["completed_at"])
    for by_skill in week_data["our_lessons"].values():
        for skill, given in by_skill.items():
            for lesson in given:
                if lesson["lift_5"] is not None:
                    lessons[plain_title(lesson["title"]), lesson["type"]]["lifts"].append(lesson["lift_5"])
                    types[skill, lesson["type"]]["lifts"].append(lesson["lift_5"])
    return {
        "lessons": {key: summary(row) for key, row in lessons.items()},
        "types": {key: summary(row) for key, row in types.items()},
    }
