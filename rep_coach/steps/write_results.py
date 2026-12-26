"""results.md: the whole run on one page, with every seller's scores, lessons and plans."""

from datetime import datetime
from statistics import mean
from urllib.parse import quote

from rep_coach.constant import (
    ASSIGN_LOG_FILE,
    COACH_FILE,
    DATA_FOLDER,
    PLANS_FOLDER,
    RESULTS_FILE,
    RESULTS_FOLDER,
    SETTLE_DAYS,
    STATUS_FILE,
    TASKS_FILE,
)
from rep_coach.helpers.files import load_json, read_saved, save_text, week_folders
from rep_coach.helpers.logs import log
from rep_coach.week_data.load_week import load_week
from rep_coach.week_data.results import change


def skill_moves(week_data, user_id, start):
    """(before, after) for each of the seller's coached skills that has scores on both sides."""
    rows = week_data["obs"].get(user_id, [])
    moves = [
        change([row for row in rows if row["skill"] == skill], start, SETTLE_DAYS)
        for skill in week_data["our_lessons"].get(user_id, {})
    ]
    return [(move["before"], move["after"]) for move in moves if move["change"] is not None]


def arrived_lessons(folder):
    """The (user id, lesson id) pairs that were confirmed on the server in one week."""
    reports = load_json(folder / ASSIGN_LOG_FILE, [])
    return {(report["user_id"], lesson_id) for report in reports for lesson_id in report["confirmed"]}


def lesson_lines(run_folder, finished):
    """The lessons of the whole run.

    Args:
        run_folder: The run's folder.
        finished: The (user id, lesson id) pairs that were finished.

    Returns:
        user id -> (name, one line per lesson), and every (user id, lesson id) that arrived.
    """
    sellers, given = {}, set()
    for folder in week_folders(run_folder / RESULTS_FOLDER):
        arrived = arrived_lessons(folder)
        given |= arrived
        for user_id, row in load_json(folder / COACH_FILE, {}).items():
            plan = quote(f"{RESULTS_FOLDER}/{folder.name}/{PLANS_FOLDER}/{row['name']} ({user_id}).md")
            week = f"[{folder.name.replace('_', ' ')}]({plan})"
            _, lines = sellers.setdefault(user_id, (row["name"], []))
            for lesson in row["lessons"]:
                pair = user_id, lesson["lesson_id"]
                state = "not sent" if pair not in arrived else "yes" if pair in finished else "no"
                lines.append(f"| {week} | {lesson['skill']} | {lesson['title']} | {state} |")
    return sellers, given


def score_row(name, moves):
    """One line of the score table: the average over the skills."""
    if not moves:
        return f"| {name} | - | - | no calls to compare |"
    before, after = (round(mean(side), 2) for side in zip(*moves, strict=True))
    moved = round(after - before, 2)
    mark = "🟢" if moved > 0 else "🔴" if moved < 0 else "⚪"
    return f"| {name} | {before:.2f} | {after:.2f} | {mark} {moved:+.2f} |"


def results_markdown(week_data, start, sellers, given, finished):
    """The page as text.

    Args:
        week_data: The last week, from load_week.
        start: When the run started.
        sellers: From lesson_lines, like given.
        given: Every (user id, lesson id) that arrived.
        finished: The (user id, lesson id) pairs that were finished.
    """
    coached = sorted((name, user_id, lines) for user_id, (name, lines) in sellers.items() if lines)
    scores = {user_id: skill_moves(week_data, user_id, start) for _, user_id, _ in coached}
    lines = [
        "# Results",
        "",
        f"{len(coached)} sellers coached. They finished {len(given & finished)} of {len(given)} lessons.",
        "",
        f"Scores are out of 5, for the coached skills only. After starts {SETTLE_DAYS} days into the run, so",
        "the lessons have time to work. Scores also move without coaching:",
        "`rep_coach.true_effect` measures the real gain.",
        "",
        "| Seller | Before | After | Change |",
        "|---|---|---|---|",
        *[score_row(name, scores[user_id]) for name, user_id, _ in coached],
        score_row("**All skills**", [move for moves in scores.values() for move in moves]),
        "",
        "## Lessons per seller",
        "",
        "Click a week to read that week's plan.",
    ]
    for name, _, rows in coached:
        lines += ["", f"### {name}", "", "| Week | Skill | Lesson | Finished |", "|---|---|---|---|", *rows]
    return "\n".join(lines) + "\n"


def write_results(run_folder):
    """Write results.md in the run's folder."""
    weeks = week_folders(run_folder / DATA_FOLDER)
    week_data = load_week(weeks[-1])
    start = datetime.fromisoformat(read_saved(weeks[0], STATUS_FILE)["now"])
    finished = {
        (task["user_id"], task["learning_content"]["id"])
        for task in read_saved(weeks[-1], TASKS_FILE)
        if task["completed_at"]
    }
    sellers, given = lesson_lines(run_folder, finished)
    path = run_folder / RESULTS_FILE
    save_text(path, results_markdown(week_data, start, sellers, given, finished))
    log.info("All results are in this one file, click to open it:\n\n  %s\n", path.resolve().as_uri())
