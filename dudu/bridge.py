"""Load the CSE 490 harness so Dudu runs on the code built in class.

Dudu reuses, from harness.py:
    answer()          the agent loop: call the model, run tool calls, repeat
                      (both the researcher and the verifier run on it)
    start_servers()   the MCP client that starts mcp_server.py and lists its tools
    append_trace()    every model call and tool call logged to dudu/data/trace.jsonl
    the deny-list     answer() refuses tool names listed in DENY below

A copy of the harness ships in dudu/harness/, so Dudu runs out of the box.
Set HARNESS_DIR in dudu/.env to use a different copy.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

DUDU_DIR = Path(__file__).resolve().parent
load_dotenv(DUDU_DIR / ".env")

BUNDLED_HARNESS = DUDU_DIR / "harness"
configured = os.environ.get("HARNESS_DIR", "").strip()
harness_dir = Path(os.path.expanduser(configured)).resolve() if configured else BUNDLED_HARNESS
if not (harness_dir / "harness.py").is_file():
    if configured and (BUNDLED_HARNESS / "harness.py").is_file():
        print(f"[dudu] HARNESS_DIR {harness_dir} has no harness.py; using the bundled copy in dudu/harness/")
        harness_dir = BUNDLED_HARNESS
    else:
        sys.exit(f"No harness.py in {harness_dir}: leave HARNESS_DIR empty in dudu/.env to use dudu/harness/")
for name in ("LITELLM_BASE_URL", "LITELLM_API_KEY"):
    if not os.environ.get(name):
        sys.exit(f"{name} is missing from dudu/.env (copy it from your harness's .env)")

sys.path.insert(0, str(harness_dir))
import harness  # noqa: E402

# Dudu keeps its own trace next to its data, not in whatever folder it was started from.
(DUDU_DIR / "data").mkdir(exist_ok=True)
harness.TRACE_PATH = DUDU_DIR / "data" / "trace.jsonl"

RESEARCH_MODEL = os.environ.get("DUDU_RESEARCH_MODEL") or "internal/Qwen3.6-35B-A3B"
VERIFY_MODEL = os.environ.get("DUDU_VERIFY_MODEL") or "external/haiku-5-5"

# The harness's own local tools (read/write/run files) must never run inside Dudu,
# even if a model names one that it was not offered: deny them by name.
DENY = {"read_file", "write_file", "execute", "use_skill"}

MCP_SERVERS = {
    "dudu": {"command": sys.executable, "args": [str(DUDU_DIR / "mcp_server.py")]},
}
