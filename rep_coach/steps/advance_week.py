"""Move the simulation to the next week. This cannot be undone, so it is sent only once."""

import asyncio

from rep_coach.constant import ADVANCE_CHECKS, ADVANCE_FILE, ADVANCE_WAIT_SECONDS
from rep_coach.helpers.errors import RepCoachError
from rep_coach.helpers.files import save_json
from rep_coach.server.connection import on_server
from rep_coach.server.reads import status_of
from rep_coach.server.writes import send


async def wait_until_moved(session, week):
    """True as soon as the server has left the week, False when it never does."""
    for _ in range(ADVANCE_CHECKS):
        if (await status_of(session))["current_week"] != week:
            return True
        await asyncio.sleep(ADVANCE_WAIT_SECONDS)
    return False


async def advance_once(session, week):
    """Send advance_week once, then watch the week. A slow or failed reply never causes a second send.

    Args:
        session: The open MCP session.
        week: The week to close. If the server has already left it, nothing is sent.

    Returns:
        {"summary": the server's reply} or {"note": why nothing was sent}.
    """
    status = await status_of(session)
    if status["current_week"] != week:
        return {"note": f"already at week {status['current_week']}"}
    reply = await send(session, "advance_week", {})
    if not await wait_until_moved(session, week):
        raise RepCoachError(f"advance_week did not move the week: {reply[:200]}")
    return {"summary": reply}


def advance_week(week, results_folder):
    """Close the week and save the server's reply.

    Args:
        week: The week to close.
        results_folder: The week's results folder, for advance.json.

    Raises:
        RepCoachError: The week did not move, or we could not see whether it did.
    """
    try:
        # A retry could send advance_week again while the server is still working on the first one.
        result = on_server(lambda session: advance_once(session, week), tries=1)
    except RepCoachError as err:
        problem = f"{err}. The week may still be moving: check get_simulation_status before a rerun"
        raise RepCoachError(problem) from err
    save_json(results_folder / ADVANCE_FILE, result)
