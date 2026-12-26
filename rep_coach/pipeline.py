"""The whole project, top to bottom. Each step uses what the earlier steps saved."""

from functools import partial

from rep_coach.constant import (
    ADVANCE_FILE,
    CRITERIA_FILE,
    DATA_FOLDER,
    LESSON_LABELS_FILE,
    RESULTS_FOLDER,
    STATE_FILE,
    WITH_COACH_FILE,
    WITHOUT_COACH_FILE,
)
from rep_coach.helpers.errors import RepCoachError
from rep_coach.helpers.files import (
    is_coached,
    load_json,
    new_run,
    newest_run,
    save_json,
    save_text,
    week_folder,
    week_folders,
)
from rep_coach.helpers.logs import log
from rep_coach.server.connection import on_server
from rep_coach.server.reads import status_of
from rep_coach.steps.advance_week import advance_week
from rep_coach.steps.assign_lessons import assign_lessons
from rep_coach.steps.coach_sellers import coach_sellers
from rep_coach.steps.label_skills import label_skills
from rep_coach.steps.read_calls import read_calls
from rep_coach.steps.take_snapshot import take_snapshot
from rep_coach.steps.write_results import write_results
from rep_coach.true_effect import save_run
from rep_coach.week_data.load_week import load_week


def run_pipeline(advance=False, max_weeks=6, only=None, start_new=False, coaching=True):
    """Coach every seller, week after week, until the simulation ends. Then save the scores for true_effect.

    Args:
        advance: Whether the server may move to the next week. Without it, only this week runs.
        max_weeks: The most weeks to run.
        only: Coach only the sellers with these full names.
        start_new: Start a new run folder instead of continuing the newest one.
        coaching: False lets the weeks pass without lessons, to compare with.
    """
    status = on_server(status_of)
    run_folder = choose_run_folder(status["current_week"], start_new, coaching)
    log.info("this run is saved in %s", run_folder)
    if not coaching:
        copy_labels(newest_run(), run_folder)

    for _ in range(max_weeks):
        if status["complete"]:
            break
        if not coaching:
            pass_week(run_folder, status["current_week"])
        elif not run_week(run_folder, status["current_week"], advance, only):
            return
        status = on_server(status_of)

    if status["complete"]:
        save_final_week(run_folder, status["current_week"])
        if not only:
            save_run(run_folder / DATA_FOLDER, WITH_COACH_FILE if coaching else WITHOUT_COACH_FILE)
        log.info("simulation complete")
        if coaching:
            write_results(run_folder)


def run_week(run_folder, week, advance=False, only=None):
    """Run one week, step by step. Finished steps are skipped, so a rerun continues where it stopped.

    Args:
        run_folder: The run's folder.
        week: The server's current week.
        advance: Whether the server may move to the next week.
        only: Coach only the sellers with these full names.

    Returns:
        True when the week has moved, False when it stopped before that.
    """
    data_folder = week_folder(run_folder / DATA_FOLDER, week)
    results_folder = week_folder(run_folder / RESULTS_FOLDER, week)
    everyone = not only
    step = partial(run_once, results_folder, week)

    step("snapshot", take_snapshot, data_folder.parent)
    step("labels", label_skills, data_folder)
    week_data = load_week(data_folder)
    step("calls", read_calls, week_data, only, finished=everyone)
    step("coach", coach_sellers, week_data, results_folder.parent, only, finished=everyone)
    # Never marked as done: it only sends what the server does not have, also after a reset.
    step("assign", assign_lessons, week_data, results_folder, finished=False)
    if not advance:
        log.info("week %d: coached and assigned. Stopped before advance_week (use --advance).", week)
        return False
    step("advance", advance_week, week, results_folder)
    return True


def pass_week(run_folder, week):
    """Save one week and move on, without giving any lessons."""
    data_folder = week_folder(run_folder / DATA_FOLDER, week)
    results_folder = week_folder(run_folder / RESULTS_FOLDER, week)
    step = partial(run_once, results_folder, week)
    step("snapshot", take_snapshot, data_folder.parent)
    step("labels", label_skills, data_folder)
    if load_week(data_folder)["our_lessons"]:
        raise RepCoachError("this simulation already has lessons from the coach: reset it first")
    step("advance", advance_week, week, results_folder)


def save_final_week(run_folder, week):
    """After the last week nobody is coached, but true_effect needs the final scores."""
    data_folder = week_folder(run_folder / DATA_FOLDER, week)
    step = partial(run_once, week_folder(run_folder / RESULTS_FOLDER, week), week)
    step("snapshot", take_snapshot, data_folder.parent)
    step("labels", label_skills, data_folder)


def run_once(results_folder, week, name, step, *args, finished=True):
    """Run a step, unless state.json says it is already done.

    Args:
        results_folder: The week's results folder, with state.json.
        week: The server's current week.
        name: The step's name in state.json.
        step: The function to run with the args.
        finished: False when the step must run again next time, such as after coaching only some sellers.
    """
    state = load_json(results_folder / STATE_FILE, {"week": week, "done": []})
    if name in state["done"]:
        return
    log.info("week %d: %s", week, step.__name__)
    step(*args)
    if finished:
        state["done"].append(name)
        save_json(results_folder / STATE_FILE, state)


def choose_run_folder(week, start_new=False, coaching=True):
    """The newest run's folder, or a new one.

    Args:
        week: The server's current week. When it is behind the newest run, the server was reset.
        start_new: Always start a new folder.
        coaching: False for a run without coaching. Both kinds never share a folder.
    """
    newest = newest_run(any_kind=True)
    if start_new or not newest:
        return new_run(coaching)
    weeks_done = sum((folder / ADVANCE_FILE).exists() for folder in week_folders(newest / RESULTS_FOLDER))
    same_kind = is_coached(newest) == coaching
    if week < weeks_done or (week == 0 and not same_kind):
        return new_run(coaching)
    if not same_kind:
        raise RepCoachError(
            "the server holds the other kind of run, with or without coaching: reset it first"
        )
    return newest


def copy_labels(coached_run, run_folder):
    """Use the coached run's skill labels, so both runs score the same calls in the same way."""
    if not coached_run:
        return
    for file_name in (LESSON_LABELS_FILE, CRITERIA_FILE):
        source, target = coached_run / DATA_FOLDER / file_name, run_folder / DATA_FOLDER / file_name
        if source.exists() and not target.exists():
            save_text(target, source.read_text())
