"""Load the CSE 490 harness so Dudu runs on the code built in class.

Dudu reuses, from harness.py:
    answer()          the agent loop: call the model, run tool calls, repeat
    start_servers()   the MCP client that starts mcp_server.py and lists its tools
    call_model()      one gateway call (also used directly by the verifier)
    append_trace()    every model call and tool call logged to dudu/data/trace.jsonl
    judge()           the router's decision model, used to score proposals when running
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

DUDU_DIR = Path(__file__).resolve().parent
load_dotenv(DUDU_DIR / ".env")

harness_dir = Path(os.path.expanduser(os.environ.get("HARNESS_DIR", ""))).resolve()
if not (harness_dir / "harness.py").is_file():
    sys.exit(f"HARNESS_DIR in dudu/.env must point at the folder holding harness.py (now: {harness_dir})")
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
