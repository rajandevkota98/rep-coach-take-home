"""Did coaching work? Coached (seller, skill) pairs vs sellers not coached on that skill."""

import argparse
from datetime import datetime
from pathlib import Path
from statistics import mean

from rep_coach.constant import DATA_FOLDER, REPORT_FILE, SETTLE_DAYS, STATUS_FILE
from rep_coach.helpers.errors import RepCoachError
from rep_coach.helpers.files import newest_run, read_saved, save_json, week_folders
from rep_coach.helpers.logs import log, save_logs
from rep_coach.week_data.load_week import load_week, name_of
from rep_coach.week_data.results import compare, split_rows


def coached_pairs(week_data):
    """The (seller, skill) pairs this coach gave a lesson for, from the server's own task list."""
    return {(user_id, skill) for user_id, by_skill in week_data["our_lessons"].items() for skill in by_skill}


def build(all_data_folder):
    """Compare every coached pair with its control group.

    Args:
        all_data_folder: The folder with one snapshot per week. Compares the first week with the last.

    Returns:
        "pairs" (one row per seller and skill), "mean_lift", "pairs_up", "pairs_measured" and "weeks".
    """
    weeks = week_folders(all_data_folder)
    start = datetime.fromisoformat(read_saved(weeks[0], STATUS_FILE)["now"])
    week_data = load_week(weeks[-1])
    pairs = coached_pairs(week_data)
    rows = []
    for user_id, skill in pairs:
        seller_rows, control_rows = split_rows(week_data["all_obs"], user_id, skill, pairs)
        result = compare(seller_rows, control_rows, start, SETTLE_DAYS)
        rows.append({"seller": name_of(week_data, user_id), "skill": skill} | result)
    rows.sort(key=lambda row: (row["seller"], row["skill"]))
    lifts = [row["lift"] for row in rows if row["lift"] is not None]
    return {
        "weeks": len(weeks) - 1,
        "pairs": rows,
        "mean_lift": round(mean(lifts), 2) if lifts else None,
        "pairs_up": sum(1 for lift in lifts if lift > 0),
        "pairs_measured": len(lifts),
    }


def as_table(report):
    """The report as a text table."""
    lines = [f"{'seller':<16}{'skill':<34}{'coached':>16}{'others':>16}{'lift':>7}"]
    for row in report["pairs"]:
        coached = f"{row['coached']['before']} -> {row['coached']['after']}"
        others = f"{row['uncoached']['before']} -> {row['uncoached']['after']}"
        lines.append(f"{row['seller']:<16}{row['skill']:<34}{coached:>16}{others:>16}{row['lift']!s:>7}")
    lines.append(f"mean lift {report['mean_lift']} over {report['pairs_measured']} pairs")
    lines.append(f"{report['pairs_up']} improved more than others")
    return "\n".join(lines)


def main():
    """Read the command line, then save the report and log it."""
    parser = argparse.ArgumentParser(description="Coached vs uncoached score change, out of 5.")
    parser.add_argument("--run", type=Path, default=newest_run(), help="a folder in artifacts/")
    args = parser.parse_args()
    save_logs("report")
    if not args.run:
        raise RepCoachError("there is no run in artifacts/ yet: start one with python -m rep_coach.run")
    report = build(args.run / DATA_FOLDER)
    save_json(args.run / REPORT_FILE, report)
    log.info("report\n%s", as_table(report))


if __name__ == "__main__":
    main()
