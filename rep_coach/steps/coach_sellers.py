"""Make every seller's plan and pick their lessons. Nothing is written to the server."""

from concurrent.futures import ThreadPoolExecutor, as_completed

from rep_coach.agents.baseline import baseline_plan
from rep_coach.agents.conversation import run_agents
from rep_coach.agents.guard import check_plan
from rep_coach.constant import (
    AI_AT_ONCE,
    COACH_FILE,
    DIAGNOSIS_FILE,
    PICKER_MODEL,
    PLANNER_MODEL,
    PLANS_FOLDER,
    TRACES_FOLDER,
)
from rep_coach.helpers.errors import RepCoachError, describe
from rep_coach.helpers.files import load_json, save_json, save_text, week_folder
from rep_coach.helpers.logs import log
from rep_coach.llms.tracing import flush, trace
from rep_coach.llms.usage import cost_line
from rep_coach.seller.build_profile import build_profile
from rep_coach.seller.diagnosis import diagnosis_row
from rep_coach.seller.markdown import plan_markdown, trace_markdown
from rep_coach.week_data.load_week import sellers_by_name


def load_earlier_plans(all_results_folder, week):
    """user id -> the planner's plans from earlier weeks, oldest first."""
    plans_by_seller = {}
    for earlier_week in range(week):
        rows = load_json(week_folder(all_results_folder, earlier_week) / COACH_FILE, {})
        for user_id, row in rows.items():
            plans_by_seller.setdefault(user_id, []).append(row["plan"] | {"week": earlier_week})
    return plans_by_seller


def inactive_row(profile):
    """The result for a seller who left: a diagnosis, but no lessons."""
    plan, _ = check_plan(baseline_plan(profile), profile)
    empty = {key: [] for key in ("lessons", "drops", "rounds", "replies", "trace")}
    return {"planner": "inactive", "picker": "inactive", "plan": plan} | empty


def coach_seller(week_data, user_id, earlier_plans, planner_model=PLANNER_MODEL, picker_model=PICKER_MODEL):
    """Plan and pick lessons for one seller.

    Args:
        week_data: The shared data from load_week.
        user_id: The seller.
        earlier_plans: The planner's earlier plans for this seller, oldest first.
        planner_model: The planner's model name, or a fake model in tests.
        picker_model: The course picker's model name, or a fake model in tests.

    Returns:
        The seller's row in coach.json.
    """
    profile = build_profile(week_data, user_id, earlier_plans)
    name, week = profile["facts"]["name"], week_data["week"]
    who = {"user_id": user_id, "name": name}
    if not profile["facts"]["active"]:
        return who | inactive_row(profile)

    with trace(f"{name}, week {week}", week_data, user_id, profile["facts"]) as span:
        row = run_agents(week_data, profile, planner_model, picker_model)
        if span:
            span.update(output={key: row[key] for key in ("planner", "picker", "plan", "lessons", "drops")})
    for drop in row["drops"]:
        log.info("%s: guard dropped %s", name, drop)
    return who | row


def save_seller(week_data, row, rows, results_folder):
    """Save one seller's trace, row and plan, and log the plan.

    Args:
        week_data: The shared data from load_week.
        row: The seller's result, from coach_seller.
        rows: Every finished seller of this week. Gets the new row.
        results_folder: The week's results folder.
    """
    file_name = f"{row['name']} ({row['user_id']}).md"
    trace_text = trace_markdown(row["name"], week_data["week"], row.pop("trace"))
    save_text(results_folder / TRACES_FOLDER / file_name, trace_text)

    rows[row["user_id"]] = row
    save_json(results_folder / COACH_FILE, rows)

    plan_text = plan_markdown(week_data, row)
    save_text(results_folder / PLANS_FOLDER / file_name, plan_text)
    log.info("plan for %s\n\n%s", row["name"], plan_text)


def save_diagnosis(week_data, all_results_folder):
    """Write diagnosis.json for every seller. The one from week 0 is also saved in the run's main folder."""
    diagnosis = [diagnosis_row(week_data, seller["id"]) for seller in sellers_by_name(week_data)]
    save_json(week_folder(all_results_folder, week_data["week"]) / DIAGNOSIS_FILE, diagnosis)
    if week_data["week"] == 0:
        path = all_results_folder.parent / DIAGNOSIS_FILE
        save_json(path, diagnosis)
        log.info("week 0 diagnosis of %d sellers saved in %s", len(diagnosis), path)


def coach_sellers(
    week_data, all_results_folder, only=None, planner_model=PLANNER_MODEL, picker_model=PICKER_MODEL
):
    """Coach every seller, several at once, saving after each one so a rerun continues.

    Args:
        week_data: The shared data from load_week.
        all_results_folder: The folder with one results folder per week.
        only: Coach only the sellers with these full names.
        planner_model: The planner's model name, or a fake model in tests.
        picker_model: The course picker's model name, or a fake model in tests.
    """
    save_diagnosis(week_data, all_results_folder)  # first, so a seller who fails can't stop it
    results_folder = week_folder(all_results_folder, week_data["week"])
    earlier_plans = load_earlier_plans(all_results_folder, week_data["week"])
    rows = load_json(results_folder / COACH_FILE, {})
    todo = [seller["id"] for seller in sellers_by_name(week_data, only) if seller["id"] not in rows]

    def coach(user_id):
        return coach_seller(week_data, user_id, earlier_plans.get(user_id, []), planner_model, picker_model)

    errors = []
    with ThreadPoolExecutor(AI_AT_ONCE) as pool:
        for job in as_completed([pool.submit(coach, user_id) for user_id in todo]):
            if job.exception():
                log.error("a seller failed: %s", describe(job.exception()))
                errors.append(job.exception())
            else:
                save_seller(week_data, job.result(), rows, results_folder)

    flush()
    log.info(cost_line())
    if errors:
        raise errors[0]
    planners = {row["planner"] for row in rows.values()} - {"inactive"}
    if planners == {"baseline"}:
        (results_folder / COACH_FILE).unlink()  # so the next run asks the AI again
        raise RepCoachError("the AI never answered: check the key and the model, then run again")
    without_ai = sum("baseline" in (row["planner"], row["picker"]) for row in rows.values())
    log.info("%d of %d sellers needed the baseline", without_ai, len(rows))
