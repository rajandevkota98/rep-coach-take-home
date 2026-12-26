"""The order of the steps, reruns, and which folder a run is saved in."""

import pytest

from rep_coach import pipeline
from rep_coach.helpers import files
from rep_coach.helpers.errors import RepCoachError
from rep_coach.helpers.files import save_json
from rep_coach.pipeline import choose_run_folder, pass_week, run_pipeline, run_week, save_final_week

STEPS = ["take_snapshot", "label_skills", "read_calls", "coach_sellers", "assign_lessons", "advance_week"]


@pytest.fixture
def steps_run(monkeypatch):
    """Replaces every step with a fake one, and lists the steps that ran."""
    ran = []

    def fake(name):
        def step(*args):
            ran.append(name)

        step.__name__ = name
        return step

    for name in STEPS:
        monkeypatch.setattr(pipeline, name, fake(name))
    monkeypatch.setattr(pipeline, "load_week", lambda data_folder: {"our_lessons": {}})
    monkeypatch.setattr(pipeline, "save_run", lambda data_folder, file_name: ran.append(file_name))
    monkeypatch.setattr(pipeline, "write_results", lambda run_folder: ran.append("results.md"))
    return ran


def test_steps_run_in_order(tmp_path, steps_run):
    assert run_week(tmp_path, 0, advance=True)
    assert steps_run == STEPS


def test_the_final_week_is_only_saved_for_the_report(tmp_path, steps_run):
    save_final_week(tmp_path, 6)
    assert steps_run == ["take_snapshot", "label_skills"]


def test_crash_then_rerun_continues_without_repeating(tmp_path, steps_run, monkeypatch):
    assign = pipeline.assign_lessons

    def broken(*args):
        raise RepCoachError("assign broke")

    broken.__name__ = "assign_lessons"
    monkeypatch.setattr(pipeline, "assign_lessons", broken)
    with pytest.raises(RepCoachError):
        run_week(tmp_path, 0, advance=True)
    monkeypatch.setattr(pipeline, "assign_lessons", assign)
    run_week(tmp_path, 0, advance=True)
    assert steps_run == STEPS


def test_finished_steps_are_skipped(tmp_path, steps_run):
    done = ["snapshot", "labels", "calls", "coach"]
    save_json(tmp_path / "runs" / "week_0" / "state.json", {"week": 0, "done": done})
    run_week(tmp_path, 0, advance=True)
    assert steps_run == ["assign_lessons", "advance_week"]


def test_lessons_are_sent_again_after_a_reset(tmp_path, steps_run):
    run_week(tmp_path, 0, advance=False)
    run_week(tmp_path, 0, advance=True)  # the server may have lost them: the step itself checks
    assert steps_run == [*STEPS[:5], "assign_lessons", "advance_week"]


def test_without_advance_flag_the_week_never_moves(tmp_path, steps_run):
    assert not run_week(tmp_path, 0, advance=False)
    assert "advance_week" not in steps_run


def test_coaching_some_sellers_leaves_the_week_open_for_the_rest(tmp_path, steps_run):
    run_week(tmp_path, 0, advance=False, only=["Hugo"])
    run_week(tmp_path, 0, advance=False)
    assert steps_run == [*STEPS[:2], *STEPS[2:5] * 2]


@pytest.fixture
def six_weeks(tmp_path, steps_run, monkeypatch):
    """A server that is complete after advance_week ran six times."""

    def status(work):
        week = steps_run.count("advance_week")
        return {"current_week": week, "complete": week == 6}

    monkeypatch.setattr(files, "ARTIFACTS_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "on_server", status)
    return steps_run


def test_the_pipeline_runs_every_week_and_then_saves_the_final_scores(six_weeks):
    run_pipeline(advance=True)
    assert six_weeks == [*STEPS * 6, *STEPS[:2], "with_coach.json", "results.md"]


def test_a_run_without_coaching_gives_no_lessons(six_weeks, tmp_path):
    save_json(tmp_path / "2026-01-01_10-00-00" / "cache" / "labels.json", {"items": {"L1": "Demo"}})
    run_pipeline(advance=True, coaching=False)
    week = ["take_snapshot", "label_skills", "advance_week"]
    assert six_weeks == [*week * 6, *week[:2], "without_coach.json"]
    (labels,) = tmp_path.glob("*_no_coaching/cache/labels.json")
    assert "Demo" in labels.read_text()


def test_only_some_sellers_is_not_saved_as_the_evaluation(six_weeks):
    run_pipeline(advance=True, only=["Hugo"])
    assert "with_coach.json" not in six_weeks


def test_without_coaching_stops_when_the_coach_already_gave_lessons(tmp_path, steps_run, monkeypatch):
    monkeypatch.setattr(pipeline, "load_week", lambda data_folder: {"our_lessons": {"hugo": {}}})
    with pytest.raises(RepCoachError, match="reset it first"):
        pass_week(tmp_path, 0)
    assert "advance_week" not in steps_run


def test_both_kinds_of_run_never_share_a_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(files, "ARTIFACTS_DIR", tmp_path)
    coached = tmp_path / "2026-01-01_10-00-00"
    save_json(coached / "runs" / "week_0" / "advance.json", {})
    with pytest.raises(RepCoachError, match="reset it first"):
        choose_run_folder(1, coaching=False)
    without = choose_run_folder(0, coaching=False)
    assert without.name.endswith("_no_coaching") and choose_run_folder(0, coaching=False) == without
    assert files.newest_run() == coached


def test_a_run_continues_in_its_folder_and_a_reset_starts_a_new_one(tmp_path, monkeypatch):
    monkeypatch.setattr(files, "ARTIFACTS_DIR", tmp_path)
    (tmp_path / "old_runs").mkdir()
    first = choose_run_folder(0)
    assert choose_run_folder(0) == first
    save_json(first / "runs" / "week_0" / "advance.json", {})
    assert choose_run_folder(1) == first
    first.rename(tmp_path / "2026-01-01_10-00-00")
    assert choose_run_folder(0).name > "2026-01-01_10-00-00"
