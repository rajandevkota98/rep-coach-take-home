"""Reads and writes our files, and finds the folders of runs and weeks."""

import json
from datetime import datetime

from rep_coach.constant import ARTIFACTS_DIR, NO_COACHING, WEEK_PREFIX


def load_json(path, default):
    """For files that may not exist yet, such as caches and logs."""
    return json.loads(path.read_text()) if path.exists() else default


def read_saved(folder, file_name):
    """For files that must exist: a missing one is an error, not empty data."""
    return json.loads((folder / file_name).read_text())


def save_text(path, text):
    """Write a text file, creating the folder if needed. A crash never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    unfinished = path.with_name(f"{path.name}.tmp")
    unfinished.write_text(text)
    unfinished.replace(path)


def save_json(path, data):
    """Write JSON, creating the folder if needed."""
    save_text(path, json.dumps(data, indent=1))


def is_coached(run_folder):
    """False for the folder of a run without coaching."""
    return not run_folder.name.endswith(NO_COACHING)


def newest_run(any_kind=False):
    """The folder of the newest run, or None. Folders are named by date and time, so the last name wins.

    Args:
        any_kind: Also look at runs without coaching.
    """
    runs = [folder for folder in ARTIFACTS_DIR.glob("20*") if any_kind or is_coached(folder)]
    return max(runs, default=None)


def new_run(coaching=True):
    """Make the folder of a new run: artifacts/<date and time>/."""
    name = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    folder = ARTIFACTS_DIR / (name if coaching else name + NO_COACHING)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def week_folder(folder, week):
    """The folder of one week, such as week_0."""
    return folder / f"{WEEK_PREFIX}{week}"


def week_folders(folder):
    """Saved weeks, oldest first."""
    return sorted(folder.glob(f"{WEEK_PREFIX}*"), key=lambda path: int(path.name.removeprefix(WEEK_PREFIX)))
