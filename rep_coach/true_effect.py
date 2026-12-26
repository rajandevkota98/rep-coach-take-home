"""The true effect of coaching: the same sellers, skills and dates in a run with and a run without coaching.

The simulator repeats itself exactly after a reset, so the difference between two runs is our coaching.

    python -m rep_coach.run --advance                  saves artifacts/evaluation/with_coach.json
    (reset the simulator)
    python -m rep_coach.run --advance --no-coaching    saves artifacts/evaluation/without_coach.json
    python -m rep_coach.true_effect                    compares both
"""

import json
from collections import defaultdict
from datetime import datetime
from statistics import mean

from rep_coach.constant import (
    EVALUATION_DIR,
    SETTLE_DAYS,
    STATUS_FILE,
    WITH_COACH_FILE,
    WITHOUT_COACH_FILE,
)
from rep_coach.helpers.errors import RepCoachError
from rep_coach.helpers.files import read_saved, save_text, week_folders
from rep_coach.helpers.logs import log, save_logs
from rep_coach.week_data.load_week import load_week
from rep_coach.week_data.results import change


def coached_pairs(week_data):
    """The (seller, skill) pairs this coach gave a lesson for, from the server's own task list."""
    return {(user_id, skill) for user_id, by_skill in week_data["our_lessons"].items() for skill in by_skill}


def save_run(all_data_folder, file_name):
    """Keep only what the comparison needs from a finished run: the marks and the coached pairs."""
    weeks = week_folders(all_data_folder)
    week_data = load_week(weeks[-1])
    marks = defaultdict(list)
    for row in week_data["all_obs"]:
        marks[f"{row['user_id']}|{row['skill']}"].append([row["started"], round(row["value"], 4)])
    pairs = sorted(f"{user_id}|{skill}" for user_id, skill in coached_pairs(week_data))
    start = read_saved(weeks[0], STATUS_FILE)["now"]
    run = {"start": start, "coached": pairs, "marks": marks}
    save_text(EVALUATION_DIR / file_name, json.dumps(run))


def rows_of(run, pair):
    """One seller's marks on one skill, in the form results.py uses."""
    return [{"started": started, "value": value} for started, value in run["marks"].get(pair, [])]


def compare_runs(with_coach, without):
    """Compare the scores after the start, pair by pair.

    A seller who was coached in the run without coaching, as one test seller was, is left out.

    Returns:
        "effects" (pair -> difference out of 5), and how many never-coached pairs are "identical" of "others".
    """
    start = datetime.fromisoformat(with_coach["start"])
    left_out = {pair.split("|")[0] for pair in without["coached"]}
    effects, identical, others = {}, 0, 0
    for pair in sorted(with_coach["marks"].keys() | without["marks"].keys()):
        if pair.split("|")[0] in left_out:
            continue
        ours, theirs = rows_of(with_coach, pair), rows_of(without, pair)
        if pair not in with_coach["coached"]:
            others += 1
            identical += sorted(map(str, ours)) == sorted(map(str, theirs))
            continue
        after = [change(rows, start, SETTLE_DAYS)["after"] for rows in (ours, theirs)]
        if None not in after:
            effects[pair] = round(after[0] - after[1], 2)
    return {"effects": effects, "identical": identical, "others": others}


def as_table(result):
    """The result of compare_runs as a text table."""
    effects = result["effects"].values()
    lines = [f"{pair:<60}{effect:>+6.2f}" for pair, effect in result["effects"].items()]
    lines += [
        f"true effect {mean(effects):+.2f} out of 5 over {len(effects)} seller-skill pairs",
        f"{sum(e > 0 for e in effects)} up, {sum(e < 0 for e in effects)} down",
        f"never-coached pairs identical in both runs: {result['identical']} of {result['others']}",
    ]
    return "\n".join(lines)


def main():
    """Compare the two saved runs and log the result."""
    save_logs("true_effect")
    missing = [name for name in (WITH_COACH_FILE, WITHOUT_COACH_FILE) if not (EVALUATION_DIR / name).exists()]
    if missing:
        raise RepCoachError(f"{' and '.join(missing)} missing: finish a run with and one without it first")
    result = compare_runs(
        read_saved(EVALUATION_DIR, WITH_COACH_FILE), read_saved(EVALUATION_DIR, WITHOUT_COACH_FILE)
    )
    if not result["effects"]:
        raise RepCoachError("nothing to compare: no coached skill was scored late enough in both runs")
    log.info("comparison\n%s", as_table(result))


if __name__ == "__main__":
    main()
