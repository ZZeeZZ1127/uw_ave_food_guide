## Read Me
This is a handpicked food guide for a specicial new friend in mind (and upcoming freshman) at the University of Washington, Seattle. It primarily features recommended restaurants along The Ave, drawing from my personal experiences, recommendations from friends, and trending spots curated from third-party platforms like Xiaohongshu (Rednote). Hope y'all enjoy it! There is now also a **Bellevue** section — use the 🎓 UW Ave / 🌆 Bellevue switch at the top of the page, or open the site with `#bellevue`.

## 读我
这是一份专门为一位新朋友 (还有西雅图华盛顿大学（UW）的新生) 准备的精选美食指南。本指南主要涵盖了 University Way（The Ave）上备受好评的餐厅 (以及一些西雅图其他地方自己品尝过的美食)，所有推荐均结合了我个人的试吃体验、(老吃家)朋友们的极力推荐，以及小红书等第三方平台上的热门宝藏店铺。希望某人 (以及大家) 吃得开心！现在新增了 **Bellevue 板块**：在页面顶部切换「🎓 UW Ave / 🌆 Bellevue」，或者直接打开带 `#bellevue` 的链接。
## Dudu 🐾: the agent that keeps this guide up to date (CSE 490 final project)

Dudu checks each restaurant on the web (Google Places, Tavily, Xiaohongshu), proposes
updates with sources, and writes the ones the owner approves into `js/dudu-updates.js`,
which the site shows as a "🐾 Dudu 最新动态" box on each card. It runs locally with a
review dashboard; see [`dudu/README.md`](dudu/README.md) for how it works.

**Start it**

Needs Python 3.12 ([uv](https://docs.astral.sh/uv/)), access to the CSE 490 LiteLLM
gateway (UW VPN off campus), a Google Places API key and a Tavily API key. The CSE 490
harness Dudu runs on is bundled in `dudu/harness/`.

```bash
cd dudu
uv venv --python 3.12 .venv && uv pip install -r requirements.txt
cp .env.example .env      # fill in the gateway URL + key and both API keys
.venv/bin/python server.py   # open http://127.0.0.1:8765
```

Tick restaurants → **Let Dudu check** → review under **To review** → **Preview site** →
**Publish**. Publish commits and pushes to this GitHub repo, so it needs push access:
graders can stop at **Preview site**. Xiaohongshu search is optional (see `dudu/README.md`).
