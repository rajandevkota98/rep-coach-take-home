"""The results page of a whole run."""

import json

from rep_coach.steps.write_results import lesson_lines, results_markdown
from tests.fakes import LISTENING, NOW, make_week_data, obs


def test_the_page_shows_scores_lessons_and_links_to_the_plans(tmp_path):
    week = tmp_path / "runs" / "week_0"
    week.mkdir(parents=True)
    given = [{"lesson_id": name, "skill": LISTENING, "title": name} for name in ("L0", "L1", "L2")]
    (week / "coach.json").write_text(json.dumps({"hugo": {"name": "Hugo", "lessons": given}}))
    (week / "assign_log.json").write_text(json.dumps([{"user_id": "hugo", "confirmed": ["L0", "L1"]}]))
    finished = {("hugo", "L0")}
    week_data = make_week_data(tmp_path) | {"our_lessons": {"hugo": {LISTENING: []}}}
    week_data["obs"]["hugo"].append(obs("hugo", "e9", value=0.6) | {"started": "2027-01-05T10:00:00-08:00"})

    page = results_markdown(week_data, NOW, *lesson_lines(tmp_path, finished), finished)

    assert "1 sellers coached. They finished 1 of 2 lessons." in page
    assert "| Hugo | 1.00 | 3.00 | 🟢 +2.00 |" in page
    assert "[week 0](runs/week_0/plans/Hugo%20%28hugo%29.md)" in page
    assert ["L0 | yes |" in page, "L1 | no |" in page, "L2 | not sent |" in page] == [True] * 3


def test_a_seller_without_earlier_calls_has_no_scores(tmp_path):
    week_data = make_week_data(tmp_path) | {"obs": {}}
    page = results_markdown(week_data, NOW, {"hugo": ("Hugo", ["| a lesson |"])}, set(), set())
    assert "| Hugo | - | - | no calls to compare |" in page
