"""Dudu's research tools as an MCP server (stdio).

The researcher and verifier agents start this server through the harness's own MCP
client (harness.start_servers). Any other MCP client can use it too, e.g.:

    .venv/bin/python mcp_server.py      # speaks MCP on stdin/stdout

Each agent starts its own copy of this server, so the tool budget below counts the
calls of one agent. The model is told "at most 8 tool calls" but does not always
listen; here the limit is enforced in code. Once the budget is used up, every tool
answers "budget used up, write your final answer" without doing any work.

    DUDU_TOOL_BUDGET   all tool calls per agent       (default 8)
    DUDU_XHS_BUDGET    Xiaohongshu calls per agent    (default 3; they are the slow ones)
"""

from __future__ import annotations

import functools
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

load_dotenv(Path(__file__).resolve().parent / ".env")

from tools import RESEARCH_TOOLS  # noqa: E402  (keys must be loaded first)

TOOL_BUDGET = int(os.environ.get("DUDU_TOOL_BUDGET") or 8)
XHS_BUDGET = int(os.environ.get("DUDU_XHS_BUDGET") or 3)
used = {"all": 0, "xhs": 0}


def budgeted(function):
    """Wrap a tool so it refuses politely once this agent's budget is used up."""
    slow = function.__name__.startswith("xiaohongshu_")

    @functools.wraps(function)
    def wrapper(*args, **kwargs):
        if used["all"] >= TOOL_BUDGET:
            return json.dumps(
                {
                    "error": f"Tool budget used up ({TOOL_BUDGET} of {TOOL_BUDGET} calls). "
                    "Do not call any more tools. Write your final JSON answer now, "
                    "using only what you already found."
                }
            )
        if slow and used["xhs"] >= XHS_BUDGET:
            return json.dumps(
                {
                    "error": f"Xiaohongshu budget used up ({XHS_BUDGET} calls). "
                    "Use web_search / fetch_page, or write your final answer."
                }
            )
        used["all"] += 1
        if slow:
            used["xhs"] += 1
        reply = function(*args, **kwargs)
        left = TOOL_BUDGET - used["all"]
        if isinstance(reply, str) and left == 0:
            reply += "\n[That was your last tool call. Write your final JSON answer now.]"
        elif isinstance(reply, str) and left <= 2:
            reply += f"\n[{left} tool call(s) left. Finish soon.]"
        return reply

    return wrapper


server = MCPServer(
    "dudu-research",
    instructions="Read-only research tools for checking restaurant info near UW.",
)

for function in RESEARCH_TOOLS:
    # Every tool only reads the web: marked read-only, so the harness treats it that way.
    server.tool(annotations=ToolAnnotations(readOnlyHint=True))(budgeted(function))

if __name__ == "__main__":
    server.run("stdio")
