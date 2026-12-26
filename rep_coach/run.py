"""The command line: python -m rep_coach.run --advance"""

import argparse

from rep_coach.helpers.logs import save_logs
from rep_coach.pipeline import run_pipeline


def main():
    """Read the options, then run the pipeline."""
    parser = argparse.ArgumentParser(description="Coach every seller, week by week.")
    parser.add_argument("--advance", action="store_true", help="allow advance_week (cannot be undone)")
    parser.add_argument("--weeks", type=int, default=6, help="most weeks to advance in this run")
    parser.add_argument("--only", help="coach only these sellers, comma-separated full names")
    parser.add_argument("--new", action="store_true", help="start a new run folder")
    parser.add_argument("--no-coaching", action="store_true", help="give no lessons, to compare with")
    args = parser.parse_args()
    if args.no_coaching and (args.only or not args.advance):
        parser.error("--no-coaching needs --advance, and can't be used with --only")
    only = [name.strip() for name in args.only.split(",")] if args.only else None
    save_logs("run")
    run_pipeline(args.advance, args.weeks, only, args.new, not args.no_coaching)


if __name__ == "__main__":
    main()
