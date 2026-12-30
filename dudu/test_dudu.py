"""Dudu's tests: no network, no models, and nothing written outside a temporary folder.

    .venv/bin/python -m unittest test_dudu
"""

from __future__ import annotations

import asyncio
import copy
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

# researcher.py and verifier.py load the course gateway's settings through bridge.py;
# the tests replace the agents, so a stand-in is enough.
bridge = types.ModuleType("bridge")
bridge.harness = types.SimpleNamespace(append_trace=lambda *a, **k: None, AGENT={})
bridge.MCP_SERVERS, bridge.DENY = {}, set()
bridge.RESEARCH_MODEL = bridge.VERIFY_MODEL = "test"
sys.modules["bridge"] = bridge

import hooks  # noqa: E402
import hours  # noqa: E402
import match  # noqa: E402
import quick  # noqa: E402
import researcher  # noqa: E402
import server  # noqa: E402
import store  # noqa: E402
import verifier  # noqa: E402

TODAY = "2026-12-29"
R = {
    "id": "rp", "name": "川宗", "nameEn": "Red Pepper", "region": "ave", "category": "chinese",
    "address": "4545 University Way NE", "dataAddr": "Red Pepper, 4545 University Wy NE, Seattle, WA 98105",
    "lat": 47.662684, "lng": -122.313295, "dishes": [],
}
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
PLACE = {
    "name": "Red Pepper", "address": "4545 University Wy NE, Seattle, WA 98105, USA",
    "lat": 47.662684, "lng": -122.313295, "businessStatus": "OPERATIONAL",
    "regularHours": [f"{d}: 11:00 AM – 9:00 PM" for d in DAYS], "thisWeekHours": None,
    "specialDaysThisWeek": [], "url": "https://maps.google.com/?cid=1",
}
HOURS = "每天 11:00–21:00"


class Case(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        d = Path(folder.name)
        for name, value in {
            "OVERLAY_JS": d / "dudu-updates.js", "DATA_DIR": d, "PROPOSALS_JSON": d / "proposals.json",
            "CHECKS_JSON": d / "checks.json", "today": lambda: self.today, "restaurant_index": lambda: {"rp": R},
        }.items():
            patch = mock.patch.object(store, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.today = TODAY
        self.place = copy.deepcopy(PLACE)
        self.before: list[dict] = []  # what Google lists ahead of it

    def quick(self) -> dict:
        with mock.patch.object(quick, "places_search", lambda *a, **k: [*self.before, self.place]):
            return asyncio.run(quick.quick_one(R, "run"))

    def full(self, findings: list[dict] | None) -> dict:
        async def agent(task: str) -> tuple[str, str]:
            self.task = task
            if findings is None:
                raise TimeoutError("no reply")
            return json.dumps({"findings": findings}), "https://example.com/a"

        with mock.patch.object(quick, "places_search", lambda *a, **k: [*self.before, self.place]), \
                mock.patch.object(researcher, "run_agent", agent):
            return asyncio.run(researcher.research_one(R, "run"))

    def proposal(self, field: str) -> dict:
        found = [p for p in store.load_proposals() if p["field"] == field and p["status"] != "rejected"]
        self.assertEqual(len(found), 1, found)
        return found[0]

    def approve(self, p: dict) -> None:
        store.apply_to_overlay("rp", p["field"], p["proposed"], p["sources"], p["createdAt"])
        store.update_proposal(p["id"], status="approved")

    def entry(self) -> dict:
        return store.load_overlay()["rp"]


class RightPlace(Case):
    def test_names(self) -> None:
        for ours, google in [
            ("Taste of Xi'an", "Taste of Xi'an UW 西安味道 (Chinese Noodles · BBQ)"), ("Mee Sum Pastry", "Mee Sum"),
            ("Nuodle Express", "Núodle 牛一嘴"), ("U:Don", "U:Don Fresh Japanese Noodle Station"),
            ("Sizzle and Crunch", "Sizzle&Crunch Vietnamese Grill"), ("E+ Noodles", "E+noodle"),
            ("Nan Hotpot", "Nan Hot Pot"), ("茶百道", "茶百道 TeaByDo Bellevue"),
        ]:
            self.assertTrue(match.same_name(ours, google), (ours, google))
        for ours, google in [
            ("Thai Tom", "Thai Ginger"), ("Red Pepper", "Some Other Cafe"), ("Yu Sushi", "Ku Sushi"),
            ("Korean Tofu House", "Kong Tofu House"), ("川宗", "川渝食府"),
        ]:
            self.assertFalse(match.same_name(ours, google), (ours, google))

    def test_addresses(self) -> None:
        self.assertTrue(match.same_address("4545 University Way NE", "4545 University Wy NE, Seattle", 900))
        self.assertTrue(match.same_address("Bellevue Square", "188 Bellevue Square, Bellevue", 41))
        self.assertFalse(match.same_address("1075 Bellevue Way NE", "11102 NE 10th St #101", 826))
        self.assertFalse(match.same_address("12816 SE 38th St, Unit K", "12816 SE 38th St Unit A", 61))

    def test_wrong_place_is_blocked_and_changes_nothing(self) -> None:
        store.apply_to_overlay("rp", "hours", HOURS, [], "2026-12-01")
        self.place.update(name="Some Other Cafe", businessStatus="CLOSED_PERMANENTLY")
        result = self.quick()
        self.assertEqual(result["proposals"], 0)
        p = self.proposal("status")
        self.assertEqual(p["status"], "blocked")
        self.assertIn("Some Other Cafe", p["problems"][0])
        self.assertEqual(self.entry()["verifiedAt"], "2026-12-01")

    def test_the_matching_result_is_used_even_if_not_first(self) -> None:
        self.before = [{**PLACE, "name": "Some Other Cafe", "businessStatus": "CLOSED_PERMANENTLY"}]
        self.assertIsNone(self.quick()["mismatch"])
        self.assertEqual([p["field"] for p in store.load_proposals()], ["hours"])

    def test_wrong_place_never_reaches_the_agents(self) -> None:
        self.place["name"] = "Some Other Cafe"
        self.full([])
        self.assertIn("no Google Maps match", self.task)
        self.assertNotIn("Some Other Cafe", self.task)
        self.assertIsNone(store.load_checks()["rp"]["place"])

    def test_approved_move_is_used_for_the_next_check(self) -> None:
        self.place.update(address="1 New St, Seattle, WA", lat=47.67)
        self.quick()
        self.approve(self.proposal("location"))  # approved over the block
        self.assertIsNone(self.quick()["mismatch"])


class Holidays(Case):
    def setUp(self) -> None:
        super().setUp()
        self.place.update(specialDaysThisWeek=["2027-01-01"], thisWeekHours=["Friday: Closed"])

    def test_dates_already_on_the_site_are_kept(self) -> None:
        store.apply_to_overlay("rp", "holidayHours", [
            {"date": "2026-12-25", "text": "休息"}, {"date": "2027-01-18", "text": "休息"}], [], "2026-12-10")
        self.quick()
        dates = [h["date"] for h in self.proposal("holidayHours")["proposed"]]
        self.assertEqual(dates, ["2027-01-01", "2027-01-18"])  # the past one goes, the future one stays

    def test_nothing_new_makes_no_proposal(self) -> None:
        store.apply_to_overlay("rp", "holidayHours", [
            {"date": "2026-12-25", "text": "休息"}, {"date": "2027-01-01", "text": "休息"}], [], "2026-12-10")
        self.quick()
        self.assertNotIn("holidayHours", [p["field"] for p in store.load_proposals()])

    def test_verifier_fix_keeps_them_too(self) -> None:
        site = [{"date": "2027-01-18", "text": "休息"}]
        p = {"field": "holidayHours", "current": site, "proposed": site, "confidence": 1,
             "sources": [{"url": "https://example.com/a"}], "origin": "researcher"}
        ctx = {"today": store.dt.date.fromisoformat(TODAY), "corpus": "https://example.com/a", "restaurant": R, "entry": {}}
        fix = [{"date": "2027-01-01", "text": "11:00–15:00"}]
        changes = verifier.apply_verdict(p, {"verdict": "partly", "fixedValue": fix}, ctx)
        self.assertEqual(changes["proposed"], fix + site)


class Rejected(Case):
    def reject(self, field: str) -> None:
        store.update_proposal(self.proposal(field)["id"], status="rejected", decidedAt="2026-12-09T10:00:00")

    def test_same_suggestion_is_blocked_next_time(self) -> None:
        self.quick()
        self.reject("hours")
        self.quick()
        p = self.proposal("hours")
        self.assertEqual((p["status"], p["problems"]), ("blocked", ["you rejected this on 2026-12-09"]))

    def test_a_different_value_is_proposed_again(self) -> None:
        self.quick()
        self.reject("hours")
        self.place["regularHours"][6] = "Sunday: Closed"
        self.quick()
        self.assertEqual(self.proposal("hours")["status"], "pending")

    def test_lists_and_wording(self) -> None:
        no = hooks._already_rejected
        a, b = {"text": "学生 9 折"}, {"text": "学生 8 折"}
        self.assertTrue(no("deals", [a], None, [a, b]))
        self.assertFalse(no("deals", [b], None, [a]))
        self.assertTrue(no("reviewSummary", "分量大、价格实惠，服务友好", None, "分量大，价格实惠、服务友好。"))
        self.assertFalse(no("reviewSummary", "排队很久，服务一般", None, "分量大，价格实惠"))


class Dates(Case):
    def test_date_is_the_check_not_the_approval(self) -> None:
        self.quick()
        self.today = "2027-01-05"
        self.approve(self.proposal("hours"))
        self.assertEqual(self.entry()["verifiedAt"], TODAY)

    def test_unchanged_check_moves_the_date(self) -> None:
        store.apply_to_overlay("rp", "hours", HOURS, [], "2026-12-01")
        self.assertEqual(self.quick()["proposals"], 0)
        self.assertEqual(self.entry()["verifiedAt"], TODAY)

    def test_quick_check_does_not_vouch_for_reviews(self) -> None:
        store.apply_to_overlay("rp", "hours", HOURS, [], "2026-12-01")
        store.apply_to_overlay("rp", "reviewSummary", "好吃", [], "2026-12-01")
        self.quick()
        self.assertEqual(self.entry()["checkedOn"], {"hours": TODAY, "reviewSummary": "2026-12-01"})
        self.assertEqual(self.entry()["verifiedAt"], "2026-12-01")
        self.full([])
        self.assertEqual(self.entry()["verifiedAt"], TODAY)

    def test_failed_agent_confirms_nothing_of_its_own(self) -> None:
        store.apply_to_overlay("rp", "reviewSummary", "好吃", [], "2026-12-01")
        self.full(None)
        self.assertEqual(self.entry()["verifiedAt"], "2026-12-01")

    def test_no_empty_entries_for_unlisted_restaurants(self) -> None:
        self.quick()
        self.assertEqual(store.load_overlay(), {})

    def test_undo_restores_value_and_date(self) -> None:
        store.apply_to_overlay("rp", "hours", HOURS, [], "2026-12-01")
        store.apply_to_overlay("rp", "deals", [{"text": "x"}], [], "2026-12-20")
        start = store.load_overlay()
        for field, value in (("hours", "每天 12:00–20:00"), ("specials", ["鱼"])):
            before = store.entry_snapshot("rp", field)
            store.apply_to_overlay("rp", field, value, [], TODAY)
            self.assertNotEqual(store.load_overlay(), start)
            self.assertTrue(store.undo_field("rp", field, before, value))
            self.assertEqual(store.load_overlay(), start)

    def test_undo_removes_an_entry_it_created(self) -> None:
        before = store.entry_snapshot("rp", "hours")
        store.apply_to_overlay("rp", "hours", HOURS, [], TODAY)
        store.undo_field("rp", "hours", before, HOURS)
        self.assertEqual(store.load_overlay(), {})


class StructuredHours(Case):
    def test_round_trip_from_google(self) -> None:
        week = [f"{d}: 11:00 AM – 3:15 PM, 5:00 – 10:00 PM" for d in DAYS[:5]] + [
            "Saturday: 5:00 PM – 2:00 AM", "Sunday: Closed"]
        data = hours.structured(hours.weekly_chinese(week))
        self.assertEqual(data["mon"], [["11:00", "15:15"], ["17:00", "22:00"]])
        self.assertEqual(data["sat"], [["17:00", "02:00"]])
        self.assertEqual(data["sun"], [])

    def test_unclear_lines_give_nothing(self) -> None:
        for line in (None, "", "周一 11:00–21:00", "每天 11 点开门", "每天 25:00–26:00", "每天 11:00–21:00；周一休息"):
            self.assertIsNone(hours.structured(line), line)

    def test_saved_next_to_the_text_and_follows_it(self) -> None:
        store.apply_to_overlay("rp", "hours", HOURS, [], TODAY)
        self.assertEqual(self.entry()["hoursWeekly"]["wed"], [["11:00", "21:00"]])
        store.apply_to_overlay("rp", "hours", "看心情", [], TODAY)
        self.assertNotIn("hoursWeekly", self.entry())


class QuickCheck(Case):
    def test_leaves_agent_proposals_alone(self) -> None:
        self.full([{"field": "deals", "value": [{"text": "学生 9 折"}], "confidence": 0.8,
                    "sources": [{"url": "https://example.com/a"}]}])
        self.quick()
        self.assertEqual(self.proposal("deals")["status"], "unverified")
        self.assertEqual(self.proposal("hours")["status"], "pending")
        self.assertIn("checkedAt", store.load_checks()["rp"])  # the full check's record survives

    def test_lookup_error_keeps_the_queue(self) -> None:
        self.quick()
        with mock.patch.object(quick, "places_search", side_effect=RuntimeError("HTTP 429")):
            result = asyncio.run(quick.quick_one(R, "run2"))
        self.assertIn("429", result["error"])
        self.assertEqual(self.proposal("hours")["status"], "pending")


class Visited(Case):
    def test_only_differences_are_kept(self) -> None:
        store.set_visited("rp", True)
        self.assertEqual(store.load_overlay(), {"rp": {"visited": True}})
        store.set_visited("rp", False)  # what restaurants.js says already
        self.assertEqual(store.load_overlay(), {})

    def test_live_info_is_left_alone(self) -> None:
        store.apply_to_overlay("rp", "hours", HOURS, [], TODAY)
        start = store.load_overlay()
        store.set_visited("rp", True)
        self.assertEqual(self.entry(), {**start["rp"], "visited": True})
        store.set_visited("rp", False)
        self.assertEqual(store.load_overlay(), start)

    def test_undoing_an_approval_keeps_the_mark(self) -> None:
        before = store.entry_snapshot("rp", "hours")
        store.apply_to_overlay("rp", "hours", HOURS, [], TODAY)
        store.set_visited("rp", True)
        store.undo_field("rp", "hours", before, HOURS)
        self.assertEqual(store.load_overlay(), {"rp": {"visited": True}})

    def test_publish_lists_the_change(self) -> None:
        def git(*args: str):
            return types.SimpleNamespace(returncode=0, stdout="var duduUpdates = {};\n")

        with mock.patch.object(server, "git", git):
            self.assertEqual(server.visited_changes(), {})
            asyncio.run(server.set_visited({"id": "rp", "visited": True}))
            self.assertEqual(server.visited_changes(), {"川宗 / Red Pepper": True})
        for bad in ({"id": "nope", "visited": True}, {"id": "rp", "visited": "yes"}):
            with self.assertRaises(server.HTTPException):
                asyncio.run(server.set_visited(bad))


class BulkApprove(Case):
    def test_only_waiting_google_hours(self) -> None:
        def p(pid: str, field: str, value, **extra) -> dict:
            return {"id": pid, "restaurantId": pid, "field": field, "current": None, "proposed": value, "sources": [],
                    "origin": "places", "status": "pending", "createdAt": "2026-12-28", **extra}

        store.save_proposals([
            p("hours", "hours", HOURS),
            p("unseen", "hours", HOURS),
            p("agent", "hours", HOURS, origin="researcher"),
            p("blocked", "hours", HOURS, status="blocked"),
            p("rejected", "hours", HOURS, status="rejected"),
            p("closed", "status", "permanently_closed"),
            p("holiday", "holidayHours", [{"date": "2027-01-01", "text": "休息"}]),
            p("moved", "location", {"address": "a", "dataAddr": "b", "lat": 47.6, "lng": -122.3}),
        ])
        ids = [x["id"] for x in store.load_proposals() if x["id"] != "unseen"]
        result = asyncio.run(server.approve_hours({"ids": ids}))
        self.assertEqual(result, {"approved": 1, "skipped": 6})
        self.assertEqual(list(store.load_overlay()), ["hours"])
        self.assertEqual(store.load_overlay()["hours"]["verifiedAt"], "2026-12-28")
        self.assertEqual([x["id"] for x in store.load_proposals() if x["status"] == "approved"], ["hours"])

        asyncio.run(server.undo("hours"))  # each one can still be taken back on its own
        self.assertEqual(store.load_overlay(), {})


if __name__ == "__main__":
    unittest.main()
