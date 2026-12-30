# Dudu 🐾: the food guide's updater agent

Dudu checks each restaurant in `js/restaurants.js` against the web (Google Places,
Tavily search, Xiaohongshu), proposes updates with sources, and writes the ones you
approve into `js/dudu-updates.js`, which the site merges over the hand-written data.
Dudu never edits `js/restaurants.js`.

## Setup (once)

```bash
cd ~/Documents/projects/uw_ave_food_guide/dudu
uv venv --python 3.12 .venv        # Dudu's own Python environment, inside dudu/
uv pip install -r requirements.txt
cp .env.example .env               # then fill in the gateway URL + key and the two API keys
```

## Xiaohongshu (optional)

Without it Dudu still works (web search + Google Places). To add it:

```bash
uv tool install --python 3.12 https://github.com/Panniantong/agent-reach/archive/main.zip
agent-reach add xiaohongshu
agent-reach login xiaohongshu     # log in (QR code) in the browser window it opens
agent-reach xiaohongshu search "西雅图 川宗" --limit 3    # should list notes about the restaurant
```

Everything agent-reach installs lives in `~/.agent-reach/`. Keep its browser open (minimized is fine) while Dudu runs.

## The dashboard (main way to use Dudu)

```bash
.venv/bin/python server.py        # then open http://127.0.0.1:8765
```

- Left: restaurants by region, when Dudu last checked each one, and how many updates
  wait for review. Tick some (or "最久没查的 10 家") and press 🔍 to start a check.
- 探过 / 没去过 on each row: your own mark, click to change it. The site's ZZ stamp, counts and
  "ZZ没去过" follow after 发布. Kept in `js/dudu-updates.js` only where it differs from `restaurants.js`.
- ⚡ 快速检查: status, weekly hours, this week's holidays and the map pin of every restaurant (or
  the ticked ones), from Google only. No agents and no course gateway; all 86 take about 5 seconds.
- Top: live view of the agents while they work (each tool call, hook block, verdict).
- 待审核: each proposal shows what the site says now → what Dudu suggests, its sources,
  the verifier's verdict and reasons. ✓ 批准 / ✎ 修改 / 拒绝.
- 一键批准全部 Google 营业时间 (in 待审核): approves every waiting weekly-hours proposal that came straight
  from Google, in both regions. Addresses, holidays, closures and anything an agent wrote are always one by one.
- 已拦截: what the hooks or the verifier refused, and why.
- 预览网站: the site with your approved updates, before publishing.
- ⏱ Measure: time Dudu on a batch (Start → check → review everything → Stop), and
  enter the same batch done by hand or with ChatGPT. Shows a comparison table and
  chart; `cli.py report` prints it as Markdown. Stored in `data/measurements.json`.
- 发布: commits `js/dudu-updates.js` and pushes; Vercel deploys. It refuses while your
  own site files (index.html, app.js, art.js, hours.js, restaurants.js, styles.css) have uncommitted changes.
  It needs push access to the GitHub repo; without it, stop at 预览网站 / Preview site.

## Run it from the command line

Off campus, connect the UW VPN first (the gateway needs it).

```bash
.venv/bin/python store.py                              # data check: restaurant / overlay / proposal counts
.venv/bin/python cli.py tools                          # smoke-test Places, Tavily, Xiaohongshu
.venv/bin/python cli.py quick                          # quick check of everything (needs only the Google key)
.venv/bin/python cli.py quick --region bellevue        # or one region, or --ids a,b
.venv/bin/python cli.py research --ids 川宗,西安味道     # research two restaurants
.venv/bin/python cli.py research --region ave --limit 5
.venv/bin/python cli.py research --ids 川宗 --no-verify   # skip the verifier
.venv/bin/python cli.py verify                         # verify anything still unverified
.venv/bin/python cli.py proposals                      # what Dudu proposed, with reasons
```

## How it works

```
Google Places ──► code (quick.py): is it the right place? status, map pin (>40 m off?), weekly hours,
      │                            this week's holidays          (the quick check stops here)
      │
      ▼
researcher agents (Qwen, 3 in parallel) ──► holiday notices, deals, events, new dishes, review gist
      │   = harness.answer() + Dudu's MCP research server (Places, Tavily, Xiaohongshu)
      ▼
pre-queue hooks (hooks.py) ──► block: bad format, a source the agent never saw,
      │                         past dates, dishes already listed, no change,
      │                         the wrong place on Google, something you already rejected
      ▼
verifier agent (Haiku) ──► re-opens each source: supported / partly (fixes it) / unsupported (blocks)
      │
      ▼
data/proposals.json ──► you approve in the dashboard ──► js/dudu-updates.js ──► site
```

- Proposals made from Google's data in code skip the verifier (status `pending` at once).
- Google's data counts only if the name matches and the address does too (`match.py`): same street
  number or a pin within 250 m, and no conflicting unit number. Otherwise it is blocked, and the agents never see it.
- Blocked proposals are kept with their reasons, so you can see what Dudu refused.
- A suggestion you rejected is blocked the next time, with the date you rejected it. A different value is
  proposed as usual, and ↩ 撤销 on the rejection makes Dudu forget it.
- New holiday dates are added to the ones on the site that have not passed yet.
- Every model call, tool call, hook block and verdict is in `data/trace.jsonl`.
- Each agent gets at most 8 tool calls (3 on Xiaohongshu), enforced in `mcp_server.py`; after that the
  tools tell it to write its answer. Xiaohongshu replies are cached for 12 hours in `data/xhs_cache/`.
  Change these with `DUDU_TOOL_BUDGET`, `DUDU_XHS_BUDGET`, `DUDU_XHS_CACHE_HOURS` in `.env`.

## Dates and hours in `js/dudu-updates.js`

- `checkedOn`: when each field was last checked against its source (not when you approved it). A check that
  finds nothing new moves these dates too, without a proposal; they go live with the next 发布. A quick check
  only moves status, hours and location.
- `verifiedAt` (最后核实 on the site): the oldest of those dates.
- `hoursWeekly`: `hours` as data, for "open now?": `{"mon": [["11:00", "15:15"], ["17:00", "22:00"]], ..., "sun": []}`.
  `[]` is closed; a closing time earlier than the opening time is after midnight. It is always worked out from
  the `hours` text on saving, and left out if that text cannot be read as a full week.

## Tests

```bash
.venv/bin/python -m unittest test_dudu     # no network, no models, uses a temporary folder
```

## Files

| File | What it is |
|---|---|
| `store.py` | Reads restaurants, reads/writes the overlay and the proposal queue |
| `tools.py` | Research tools: Google Places, Tavily search + page reading, Xiaohongshu |
| `mcp_server.py` | Serves those tools over MCP (stdio), with a per-agent tool budget |
| `bridge.py` | Loads the harness (bundled in `harness/`, or `HARNESS_DIR`) and Dudu's settings |
| `harness/` | A copy of the CSE 490 harness Dudu runs on (`harness.py`, `settings.json`) |
| `quick.py` | The code-only Google checks, and the quick check built on them |
| `match.py` | Is the place Google returned really this restaurant? |
| `researcher.py` | The researcher agents |
| `hours.py` | Google's English hours → "周一至周四 11:00–21:30；周日休息" → `hoursWeekly` |
| `hooks.py` | Pre-queue validation hooks |
| `verifier.py` | The verifier agent |
| `cli.py` | Command line |
| `test_dudu.py` | Tests |
| `server.py` | The dashboard's local web server (FastAPI) |
| `dashboard/index.html` | The dashboard page |
| `data/trace.jsonl` | Every model call and tool call (harness trace format) |
| `schema.py` | Fields Dudu may write and how each one is validated |
| `data/proposals.json` | Local proposal queue (gitignored) |
| `../js/dudu-updates.js` | Approved live info, deployed with the site |
