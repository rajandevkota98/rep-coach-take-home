"""One week for every seller: the saved files, reruns and what the planner's tools show."""

import json

import pytest

from rep_coach.agents.planner import planner_tools
from rep_coach.helpers.errors import RepCoachError
from rep_coach.seller.build_profile import build_profile
from rep_coach.steps import coach_sellers as coach
from rep_coach.steps.coach_sellers import coach_sellers, load_earlier_plans
from tests.fakes import LISTENING, broken, make_week_data, obs, picks, plan, says


def test_plans_are_saved_week_by_week_and_reruns_skip_done(tmp_path):
    week_data, runs = make_week_data(tmp_path), tmp_path / "runs"
    coach_sellers(week_data, runs, planner_model=says(plan()), picker_model=says(picks("long", "L0", "L1")))
    first = (runs / "week_0" / "plans" / "Hugo (hugo).md").read_text()
    week_data["week"] = 1
    coach_sellers(week_data, runs, planner_model=says(plan()), picker_model=says(picks("long", "L0", "L1")))
    coach_sellers(week_data, runs, planner_model=broken(), picker_model=broken())

    assert [entry["week"] for entry in load_earlier_plans(runs, 2)["hugo"]] == [0, 1]
    assert (runs / "week_0" / "plans" / "Hugo (hugo).md").read_text() == first
    assert "**Goal:** listens well" in first and "Lesson long" in first
    assert "**Ask:** What did the buyer say?" in first and "**Overdue lessons:** none" in first
    trace = (runs / "week_0" / "traces" / "Hugo (hugo).md").read_text()
    assert "## 1. planner: plan" in trace and "## 2. course picker" in trace
    assert "trace" not in json.loads((runs / "week_0" / "coach.json").read_text())["hugo"]
    diagnosis = json.loads((runs / "week_0" / "diagnosis.json").read_text())
    assert diagnosis == json.loads((tmp_path / "diagnosis.json").read_text())
    assert diagnosis[0]["gaps"] == [{"skill_id": "s1", "evidence": ["e1"]}]


def test_one_crash_does_not_lose_the_other_sellers(tmp_path, monkeypatch):
    week_data, runs = make_week_data(tmp_path), tmp_path / "runs"
    hugo = week_data["users"]["hugo"]
    week_data["users"] |= {name: hugo | {"id": name, "full_name": name} for name in ("ana", "ben", "cleo")}
    real = coach.coach_seller

    def one_crashes(week_data, user_id, *args):
        if user_id == "ben":
            raise ValueError("bug")
        return real(week_data, user_id, *args)

    monkeypatch.setattr(coach, "coach_seller", one_crashes)
    with pytest.raises(ValueError, match="bug"):
        coach_sellers(week_data, runs, planner_model=broken(), picker_model=broken())
    saved = json.loads((runs / "week_0" / "coach.json").read_text())
    assert set(saved) == {"hugo", "ana", "cleo"}
    assert len(json.loads((tmp_path / "diagnosis.json").read_text())) == 4


def test_a_week_without_any_ai_stops_and_the_next_run_asks_again(tmp_path):
    week_data, runs = make_week_data(tmp_path), tmp_path / "runs"
    with pytest.raises(RepCoachError, match="the AI never answered"):
        coach_sellers(week_data, runs, planner_model=broken(), picker_model=broken())
    coach_sellers(week_data, runs, planner_model=says(plan()), picker_model=says(picks("long", "L0", "L1")))
    assert json.loads((runs / "week_0" / "coach.json").read_text())["hugo"]["planner"] == "agent"


def tools(week_data, earlier_plans=()):
    return {
        tool.name: tool for tool in planner_tools(week_data, build_profile(week_data, "hugo", earlier_plans))
    }


def test_manager_reviews_only_show_managers(tmp_path):
    week_data = make_week_data(tmp_path)
    week_data["obs"]["hugo"][0]["reviewer"] = "priya"
    rows = tools(week_data)["get_manager_reviews"].invoke({"skill": LISTENING})
    assert [row["reviewer"] for row in rows] == ["Priya"]


def test_skill_lines_show_the_newest_calls_and_the_worst_older_ones(tmp_path):
    week_data = make_week_data(tmp_path)
    days = {f"n{day}": day for day in range(1, 13)}  # n12 is the newest, n2 the worst of all
    week_data["obs"]["hugo"] = [
        obs("hugo", name, value=0 if name == "n2" else 0.5) | {"started": f"2026-11-{day:02}T10:00:00-08:00"}
        for name, day in days.items()
    ]
    lines = tools(week_data)["get_skill_lines"].invoke({"skill": LISTENING})
    assert [row["evidence_id"] for row in lines["newest"]] == ["n12", "n11", "n10", "n9", "n8", "n7"]
    assert lines["lowest_older"][0]["evidence_id"] == "n2" and len(lines["lowest_older"]) == 3


def test_the_planner_can_look_back_at_any_week(tmp_path):
    earlier_plans = [{"week": 0, "goal": "first"}, {"week": 1, "goal": "second"}]
    look_back = tools(make_week_data(tmp_path), earlier_plans)["get_past_plan"]
    assert look_back.invoke({"week": 0}) == [earlier_plans[0]] and look_back.invoke({"week": 5}) == []
