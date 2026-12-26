"""Reading calls: which ones, which quotes count, and how they change the choice of skills."""

import pytest

from rep_coach.helpers.errors import AiError, RepCoachError
from rep_coach.helpers.files import save_json
from rep_coach.seller.build_profile import build_profile
from rep_coach.seller.choose_skills import rank_skills, skills_to_rank
from rep_coach.steps.read_calls import find_moments, read_calls
from rep_coach.week_data.calls import choose_calls, saved_calls
from tests.fakes import DEMO, LISTENING, make_week_data, obs

TRANSCRIPT = "[00:04] Hugo: Hi.\n[01:00] Ana: We had a reorg.\n[02:00] Hugo: Okay, noted."


def moment(**changes):
    row = {"buyer": "We had a reorg.", "seller": "Okay, noted.", "went_well": False, "missing": "no question"}
    return row | {"skill": LISTENING} | changes


def call(name, *moments):
    return {"id": name, "date": "2026-11-20", "seller": "Hugo", "transcript": TRANSCRIPT, "moments": moments}


def week_data_with_calls(folder, count):
    """Hugo with scored calls c1, c2 and so on, one per day."""
    week = folder / "week_0"
    week.mkdir()
    week_data = make_week_data(week)
    week_data["obs"]["hugo"] = [
        obs("hugo", f"e{n}")
        | {"call": f"https://x/?callId=c{n}", "started": f"2026-11-{n + 10}T10:00:00-08:00"}
        for n in range(1, count + 1)
    ]
    return week_data


def answers(*moments):
    """A fake ask_json that finds these moments on every call."""

    def ask(system, question, model):
        return model(moments=list(moments))

    return ask


def test_the_newest_calls_are_read(tmp_path):
    week_data = week_data_with_calls(tmp_path, 8)
    week_data["obs"]["hugo"].append(obs("hugo", "e9") | {"call": "no id here"})
    assert choose_calls(week_data, "hugo") == ["c8", "c7", "c6", "c5", "c4", "c3"]


@pytest.mark.parametrize(
    "changes",
    [{"buyer": "We had a merger."}, {"seller": "Got it."}, {"seller": "We had a reorg."}, {"seller": ""}],
)
def test_a_quote_nobody_said_is_dropped(changes):
    ask = answers(moment(**changes))
    assert find_moments(call("c1"), {LISTENING: "listening"}, ask) == []


def test_a_real_quote_is_kept():
    assert find_moments(call("c1"), {LISTENING: ""}, answers(moment())) == [moment()]


def test_a_call_is_read_once_and_a_failed_one_again(tmp_path):
    week_data = week_data_with_calls(tmp_path, 1)
    save_json(tmp_path / "calls" / "c1.json", {k: v for k, v in call("c1").items() if k != "moments"})

    def down(*args):
        raise AiError("down")

    read_calls(week_data, ask=down)
    assert saved_calls(week_data, "hugo") == []
    read_calls(week_data, ask=answers(moment()))
    read_calls(week_data, ask=down)
    assert saved_calls(week_data, "hugo")[0]["moments"] == [moment()]


def test_calls_come_first_then_the_company_then_the_score():
    lowest = [{"skill": DEMO, "score": 0.2}, {"skill": LISTENING, "score": 0.3}]
    same, demo_matters = {DEMO: 1, LISTENING: 1}, {DEMO: 3, LISTENING: 1}

    def order(weights, calls):
        return [row["skill"] for row in rank_skills(lowest, weights, calls)]

    failed = [call("c1", moment())]  # listening went wrong
    assert order(demo_matters, failed) == [LISTENING, DEMO]
    assert order({DEMO: 1, LISTENING: 3}, []) == [LISTENING, DEMO]
    assert order(same, []) == [DEMO, LISTENING]


def test_a_seventh_skill_gets_in_when_it_goes_wrong_on_half_of_the_calls():
    weak = [{"skill": f"S{n}"} for n in range(1, 9)]
    calls = [call("c1", moment(skill="S8"), moment(skill="S7")), call("c2", moment(skill="S8")), call("c3")]
    assert [row["skill"] for row in skills_to_rank(weak, calls)] == ["S1", "S2", "S3", "S4", "S5", "S6", "S8"]
    assert skills_to_rank(weak, []) == weak[:6]


def test_the_profile_uses_the_saved_calls(tmp_path):
    week_data = week_data_with_calls(tmp_path, 1)
    save_json(tmp_path / "calls" / "c1.json", call("c1", moment()))
    profile = build_profile(week_data, "hugo")
    assert profile["moments"][LISTENING][0]["missing"] == "no question"
    assert profile["facts"]["went_wrong_on_calls"] == {LISTENING: 1}


def test_a_misspelled_seller_stops_the_run(tmp_path):
    with pytest.raises(RepCoachError, match="no seller is called Hugoo"):
        read_calls(week_data_with_calls(tmp_path, 1), only=["Hugo", "Hugoo"])
