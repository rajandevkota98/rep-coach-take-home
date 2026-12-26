import asyncio

import pytest

from rep_coach.helpers.errors import RepCoachError
from rep_coach.steps.assign_lessons import give_all, give_lessons
from tests.fake_session import result

NOW = "2026-11-30T09:00:00-08:00"


class FakeServer:
    """Keeps tasks. mode: 'ok', 'hidden_success' (error but saved), 'fail' (error, not saved)."""

    def __init__(self, week=0, tasks=(), mode="ok", new_tasks=(), finished=()):
        self.week, self.mode, self.calls, self.finished = week, mode, [], finished
        old = "2026-11-01T09:00:00-08:00"
        self.tasks = [(t, old) for t in (*tasks, *finished)] + [(t, NOW) for t in new_tasks]

    async def call_tool(self, name, args, read_timeout_seconds=None):
        self.calls.append((name, args))
        if name == "get_simulation_status":
            return result({"current_week": self.week, "now": NOW, "max_new_assignments_per_user_per_week": 3})
        if name == "list_tasks":
            rows = [
                {
                    "id": n,
                    "learning_content": {"id": t},
                    "last_updated": c,
                    "completed_at": c if t in self.finished else None,
                }
                for n, (t, c) in enumerate(self.tasks)
            ]
            return result({"count": len(rows), "next": None, "results": rows})
        if name == "assign_content_to_users":
            if self.mode in ("ok", "hidden_success"):
                lesson_id = args["learning_content_id"]  # an old task is renewed, not doubled
                self.tasks = [row for row in self.tasks if row[0] != lesson_id] + [(lesson_id, NOW)]
            ok = self.mode in ("ok", "silent_drop")
            return result({"ok": True}) if ok else result("Error: 503", is_error=True)
        raise AssertionError(f"unexpected tool {name}")


def run(server, *lesson_ids):
    return asyncio.run(give_lessons(server, 0, "hugo", list(lesson_ids)))


def writes(server):
    return [a for n, a in server.calls if n == "assign_content_to_users"]


def test_assigns_to_named_seller_only_and_confirms():
    server = FakeServer()
    assert run(server, "L0", "L1", "L2")["confirmed"] == ["L0", "L1", "L2"]
    assert all(a["user_ids"] == ["hugo"] and "group_ids" not in a for a in writes(server))
    assert writes(server)[0]["due_date"].startswith("2026-12-07")


def test_never_more_than_three_and_never_advances():
    server = FakeServer()
    report = run(server, "L0", "L1", "L2", "L3")
    assert len(writes(server)) == 3 and report["over_limit"] == ["L3"]
    assert not any(n in ("advance_week", "reset_simulation") for n, _ in server.calls)


def test_a_lesson_given_this_week_is_not_sent_again():
    server = FakeServer(new_tasks=["L1"])
    assert run(server, "L1", "L2")["confirmed"] == ["L1", "L2"]
    assert [a["learning_content_id"] for a in writes(server)] == ["L2"]


def test_an_unfinished_lesson_is_sent_again_and_a_finished_one_never():
    server = FakeServer(tasks=["L1"], finished=["L2"])
    assert run(server, "L1", "L2")["confirmed"] == ["L1"]
    assert [a["learning_content_id"] for a in writes(server)] == ["L1"]


def test_error_that_hides_a_success_is_not_resent():
    server = FakeServer(mode="hidden_success")
    report = run(server, "L0")
    assert report["confirmed"] == ["L0"] and report["failed"] == {} and len(writes(server)) == 1


@pytest.mark.parametrize("mode", ["fail", "silent_drop"])
def test_lesson_missing_from_list_tasks_is_a_failure_and_not_resent(mode):
    server = FakeServer(mode=mode)
    report = run(server, "L0")
    assert report["confirmed"] == [] and list(report["failed"]) == ["L0"] and len(writes(server)) == 1


def test_wrong_week_stops_before_any_write():
    server = FakeServer(week=1)
    with pytest.raises(RepCoachError):
        run(server, "L0")
    assert writes(server) == []


def test_lessons_already_given_this_week_count_against_the_limit():
    server = FakeServer(new_tasks=["X1", "X2"])
    report = run(server, "L0", "L1")
    assert [a["learning_content_id"] for a in writes(server)] == ["L0"] and report["over_limit"] == ["L1"]


def test_a_lesson_the_server_lost_is_sent_again_but_not_forever(tmp_path):
    rows = {"hugo": {"lessons": [{"lesson_id": "L0"}]}}
    server = FakeServer(mode="silent_drop")
    reports = asyncio.run(give_all(server, 0, rows, tmp_path))
    assert list(reports[0]["failed"]) == ["L0"] and len(writes(server)) == 3


def test_several_sellers_at_once_keep_their_own_lessons(tmp_path):
    rows = {f"s{n}": {"lessons": [{"lesson_id": f"L{n}"}]} for n in range(3)} | {"gone": {"lessons": []}}
    server = FakeServer()
    reports = asyncio.run(give_all(server, 0, rows, tmp_path))
    assert [(report["user_id"], report["confirmed"]) for report in reports] == [
        ("s0", ["L0"]),
        ("s1", ["L1"]),
        ("s2", ["L2"]),
    ]
    assert sorted((a["user_ids"][0], a["learning_content_id"]) for a in writes(server)) == [
        ("s0", "L0"),
        ("s1", "L1"),
        ("s2", "L2"),
    ]
