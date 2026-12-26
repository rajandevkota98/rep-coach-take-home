"""The loop between the planner and the course picker."""

from langchain_core.messages import AIMessage

from rep_coach.steps.coach_sellers import coach_seller
from tests.fakes import DEMO, FakeModel, broken, lesson, make_week_data, picks, plan, reply, says

FULL = picks("long", "L0", "L1")
TOO_FEW = picks("L0", "L1", found=False, missing="no third lesson")


def run(folder, planner, picker, **week_details):
    return coach_seller(make_week_data(folder, **week_details), "hugo", [], planner, picker)


def ids(row):
    return [picked["lesson_id"] for picked in row["lessons"]]


def test_found_ends_after_one_round(tmp_path):
    row = run(tmp_path, says(plan()), says(FULL))
    assert (row["planner"], row["picker"], len(row["rounds"])) == ("agent", "agent", 1)
    assert ids(row) == ["long", "L0", "L1"]


def test_the_planner_never_reads_the_sellers_name(tmp_path):
    row = run(tmp_path, says(plan()), says(FULL))
    assert row["name"] and row["name"] not in row["trace"][0]["input"]


def test_not_found_goes_back_and_a_changed_order_is_filled(tmp_path):
    row = run(tmp_path, says(plan(), reply(False)), says(TOO_FEW, FULL))
    assert [round_["found"] for round_ in row["rounds"]] == [False, True]
    assert row["rounds"][0]["missing"] == "no third lesson" and ids(row) == ["long", "L0", "L1"]


def test_the_picker_hears_the_habit_and_the_planner_every_warning(tmp_path):
    warned = picks("long", "L0", "L1", found=False, missing="none trains listening")
    row = run(tmp_path, says(plan(), reply(True)), says(warned))
    assert "talks over the buyer" in row["trace"][1]["input"]
    assert "none trains listening" in row["trace"][2]["input"] and ids(row) == ["long", "L0", "L1"]


def test_an_empty_place_is_filled_from_a_connected_skill_then_from_the_company(tmp_path):
    week_data = make_week_data(tmp_path, items=[lesson("L0"), lesson("near"), lesson("far")])
    skill_of = {"L0": "Active Listening", "near": "Closing", "far": DEMO}
    week_data["labels"].update(skill_of)
    week_data["catalog"] = [row | {"skill": skill_of[row["id"]]} for row in week_data["catalog"]]
    week_data["company"]["Closing"] = {"card_weight": 0, "manager_assigned": 0}
    week_data["links"] = {"Active Listening": {"Closing"}, "Closing": {"Active Listening"}, DEMO: set()}
    row = coach_seller(week_data, "hugo", [], says(plan(), reply(True)), says(picks("L0")))
    assert ids(row) == ["L0", "near", "far"] and "no lesson left" in row["lessons"][2]["reason"]


def test_every_step_is_traced_with_its_input_and_output(tmp_path):
    row = run(tmp_path, says(plan(), reply(False)), says(TOO_FEW, FULL))
    steps = [step["step"] for step in row["trace"]]
    assert steps == ["planner: plan", "course picker", "planner: reply", "course picker"]
    planned, picked, replied, _ = row["trace"]
    assert "seller_data" in planned["input"] and planned["output"]["goal"] == "listens well"
    assert "listen more" in picked["input"] and picked["output"]["missing"] == "no third lesson"
    assert "no third lesson" in replied["input"] and replied["output"]["accept_offer"] is False


def test_an_accepted_offer_is_topped_up_to_three_lessons(tmp_path):
    row = run(tmp_path, says(plan(), reply(True)), says(TOO_FEW))
    assert len(row["rounds"]) == 1 and ids(row) == ["L0", "L1", "L2"]
    assert row["replies"][0]["reason"] == "it fits"


def test_after_three_rounds_the_closest_offer_is_taken(tmp_path):
    row = run(tmp_path, says(plan(), reply(False), reply(False)), says(TOO_FEW, TOO_FEW, TOO_FEW))
    assert len(row["rounds"]) == 3 and ids(row) == ["L0", "L1", "L2"]


def test_found_is_checked_by_code(tmp_path):
    row = run(tmp_path, says(plan(), reply(True)), says(picks("L0", "L1")))
    assert row["rounds"][0]["found"] is False


def test_both_agents_down_means_the_baseline_fills_the_week(tmp_path):
    row = run(tmp_path, broken(), broken())
    assert (row["planner"], row["picker"]) == ("baseline", "baseline")
    assert ids(row) == ["L0", "L1", "L2"]


def test_without_a_planner_the_offer_is_taken_at_once(tmp_path):
    row = run(tmp_path, broken(), says(TOO_FEW))
    assert len(row["rounds"]) == 1 and ids(row) == ["L0", "L1", "L2"]


def test_a_plan_without_real_evidence_falls_back_to_the_baseline(tmp_path):
    row = run(tmp_path, says(plan(evidence=["made-up"])), says(FULL))
    assert row["planner"] == "baseline" and row["plan"]["problems"][0]["evidence"] == ["e1"]


def test_bad_shape_is_sent_back_then_fixed(tmp_path):
    row = run(tmp_path, says(("Plan", {"goal": 1}), plan()), says(FULL))
    assert row["planner"] == "agent" and len(row["trace"][0]["tools"]) == 1


def test_text_without_a_plan_falls_back(tmp_path):
    talker = FakeModel(messages=iter([AIMessage("Hugo should listen more.")]))
    assert run(tmp_path, talker, says(FULL))["planner"] == "baseline"


def test_expired_lessons_and_posts_are_dropped(tmp_path):
    items = [lesson("L0"), lesson("old", expiry="2026-11-16T09:00:00-08:00"), lesson("post", "feedpost")]
    row = run(tmp_path, says(plan(), reply(True)), says(picks("old", "post", "L0")), items=items)
    assert ids(row) == ["L0"] and len(row["drops"]) == 2


def test_a_seller_with_too_few_calls_gets_the_starter_skill(tmp_path):
    week_data = make_week_data(tmp_path)
    week_data["scores"]["hugo"]["Active Listening"]["confidence"] = "low"
    row = coach_seller(week_data, "hugo", [], broken(), broken())
    assert row["plan"]["problems"] == [] and row["plan"]["order"]["skills"] == [DEMO]


def test_an_inactive_seller_gets_no_lessons(tmp_path):
    row = run(tmp_path, says(plan()), says(FULL), active=False)
    assert row["planner"] == "inactive" and row["lessons"] == []
