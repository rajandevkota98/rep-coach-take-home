"""The week moves once, even when the server's answer is wrong or late."""

import asyncio

import pytest

from rep_coach.helpers.errors import RepCoachError
from rep_coach.steps.advance_week import advance_once
from tests.fake_session import result


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr("rep_coach.steps.advance_week.ADVANCE_WAIT_SECONDS", 0)


class World:
    """advance modes: 'ok', 'error_but_moved', 'error_not_moved'."""

    def __init__(self, week=0, mode="ok"):
        self.week, self.mode, self.calls = week, mode, []

    async def call_tool(self, name, args, read_timeout_seconds=None):
        self.calls.append(name)
        if name == "get_simulation_status":
            return result({"current_week": self.week, "complete": self.week >= 6})
        assert name == "advance_week"
        if self.mode != "error_not_moved":
            self.week += 1
        return result("Error: 503", is_error=True) if self.mode != "ok" else result("week closed")


def test_advance_is_called_once_and_checked():
    world = World()
    assert asyncio.run(advance_once(world, 0)) == {"summary": "week closed"}
    assert world.calls.count("advance_week") == 1 and world.week == 1


def test_advance_error_that_moved_the_week_is_not_repeated():
    world = World(mode="error_but_moved")
    asyncio.run(advance_once(world, 0))
    asyncio.run(advance_once(world, 0))
    assert world.calls.count("advance_week") == 1 and world.week == 1


def test_advance_that_did_not_move_stops_the_run():
    with pytest.raises(RepCoachError):
        asyncio.run(advance_once(World(mode="error_not_moved"), 0))


def test_slow_advance_that_times_out_is_not_sent_again():
    class SlowWorld(World):
        """The client gives up, and the week moves a few status checks later."""

        async def call_tool(self, name, args, read_timeout_seconds=None):
            if name == "advance_week":
                self.calls.append(name)
                raise TimeoutError
            if "advance_week" in self.calls and self.calls.count("get_simulation_status") == 4:
                self.week += 1
            return await super().call_tool(name, args)

    world = SlowWorld()
    asyncio.run(advance_once(world, 0))
    assert world.calls.count("advance_week") == 1 and world.week == 1


def test_never_calls_reset_or_remove():
    world = World()
    for week in range(6):
        asyncio.run(advance_once(world, week))
    assert world.week == 6
    assert set(world.calls) == {"get_simulation_status", "advance_week"}
