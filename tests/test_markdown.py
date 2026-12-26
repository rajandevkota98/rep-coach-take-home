"""The plan that people read, with and without the AI."""

from rep_coach.seller.markdown import plan_markdown
from rep_coach.steps.coach_sellers import coach_seller
from tests.fakes import broken, make_week_data, picks, plan, says

ONLY_FROM_AI = ("**What changed:**", "- Habit:", "- Watch:", "- Next move:", "**Check next week:**")


def plan_text(folder, planner, picker, **week_details):
    week_data = make_week_data(folder, **week_details)
    return plan_markdown(week_data, coach_seller(week_data, "hugo", [], planner, picker))


def test_a_plan_from_the_ai_shows_every_line_and_no_note(tmp_path):
    text = plan_text(tmp_path, says(plan()), says(picks("long", "L0", "L1")))
    assert all(label in text for label in ONLY_FROM_AI) and "**Note:**" not in text


def test_a_plan_without_ai_says_so_once_and_leaves_unknown_lines_out(tmp_path):
    text = plan_text(tmp_path, broken(), broken())
    assert text.count("**Note:** The AI planner gave no usable plan") == 1
    assert not any(label in text for label in ONLY_FROM_AI) and "baseline" not in text


def test_an_inactive_seller_has_a_note(tmp_path):
    text = plan_text(tmp_path, broken(), broken(), active=False)
    assert "**Note:** This seller is inactive" in text and "AI planner" not in text


def test_the_baseline_plan_holds_only_what_it_knows(tmp_path):
    row = coach_seller(make_week_data(tmp_path), "hugo", [], broken(), broken())
    assert set(row["plan"]["problems"][0]) == {"skill", "evidence", "habit", "moments"}
    assert set(row["plan"]["order"]) == {"skills", "lessons"}
    assert not {"what_changed", "check_next_week"} & set(row["plan"])
