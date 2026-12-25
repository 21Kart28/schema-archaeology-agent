"""The same tools the agent has, as an MCP server.

    schema-archaeology my.sqlite mcp          # --v2 for the tools of agent_v2

MCP is the protocol Claude Code, Claude Desktop and other clients use to call
tools that live in another process. The client starts this command and talks to
it over stdin and stdout. Its model then does what the model in agent.py does:
asks for tool calls and reads what comes back.

There is no loop here because the client has its own. Everything else is
shared: every call goes through Toolbox, so queries are read-only and the
verifier checks each claim exactly as it does in the agent loop.

The rows these tools return go to whatever model the client uses.
"""

import asyncio

from mcp import types
from mcp.server import Server
from mcp.server.stdio import stdio_server

from .report import render
from .tools import Toolbox, tool
from .tools_v2 import ToolboxV2

INSTRUCTIONS = """\
Read-only access to one database, and a notebook for what you find in it. Look \
around with the read tools. Record how the tables relate with \
record_relationship and rows that are wrong with record_issue. Every claim is \
re-checked against the data and rejected with a reason if it doesn't hold, so \
don't record guesses. get_report returns everything recorded so far."""

REPORT_TOOL = tool(
    "get_report",
    "Everything recorded so far as Markdown: a diagram of the relationships, the "
    "issues with the queries that prove them, a data dictionary, and the claims "
    "that were rejected.",
    {},
    [],
)


def make_server(db, v2=False):
    """A server for one database. Findings last as long as the process does."""
    box = ToolboxV2(db) if v2 else Toolbox(db)
    # finish is left out. It ends the agent's loop, and there is no loop to end.
    tools = [t for t in box.tools if t["name"] != "finish"] + [REPORT_TOOL]

    async def list_tools(ctx, params):
        return types.ListToolsResult(tools=[types.Tool(**t) for t in tools])

    async def call_tool(ctx, params):
        if params.name == "get_report":
            text, failed = render(box.report, db), False
        elif params.name == "finish":
            text, failed = "error: no such tool: finish", True
        else:
            text, failed = box.call(params.name, params.arguments or {})
        # is_error tells the model the call failed. It can read why and try again.
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=text)], is_error=failed)

    return Server("schema-archaeology", instructions=INSTRUCTIONS,
                  on_list_tools=list_tools, on_call_tool=call_tool)


async def serve(db, v2):
    server = make_server(db, v2)
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


def run(db, v2=False):
    asyncio.run(serve(db, v2))
