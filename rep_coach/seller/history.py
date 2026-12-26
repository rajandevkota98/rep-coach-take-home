"""One seller's history: lessons given and finished, how each skill moves, and roleplay marks."""

from collections import Counter, defaultdict
from datetime import timedelta

from rep_coach.constant import (
    MIN_SCORED_CALLS,
    NEW_DAYS,
    PROGRESS_FILE,
    ROLEPLAYS_FILE,
    TASKS_FILE,
    TIMES_GIVEN,
    TREND_MIN_5,
)
from rep_coach.helpers.files import read_saved
from rep_coach.week_data.lessons import overdue
from rep_coach.week_data.results import change, scored_at
from rep_coach.week_data.scores import call_count


def lesson_record(week_data, user_id):
    """What one seller was given and how much they finish.

    A finished lesson is never given again. An unfinished one may come back after its due date, until it
    was given TIMES_GIVEN times.

    Args:
        week_data: The shared data from load_week.
        user_id: The seller.

    Returns:
        {"tasks", "progress", "finished", "still_open", "taken", "unfinished"}. The last four hold lesson
        IDs. The seller may not get "taken" ones, and "unfinished" ones may come back.
    """
    data_folder, content = week_data["data_folder"], week_data["content"]
    tasks = [task for task in read_saved(data_folder, TASKS_FILE) if task["user_id"] == user_id]
    all_progress = read_saved(data_folder, PROGRESS_FILE)
    progress = [row for row in all_progress if row["user"]["id"] == user_id]
    roleplays = [row for row in read_saved(data_folder, ROLEPLAYS_FILE) if row["user"]["id"] == user_id]

    given = [task["learning_content"]["id"] for task in tasks]
    finished = {task["learning_content"]["id"] for task in tasks if task["completed_at"]}
    finished |= {row["learning_content_id"] for row in progress if row["completed_at"]}
    finished |= {row["learning_content_id"] for row in roleplays}
    still_open = {
        task["learning_content"]["id"]
        for task in tasks
        if not task["completed_at"] and not overdue(task, week_data["now"])
    }
    # Giving a lesson again adds no task: the server only updates the old one.
    renewed = [
        task["learning_content"]["id"]
        for task in tasks
        if not task["completed_at"] and task["last_updated"] != task["created_at"]
    ]
    times = Counter(content.get(lesson_id, lesson_id) for lesson_id in given + renewed)
    enough = {lesson_id for lesson_id in given if times[content.get(lesson_id, lesson_id)] >= TIMES_GIVEN}
    taken = finished | still_open | enough
    return {
        "tasks": tasks,
        "progress": progress,
        "finished": finished,
        "still_open": still_open,
        "taken": taken,
        "unfinished": set(given) - taken,
    }


def finishes_by_type(content, record):
    """Lesson type -> how many the seller finished, of those they got or started themselves.

    Lessons that are still open don't count yet.
    """
    started = {task["learning_content"]["id"] for task in record["tasks"]}
    started |= {row["learning_content_id"] for row in record["progress"]}
    closed = record["finished"] | (started - record["still_open"])
    seen = {}
    for lesson_id in closed & content.keys():
        _, kind = content[lesson_id]
        row = seen.setdefault(kind, {"finished": 0, "given": 0})
        row["given"] += 1
        row["finished"] += lesson_id in record["finished"]
    return seen


def trend(rows, now):
    """Compare the last two weeks with the time before, for one skill.

    Args:
        rows: The seller's sales call marks for the skill.
        now: The current time on the server.

    Returns:
        {"trend", "before_5", "last_2_weeks_5", "new_calls"}. The trend is "growing", "not growing",
        "dropping" or "can't tell yet".
    """
    cut = now - timedelta(days=NEW_DAYS)
    moved = change(rows, cut, wait_days=0)
    new_calls = call_count(row for row in rows if scored_at(row) >= cut)
    if moved["change"] is None or new_calls < MIN_SCORED_CALLS:
        name = "can't tell yet"
    elif moved["change"] >= TREND_MIN_5:
        name = "growing"
    elif moved["change"] <= -TREND_MIN_5:
        name = "dropping"
    else:
        name = "not growing"
    return {
        "trend": name,
        "before_5": moved["before"],
        "last_2_weeks_5": moved["after"],
        "new_calls": new_calls,
    }


def skill_trends(observations, now):
    """Skill -> its trend, for every skill this seller has marks for."""
    by_skill = defaultdict(list)
    for row in observations:
        by_skill[row["skill"]].append(row)
    return {skill: trend(rows, now) for skill, rows in by_skill.items()}


def past_lessons(week_data, tasks):
    """Every lesson already assigned to the seller, by anyone, oldest first."""
    lessons = []
    for task in sorted(tasks, key=lambda task: task["created_at"]):
        lesson = task["learning_content"]
        adder = week_data["users"].get(task["added_by"], {})
        lessons.append(
            {
                "title": lesson["title"],
                "type": lesson["content_type"],
                "skill": week_data["labels"].get(lesson["id"]) or "none",
                "assigned_by": "this coach"
                if task["added_by"] == week_data["me"]
                else adder.get("full_name"),
                "finished": task["completed_at"] and task["completed_at"][:10],
                "overdue": overdue(task, week_data["now"]),
            }
        )
    return lessons


def past_roleplays(week_data, user_id):
    """The seller's scored roleplays, oldest first: the topic and each mark. Practice runs don't count."""
    sessions = [
        session
        for session in read_saved(week_data["data_folder"], ROLEPLAYS_FILE)
        if session["user"]["id"] == user_id and not session["is_practice"] and session["score"] is not None
    ]
    roleplays = []
    for session in sorted(sessions, key=lambda session: session["created_at"]):
        lesson_id = session["learning_content_id"]
        topic, _ = week_data["content"].get(lesson_id, ("a deleted roleplay", None))
        marks = session["evaluation"]["evaluations"]
        roleplays.append(
            {
                "topic": topic,
                "skill": week_data["labels"].get(lesson_id) or "none",
                "date": session["created_at"][:10],
                "marks_5": {mark["criterion"]: mark["score"] for mark in marks},
            }
        )
    return roleplays
