"""Connects to the MCP server and tries again when the network drops."""

import asyncio
import random
import time
from contextlib import asynccontextmanager

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from rep_coach.constant import (
    MCP_FIRST_WAIT_SECONDS,
    MCP_LONGEST_WAIT_SECONDS,
    MCP_MAX_RETRIES,
    MCP_URL,
    READ_TOOLS,
    WRITE_TOOLS,
)
from rep_coach.helpers.errors import RepCoachError, describe
from rep_coach.helpers.logs import log

CODE_BUGS = (KeyError, TypeError, ValueError, AttributeError, IndexError, NameError)


@asynccontextmanager
async def open_session(url: str = MCP_URL):
    """Yield a ready session whose tool list has been checked."""
    if not url:
        raise RepCoachError("MCP_URL is not set in .env")
    async with streamable_http_client(url) as streams:
        async with ClientSession(*streams[:2]) as session:
            await session.initialize()
            await check_tools(session)
            yield session


async def check_tools(session) -> None:
    """Stop if a tool we need is missing."""
    names = {tool.name for tool in (await session.list_tools()).tools}
    missing = (READ_TOOLS | WRITE_TOOLS) - names
    if missing:
        raise RepCoachError(f"missing tools: {sorted(missing)}")


def innermost(err):
    """The real error inside the groups that asyncio wraps around it."""
    while isinstance(err, BaseExceptionGroup) and err.exceptions:
        err = err.exceptions[0]
    return err


def wait_after(attempt, tries):
    """Seconds to wait after a failed try: twice as long each time, up to a limit. Nothing after the last try.

    Up to half is taken off at random, so requests that failed together don't all come back together.
    """
    if attempt >= tries:
        return 0
    longest = min(MCP_FIRST_WAIT_SECONDS * 2 ** (attempt - 1), MCP_LONGEST_WAIT_SECONDS)
    return longest * random.uniform(0.5, 1)


def with_retry(make_coro, tries=MCP_MAX_RETRIES):
    """Our own errors and code bugs stop at once; network errors are retried. Steps must be safe to rerun."""
    for attempt in range(1, tries + 1):
        try:
            return asyncio.run(make_coro())
        except Exception as err:
            inner = innermost(err)
            if isinstance(inner, (RepCoachError, *CODE_BUGS)):
                raise inner from err
            log.warning("server step failed (try %d/%d): %s", attempt, tries, describe(inner))
            time.sleep(wait_after(attempt, tries))
    raise RepCoachError("server unreachable")


async def together(work, items, at_once):
    """Run work(item) for every item, a few at a time. The results keep the order of the items."""
    gate = asyncio.Semaphore(at_once)

    async def one(item):
        async with gate:
            return await work(item)

    return await asyncio.gather(*[one(item) for item in items])


def on_server(work, tries=MCP_MAX_RETRIES):
    """Open a session, run work(session) in it, and retry the whole step if the network drops."""

    async def go():
        async with open_session() as session:
            return await work(session)

    return with_retry(go, tries)
