from datetime import datetime

from rep_coach.report import coached_pairs
from rep_coach.week_data.results import change

START = datetime.fromisoformat("2026-11-30T09:00:00-08:00")


def o(day, value):
    return {"started": f"2026-{day} 10:00:00+00:00", "value": value}


def test_coached_pairs_come_from_the_lessons_we_gave():
    week_data = {"our_lessons": {"hugo": {"Demo": [{"result": "helped"}], "Closing": [{"result": "open"}]}}}
    assert coached_pairs(week_data) == {("hugo", "Demo"), ("hugo", "Closing")}


def test_change_skips_the_settling_weeks():
    rows = [o("11-20", 0.2), o("12-05", 1.0), o("12-20", 0.6)]
    c = change(rows, START, 14)
    assert (c["before"], c["after"], c["change"], c["n_after"]) == (1.0, 3.0, 2.0, 1)
