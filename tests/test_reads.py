import asyncio

import pytest
from mcp.shared.exceptions import RequestTimeoutError

from rep_coach.helpers.errors import RepCoachError
from rep_coach.server import connection, reads
from tests.fake_session import FakeSession

ROWS = [{"id": f"e{i}"} for i in range(1355)]


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(connection, "MCP_FIRST_WAIT_SECONDS", 0)


def test_reads_every_page_with_a_503_in_the_middle():
    session = FakeSession({"list_scorecard_evaluations": ROWS}, fails={("list_scorecard_evaluations", 7): 1})
    rows = asyncio.run(reads.read_all(session, "list_scorecard_evaluations"))
    assert len(rows) == 1355 and len({r["id"] for r in rows}) == 1355
    assert len(session.calls) == 15


def test_gives_up_after_max_retries():
    session = FakeSession({"list_users": ROWS[:5]}, fails={("list_users", 1): 99})
    with pytest.raises(RepCoachError, match="failed after"):
        asyncio.run(reads.read_all(session, "list_users"))
    assert len(session.calls) == reads.MCP_MAX_RETRIES


def test_nine_failures_in_a_row_still_succeed():
    session = FakeSession({"list_users": ROWS[:5]}, fails={("list_users", 1): 9})
    assert len(asyncio.run(reads.read_all(session, "list_users"))) == 5
    assert len(session.calls) == 10


def test_waits_double_up_to_a_limit_and_stop_after_the_last_try(monkeypatch):
    monkeypatch.setattr(connection, "MCP_FIRST_WAIT_SECONDS", 1)
    monkeypatch.setattr(connection.random, "uniform", lambda low, high: high)
    waits = [connection.wait_after(attempt, 10) for attempt in range(1, 11)]
    assert waits == [1, 2, 4, 8, 16, 30, 30, 30, 30, 0]


def test_reset_and_writes_are_not_reads():
    for name in ("reset_simulation", "remove_content_from_tasks", "advance_week"):
        with pytest.raises(RepCoachError, match="not a read tool"):
            asyncio.run(reads.call_read(FakeSession(), name))


def test_missing_tool_stops_the_run():
    session = FakeSession(tools={"list_users"})
    with pytest.raises(RepCoachError, match="missing tools"):
        asyncio.run(connection.check_tools(session))


def test_timeout_is_retried():
    session = FakeSession({"list_users": ROWS[:5]})
    real_call = session.call_tool
    state = {"failed": False}

    async def slow_once(name, args, read_timeout_seconds=None):
        if not state["failed"]:
            state["failed"] = True
            raise RequestTimeoutError(408, "timed out")
        return await real_call(name, args)

    session.call_tool = slow_once
    rows = asyncio.run(reads.read_all(session, "list_users"))
    assert len(rows) == 5


def test_network_errors_are_retried_but_our_errors_and_bugs_are_not(monkeypatch):
    monkeypatch.setattr("rep_coach.server.connection.time.sleep", lambda s: None)
    tries = []

    async def flaky():
        tries.append(1)
        if len(tries) < 2:
            try:
                raise ConnectionError("dns")
            except ConnectionError as err:
                raise ExceptionGroup("x", [err]) from err
        return "ok"

    assert connection.with_retry(flaky) == "ok" and len(tries) == 2

    async def ours():
        raise ExceptionGroup("x", [RepCoachError("wrong week")])

    async def bug():
        raise KeyError("id")

    with pytest.raises(RepCoachError):
        connection.with_retry(ours)
    with pytest.raises(KeyError):
        connection.with_retry(bug)
