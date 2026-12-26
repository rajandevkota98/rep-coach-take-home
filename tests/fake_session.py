"""A fake MCP session that serves pages and records calls."""

import json
from types import SimpleNamespace

from rep_coach.constant import READ_TOOLS, WRITE_TOOLS


def result(data, is_error=False):
    text = data if isinstance(data, str) else json.dumps(data)
    return SimpleNamespace(is_error=is_error, content=[SimpleNamespace(text=text)])


class FakeSession:
    def __init__(self, tables=None, fails=None, tools=None):
        self.tables = tables or {}
        self.fails = dict(fails or {})
        self.tools = tools if tools is not None else READ_TOOLS | WRITE_TOOLS
        self.calls = []

    async def list_tools(self):
        return SimpleNamespace(tools=[SimpleNamespace(name=n) for n in self.tools])

    async def call_tool(self, name, args, read_timeout_seconds=None):
        self.calls.append((name, args))
        key = (name, args.get("page"))
        if self.fails.get(key, 0) > 0:
            self.fails[key] -= 1
            return result("Error: 503 Service Unavailable", is_error=True)
        rows = self.tables[name]
        size, page = args["page_size"], args["page"]
        chunk = rows[(page - 1) * size : page * size]
        more = page * size < len(rows)
        return result({"count": len(rows), "next": "x" if more else None, "results": chunk})
