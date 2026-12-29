from datetime import date
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from test_what_if_build import fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from official_rosters import available_players, roster_players, verify_projection
from roster_cutover import apply, review, rollback
from scoring_foundation import run_engine

import weekly_report

HEADER = "contestant_id,remove_player_id,add_player_id,effective_date\n"
TRADE = HEADER + "pool-01,1,13,2026-09-30\npool-02,13,1,2026-09-30\n"


class OfficialCutover(unittest.TestCase):
    def test_simultaneous_trade_splits_player_points_and_persists_ownership(self):
        pool = fixture()
        report, _ = review(pool, TRADE)
        revised = apply(pool, TRADE, report["reviewDigest"], date(2026, 10, 1))
        self.assertEqual([row["Fixture 01"] for row in revised["history"]], [1, 1, 4])
        self.assertEqual([row["Fixture 02"] for row in revised["history"]], [1, 1, 1])
        self.assertEqual(revised["contestants"][0]["players"][0]["playerId"], 13)
        self.assertEqual(revised["contestants"][0]["historicalPlayers"][0]["nhlPoints"], 1)
        self.assertEqual(revised["contestants"][0]["players"][0]["nhlPoints"], 3)
        self.assertEqual(revised["playerBoard"]["rows"][0]["week"], 3)
        self.assertEqual(pool["rosterState"]["amendments"], [])
        self.assertIsNone(apply(revised, TRADE, report["reviewDigest"], date(2026, 10, 1)))
        original = rollback(revised, report["batchId"], date(2026, 10, 2))
        self.assertEqual(pool["history"], original["history"])
        self.assertIsNone(rollback(original, report["batchId"], date(2026, 10, 2)))
        with self.assertRaisesRegex(ValueError, "Run a new review"):
            apply(original, TRADE, report["reviewDigest"], date(2026, 10, 2))
        next_report, _ = review(original, TRADE)
        self.assertEqual(next_report["batchId"], report["batchId"])
        self.assertNotEqual(next_report["reviewDigest"], report["reviewDigest"])

    def test_every_slot_can_be_replaced_in_one_batch(self):
        pool = fixture()
        trade = HEADER + "".join(
            f"{owner},{outgoing},{incoming},2026-09-29\n"
            for i in range(1, 13) for owner, outgoing, incoming in (("pool-01", i, i+12), ("pool-02", i+12, i))
        )
        report, _ = review(pool, trade)
        revised = apply(pool, trade, report["reviewDigest"], date(2026, 10, 1))
        self.assertEqual([p["playerId"] for p in revised["contestants"][0]["players"]], list(range(13, 25)))
        self.assertEqual(revised["contestants"][0]["actualPoints"], 4)
        self.assertFalse(revised["contestants"][0]["historicalPlayers"])

    def test_invalid_dates_unpaired_trades_and_mid_review_changes_are_refused(self):
        pool = fixture()
        with self.assertRaisesRegex(ValueError, "one effective date"):
            review(pool, TRADE.replace("13,1,2026-09-30", "13,1,2026-10-01"))
        with self.assertRaisesRegex(ValueError, "last completed"):
            review(pool, TRADE.replace("2026-09-30", "2026-10-03"))
        with self.assertRaisesRegex(RuntimeError, "scoring engine"):
            review(pool, HEADER + "pool-01,1,13,2026-09-30\n")
        with self.assertRaisesRegex(ValueError, "Run a new review"):
            apply(pool, TRADE, "0" * 64, date(2026, 10, 1))

    def test_newsletter_window_credits_the_owner_on_each_game_date(self):
        pool = fixture()
        report, _ = review(pool, TRADE)
        revised = apply(pool, TRADE, report["reviewDigest"], date(2026, 10, 1))
        ids = {p["playerId"] for c in revised["contestants"] for p in roster_players(c)}
        logs = available_players(revised["leagueScoring"], ids)
        summary = weekly_report.summarize(revised, logs, date(2026, 9, 29), date(2026, 10, 1), {})
        self.assertEqual(summary["delta"]["Fixture 01"], 4)
        self.assertEqual(summary["delta"]["Fixture 02"], 1)
        entries = weekly_report.completed_player_labels(roster_players(revised["contestants"][0]), logs)
        self.assertIn("Fixture player 1 (1-0)", entries[100, "TOR"])
        self.assertIn("Fixture player 13 (1-2)", entries[101, "MTL"])
        self.assertNotIn("Fixture player 13 (1-0)", entries[100, "MTL"])

    def test_refresh_extends_official_roster_and_keeps_ownership_history(self):
        from official_rosters import project
        pool = fixture()
        report, _ = review(pool, TRADE)
        revised = apply(pool, TRADE, report["reviewDigest"], date(2026, 10, 1))
        scoring = revised["leagueScoring"]
        scoring["through"] = "2026-10-02"
        scoring["days"].append({"date": "2026-10-02", "games": [[102, [[1, "TOR", 2, 0, 1], [13, "MTL", 0, 1, 1]]]]})
        refreshed = project(revised, revised["rosterState"], scoring)
        self.assertEqual(refreshed["history"][-1]["Fixture 01"], 5)
        self.assertEqual(refreshed["history"][-1]["Fixture 02"], 3)
        self.assertEqual(refreshed["rosterAudit"], revised["rosterAudit"])
        verify_projection(refreshed, run_engine(scoring, refreshed["rosterState"]))

    def test_upload_private_key_and_audit_never_enter_published_files(self):
        from render_chart import render
        pool = fixture()
        report, _ = review(pool, TRADE)
        revised = apply(pool, TRADE, report["reviewDigest"], date(2026, 10, 1))
        revised["rosterUploadKey"] = {"publicKey": "TEST-PUBLIC-KEY", "privateKey": "TEST-PRIVATE-KEY"}
        names = {f"pool-{index:02}": c["name"] for index,c in enumerate(revised["contestants"],1)}
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "fixture.json"
            source.write_text(json.dumps(revised), encoding="utf-8")
            with patch.dict(os.environ, {"CONTESTANT_NAMES": json.dumps(names)}):
                render(source, root / "private", live=True, what_if=True, roster_upload=True)
            assets = [p for p in (root / "private").rglob("*") if p.suffix in (".json", ".html")]
            self.assertNotIn("TEST-PRIVATE-KEY", "\n".join(p.read_text() for p in assets))
            self.assertNotIn("rosterAudit", (root / "private/index.html").read_text())
            self.assertIn("TEST-PUBLIC-KEY", (root / "private/roster-form/input.json").read_text())
            with self.assertRaises(SystemExit):
                render(source, root / "public", live=False)
            render(Path(__file__).resolve().parents[1] / "data/demo.json", root / "public", live=False)
            self.assertFalse((root / "public/roster-form").exists())
            self.assertNotIn("TEST-PUBLIC-KEY", (root / "public/index.html").read_text())
