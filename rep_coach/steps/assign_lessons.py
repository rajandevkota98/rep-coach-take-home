"""Send the week's lessons to the server, and confirm that every one of them arrived."""

from datetime import datetime, timedelta

from rep_coach.agents.guard import final_check
from rep_coach.constant import (
    ASSIGN_LOG_FILE,
    ASSIGN_TRIES,
    COACH_FILE,
    DUE_DAYS,
    SELLERS_WRITTEN_AT_ONCE,
)
from rep_coach.helpers.errors import RepCoachError
from rep_coach.helpers.files import load_json, read_saved, save_json
from rep_coach.helpers.logs import log
from rep_coach.server.connection import on_server, together
from rep_coach.server.reads import read_all, status_of
from rep_coach.server.writes import send


async def tasks_of(session, user_id):
    """The seller's tasks: (lesson id, when it was last given, when it was finished).

    Giving an unfinished lesson again adds no task: the server only moves last_updated of the old one.
    """
    rows = await read_all(session, "list_tasks", {"user_id": user_id})
    return [
        (
            task["learning_content"]["id"],
            datetime.fromisoformat(task["last_updated"]),
            task.get("completed_at"),
        )
        for task in rows
    ]


async def choose_unsent(session, user_id, lesson_ids, now, week_cap):
    """Split the lessons that still have to go out into (to send, over the weekly limit)."""
    tasks = await tasks_of(session, user_id)
    this_week = [lesson_id for lesson_id, given, done in tasks if given >= now and not done]
    finished = [lesson_id for lesson_id, _, done in tasks if done]
    unsent = [lesson_id for lesson_id in lesson_ids if lesson_id not in this_week + finished]
    room = max(week_cap - len(this_week), 0)
    return unsent[:room], unsent[room:]


async def send_lessons(session, user_id, lesson_ids, now):
    """Send each lesson once. Returns lesson id -> the server's reply."""
    due = (now + timedelta(days=DUE_DAYS)).isoformat()
    replies = {}
    for lesson_id in lesson_ids:
        args = {"learning_content_id": lesson_id, "user_ids": [user_id], "due_date": due}
        replies[lesson_id] = await send(session, "assign_content_to_users", args)
    return replies


async def give_lessons(session, week, user_id, lesson_ids):
    """Send one seller's lessons, then check on the server that they are there.

    Args:
        session: The open MCP session.
        week: The week the plan was made for. Stops if the server has moved on.
        user_id: The seller.
        lesson_ids: The planned lessons.

    Returns:
        A report with "confirmed" (given this week), "failed" (sent but not there) and
        "over_limit" (not sent).
    """
    status = await status_of(session)
    if status["current_week"] != week:
        raise RepCoachError(f"plan is for week {week}, server is at week {status['current_week']}")
    now, week_cap = datetime.fromisoformat(status["now"]), status["max_new_assignments_per_user_per_week"]

    to_send, over_limit = await choose_unsent(session, user_id, lesson_ids, now, week_cap)
    replies = await send_lessons(session, user_id, to_send, now)

    arrived = [lesson_id for lesson_id, given, _ in await tasks_of(session, user_id) if given >= now]
    failed = {lesson_id: reply for lesson_id, reply in replies.items() if lesson_id not in arrived}
    for lesson_id, reply in failed.items():
        log.warning("lesson %s for %s is not in this week's list_tasks: %s", lesson_id, user_id, reply)
    return {
        "user_id": user_id,
        "week": week,
        "confirmed": [lesson_id for lesson_id in lesson_ids if lesson_id in arrived],
        "failed": failed,
        "over_limit": over_limit,
    }


async def give_all(session, week, rows, results_folder):
    """Give every seller their lessons, a few sellers at once. Lessons the server lost are sent again.

    Args:
        session: The open MCP session.
        week: The week the plans were made for.
        rows: user id -> the seller's row, from coach.json.
        results_folder: The week's results folder, for assign_log.json.

    Returns:
        One report per seller, from give_lessons.
    """

    async def give(user_id):
        lesson_ids = [lesson["lesson_id"] for lesson in rows[user_id]["lessons"]]
        for _ in range(ASSIGN_TRIES):
            report = await give_lessons(session, week, user_id, lesson_ids)
            if not report["failed"]:
                break
        return report

    with_lessons = [user_id for user_id, row in rows.items() if row["lessons"]]
    reports = await together(give, with_lessons, SELLERS_WRITTEN_AT_ONCE)
    log_file = results_folder / ASSIGN_LOG_FILE
    save_json(log_file, load_json(log_file, []) + reports)
    return reports


def assign_lessons(week_data, results_folder):
    """Check the saved lessons once more, then assign them. Safe to rerun.

    Args:
        week_data: The shared data from load_week.
        results_folder: The week's results folder, with coach.json.

    Raises:
        RepCoachError: A rule was broken, or a lesson could not be confirmed.
    """
    rows = read_saved(results_folder, COACH_FILE)
    final_check(week_data, rows)
    reports = on_server(lambda session: give_all(session, week_data["week"], rows, results_folder))
    failed = [report["user_id"] for report in reports if report["failed"]]
    if failed:
        raise RepCoachError(f"{len(failed)} sellers not fully assigned; rerun before advancing")
    lessons = sum(len(report["confirmed"]) for report in reports)
    log.info("assigned %d lessons to %d sellers", lessons, len(reports))
