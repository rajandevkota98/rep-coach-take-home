"""Everything we read from the server, page by page. Never changes anything there."""

import asyncio
import json
from math import ceil

from mcp.shared.exceptions import MCPError

from rep_coach.constant import (
    MCP_MAX_RETRIES,
    MCP_PAGE_SIZE,
    MCP_RETRY_WAIT_SECONDS,
    MCP_RETRYABLE_TEXT,
    MCP_TIMEOUT_SECONDS,
    READ_TOOLS,
    READS_AT_ONCE,
)
from rep_coach.helpers.errors import RepCoachError
from rep_coach.helpers.logs import log
from rep_coach.server.connection import together


def text_of(result) -> str:
    """The text of a tool's reply."""
    return result.content[0].text if result.content else ""


def is_retryable(text: str) -> bool:
    """True when an error message looks temporary."""
    return any(word in text.lower() for word in MCP_RETRYABLE_TEXT)


async def call_read(session, name: str, args: dict | None = None):
    """Call a read tool, retrying on 503 or timeout, and return parsed JSON."""
    if name not in READ_TOOLS:
        raise RepCoachError(f"{name} is not a read tool")
    for attempt in range(1, MCP_MAX_RETRIES + 1):
        try:
            result = await session.call_tool(name, args or {}, read_timeout_seconds=MCP_TIMEOUT_SECONDS)
            text = text_of(result)
            if not result.is_error:
                return json.loads(text)
            if not is_retryable(text):
                raise RepCoachError(f"{name}: {text}")
            error = text
        except (TimeoutError, ConnectionError, MCPError) as err:
            error = repr(err)
        log.warning("%s failed (try %d/%d): %s", name, attempt, MCP_MAX_RETRIES, error)
        await asyncio.sleep(MCP_RETRY_WAIT_SECONDS * attempt)
    raise RepCoachError(f"{name} failed after {MCP_MAX_RETRIES} tries: {error}")


async def read_all(session, name: str, args: dict | None = None) -> list:
    """Read every page of a list tool, several at once, and check that no row is missing."""
    args = (args or {}) | {"page": 1, "page_size": MCP_PAGE_SIZE}
    data = await call_read(session, name, args)
    if isinstance(data, list):
        return data
    if "count" not in data:
        return data["results"]
    rows = list(data["results"])
    if data.get("next"):
        pages = range(2, ceil(data["count"] / len(rows)) + 1)
        others = await together(
            lambda page: call_read(session, name, args | {"page": page}), pages, READS_AT_ONCE
        )
        rows += [row for page in others for row in page["results"]]
    if len(rows) != data["count"]:
        raise RepCoachError(f"{name}: got {len(rows)} rows, server says {data['count']}")
    return rows


async def status_of(session):
    """The simulation's status: current week, time and weekly limit."""
    return await call_read(session, "get_simulation_status")
