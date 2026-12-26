import json
import re
import subprocess
import sys

import pytest

from rep_coach.helpers.errors import RepCoachError, describe
from rep_coach.helpers.files import read_saved


def test_error_line_names_our_file_even_when_a_library_raised(tmp_path):
    (tmp_path / "bad.json").write_text("{")
    with pytest.raises(json.JSONDecodeError) as caught:
        read_saved(tmp_path, "bad.json")
    assert re.match(r"JSONDecodeError \| files\.py:\d+ \| read_saved\(\) \| ", describe(caught.value))


def test_error_line_hides_urls():
    with pytest.raises(RepCoachError) as caught:
        raise RepCoachError("cannot reach https://private.example/mcp")
    assert "private" not in describe(caught.value)


COMMAND = """
import sys, warnings
from pathlib import Path
from rep_coach.helpers import logs
logs.LOGS_DIR = Path(sys.argv[1])
logs.save_logs("run")
logs.log.warning("week %d is late", 3)
warnings.warn("old function")
{crash}
"""


def saved_log(folder, crash):
    """Run a command that crashes, and return its exit code and log file."""
    command = [sys.executable, "-c", COMMAND.format(crash=crash), str(folder / "new" / "logs")]
    done = subprocess.run(command, capture_output=True)
    (path,) = (folder / "new" / "logs").glob("*_run.log")
    return done.returncode, path.read_text()


def test_warnings_and_crashes_are_saved_in_a_new_logs_folder(tmp_path):
    code, text = saved_log(tmp_path, "{}['seller']")
    assert code == 1
    assert "WARNING week 3 is late" in text and "old function" in text
    assert "CRITICAL KeyError" in text and "line 9, in <module>" in text


def test_our_own_error_is_one_line_and_hides_urls(tmp_path):
    code, text = saved_log(tmp_path, "raise logs.RepCoachError('no answer from https://private.example')")
    assert code == 1
    assert "ERROR   RepCoachError" in text and "private" not in text
