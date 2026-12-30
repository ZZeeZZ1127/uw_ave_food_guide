"""Dudu from the command line.

    .venv/bin/python cli.py quick                             # quick check of everything (Google data only)
    .venv/bin/python cli.py research --ids 川宗,西安味道     # check two restaurants
    .venv/bin/python cli.py research --region ave --limit 5   # first 5 Ave restaurants
    .venv/bin/python cli.py research --all                    # everything (86)
    .venv/bin/python cli.py verify                            # verifier on anything unverified
    .venv/bin/python cli.py proposals                         # list the queue
    .venv/bin/python cli.py tools                             # smoke-test each research tool
    .venv/bin/python cli.py report                            # measurements as a Markdown table
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time

import store


def pick(args: argparse.Namespace) -> list[dict]:
    rs = store.load_restaurants()
    if args.ids:
        wanted = [i.strip() for i in args.ids.split(",") if i.strip()]
        index = {r["id"]: r for r in rs}
        missing = [i for i in wanted if i not in index]
        if missing:
            sys.exit(f"unknown restaurant id(s): {', '.join(missing)}")
        return [index[i] for i in wanted]
    if args.region:
        rs = [r for r in rs if r["region"] == args.region]
    if not args.all and args.limit:
        rs = rs[: args.limit]
    return rs


def cmd_quick(args: argparse.Namespace) -> None:
    from dotenv import load_dotenv

    load_dotenv(store.DUDU_DIR / ".env")  # not through bridge.py: this needs no course gateway
    import quick

    args.all = not args.limit
    chosen = pick(args)
    print(f"[dudu] quick check of {len(chosen)} restaurant(s) against Google Maps")
    started = time.time()
    results = asyncio.run(quick.quick_check(chosen, args.concurrency))
    for r in results:
        if r["error"] or r["mismatch"]:
            print(f"[dudu] {r['name']}: {r['error'] or r['mismatch']}")
    print(f"[dudu] done in {time.time() - started:.0f}s: {sum(r['proposals'] for r in results)} to review, "
          f"{sum(r['blocked'] for r in results)} blocked, {sum(bool(r['mismatch']) for r in results)} not matched, "
          f"{sum(bool(r['error']) for r in results)} with errors")


def cmd_research(args: argparse.Namespace) -> None:
    import researcher  # loads the harness; only needed here

    chosen = pick(args)
    print(f"[dudu] checking {len(chosen)} restaurant(s), {args.concurrency} at a time")
    started = time.time()
    results = asyncio.run(researcher.research(chosen, args.concurrency))
    total = sum(r["proposals"] for r in results)
    blocked = sum(r["blocked"] for r in results)
    failed = [r for r in results if r["error"]]
    print(f"[dudu] research done in {time.time() - started:.0f}s: {total} proposals, "
          f"{blocked} blocked by hooks, {len(failed)} with errors")
    if not args.no_verify:
        import verifier

        checked = asyncio.run(verifier.verify([r["id"] for r in chosen], args.concurrency))
        print(f"[dudu] verifier: {sum(c['checked'] for c in checked)} checked, "
              f"{sum(c['blocked'] for c in checked)} blocked")
    print(f"[dudu] total {time.time() - started:.0f}s")


def cmd_verify(args: argparse.Namespace) -> None:
    import verifier

    ids = [i.strip() for i in args.ids.split(",")] if args.ids else None
    checked = asyncio.run(verifier.verify(ids, args.concurrency))
    print(f"[dudu] verifier: {sum(c['checked'] for c in checked)} checked, "
          f"{sum(c['blocked'] for c in checked)} blocked")


def cmd_proposals(args: argparse.Namespace) -> None:
    for p in store.load_proposals():
        if args.status and p["status"] != args.status:
            continue
        value = json.dumps(p["proposed"], ensure_ascii=False)
        print(f"{p['id']}  {p['status']:<10} {p['restaurant']:<28} {p['field']:<13} "
              f"{p['confidence']:.2f}  {value[:70]}")
        why = (p.get("verifier") or {}).get("reason") or "; ".join(p.get("problems") or [])
        if why:
            print(f"{'':12}↳ {why[:110]}")


def cmd_tools(args: argparse.Namespace) -> None:
    from dotenv import load_dotenv

    load_dotenv(store.DUDU_DIR / ".env")
    import tools

    r = store.load_restaurants()[0]
    name_en = r.get("nameEn") or r["name"]
    checks = [
        ("places_lookup", lambda: tools.places_lookup(r["dataAddr"])),
        ("web_search", lambda: tools.web_search(f"{name_en} Seattle hours")),
        ("xiaohongshu_search", lambda: tools.xiaohongshu_search(f"西雅图 {r['name']}")),
    ]
    for name, call in checks:
        out = call()
        ok = '"error"' not in out[:20]
        print(f"{'OK ' if ok else 'ERR'} {name}: {out[:160]}")


def mmss(sec: float) -> str:
    sec = round(sec)
    return f"{sec // 60}:{sec % 60:02d}"


def cmd_report(args: argparse.Namespace) -> None:
    """Print the measurements as a Markdown table, ready for the report."""
    items = store.combined_measurements()
    if not items:
        sys.exit("no measurements yet: use the dashboard's Measure tab")
    print("| Method | Restaurants | Total time | Per restaurant | Hands-on time | Facts correct |")
    print("|---|---|---|---|---|---|")
    for m in items:
        label = "Dudu" if m["kind"] == "dudu" else m.get("label") or m["kind"]
        facts = f"{m['correct']}/{m['total']} ({100 * m['correct'] / m['total']:.0f}%)" if m.get("total") else "n/a"
        hands = m.get("handsOnSeconds", m["seconds"])
        print(f"| {label} | {m['restaurants']} | {mmss(m['seconds'])} | {mmss(m['seconds'] / m['restaurants'])} "
              f"| {mmss(hands)} | {facts} |")
    dudu = [m for m in items if m["kind"] == "dudu"]
    if dudu:
        blocked = sum(m.get("blocked", 0) for m in dudu)
        print(f"\nDudu's hooks and verifier blocked {blocked} proposal(s) before review.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="dudu")
    sub = parser.add_subparsers(dest="command", required=True)

    research = sub.add_parser("research", help="check restaurants and queue proposals")
    research.add_argument("--ids", help="comma-separated restaurant ids")
    research.add_argument("--region", choices=["ave", "bellevue"])
    research.add_argument("--limit", type=int, default=3)
    research.add_argument("--all", action="store_true", help="ignore --limit")
    research.add_argument("--concurrency", type=int, default=3)
    research.add_argument("--no-verify", action="store_true", help="skip the verifier agent")
    research.set_defaults(func=cmd_research)

    quick = sub.add_parser("quick", help="status, hours, holidays and map pin from Google only (no agent)")
    quick.add_argument("--ids", help="comma-separated restaurant ids (default: all)")
    quick.add_argument("--region", choices=["ave", "bellevue"])
    quick.add_argument("--limit", type=int, default=0)
    quick.add_argument("--concurrency", type=int, default=5)
    quick.set_defaults(func=cmd_quick)

    verify = sub.add_parser("verify", help="run the verifier on unverified proposals")
    verify.add_argument("--ids", help="comma-separated restaurant ids (default: all)")
    verify.add_argument("--concurrency", type=int, default=3)
    verify.set_defaults(func=cmd_verify)

    proposals = sub.add_parser("proposals", help="list the proposal queue")
    proposals.add_argument("--status")
    proposals.set_defaults(func=cmd_proposals)

    sub.add_parser("tools", help="smoke-test the research tools").set_defaults(func=cmd_tools)
    sub.add_parser("report", help="measurements as a Markdown table").set_defaults(func=cmd_report)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
