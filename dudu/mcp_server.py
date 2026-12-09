"""Dudu's research tools as an MCP server (stdio).

The researcher and verifier agents start this server through the harness's own MCP
client (harness.start_servers). Any other MCP client can use it too, e.g.:

    .venv/bin/python mcp_server.py      # speaks MCP on stdin/stdout
"""

from __future__ import annotations

from pathlib import Path

from dotenv import load_dotenv
from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

load_dotenv(Path(__file__).resolve().parent / ".env")

from tools import RESEARCH_TOOLS  # noqa: E402  (keys must be loaded first)

server = MCPServer(
    "dudu-research",
    instructions="Read-only research tools for checking restaurant info near UW.",
)

for function in RESEARCH_TOOLS:
    # Every tool only reads the web: marked read-only, so the harness treats it that way.
    server.tool(annotations=ToolAnnotations(readOnlyHint=True))(function)

if __name__ == "__main__":
    server.run("stdio")
