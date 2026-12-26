"""The only place that writes to the server."""

from rep_coach.constant import MCP_TIMEOUT_SECONDS
from rep_coach.server.reads import text_of


async def send(session, tool, args):
    """Call a write tool once. Returns the server's reply, or the error's name.

    An error does not prove that nothing was saved, so callers always check the server afterwards.
    """
    try:
        return text_of(await session.call_tool(tool, args, read_timeout_seconds=MCP_TIMEOUT_SECONDS))
    except Exception as err:
        return type(err).__name__
