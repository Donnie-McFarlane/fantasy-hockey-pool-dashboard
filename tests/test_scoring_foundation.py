import copy
import datetime as dt
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import render_chart
from scripts import scoring_foundation as foundation
import update_pool_day

ROOT = Path(__file__).resolve().parents[1]


def public_fixture():
    return json.loads((ROOT / "data/demo.json").read_text(encoding="utf-8"))


class FoundationValidation(unittest.TestCase):
    def test_original_draft_identity_and_provenance_survive_display_name_changes(self):
        demo = public_fixture()
        draft = json.loads((ROOT / "scripts/draft.json").read_text(encoding="utf-8"))
        previous = foundation.original_rosters(demo, draft)
        self.assertEqual(len(previous["originalDraft"]), 11)
        self.assertEqual(sum(len(c["slots"]) for c in previous["originalDraft"]), 132)
        demo["contestants"][0]["name"] = "Another fixture label"
        demo["rosterState"] = previous
        self.assertEqual(foundation.original_rosters(demo, draft), previous)
        demo["rosterState"] = {**previous, "amendments": [{"batchId": "unexpected"}]}
        with self.assertRaisesRegex(ValueError, "Unexpected change"):
            foundation.original_rosters(demo, draft)

    def test_boxscore_stream_keeps_undrafted_zero_point_and_dressed_backup_lines(self):
        day = dt.date(2026, 9, 29)
        game_id = 2026020001
        teams = {"homeTeam": "TOR", "awayTeam": "MTL"}
        game = {
            "id": game_id, "gameDate": str(day), "gameType": 2, "gameState": "OFF",
            "gameOutcome": {"lastPeriodType": "SO"},
            "playerByGameStats": {},
        }
        for index, (side, team) in enumerate(teams.items(), 1):
            game[side] = {"id": index, "abbrev": team, "score": 2 if index == 1 else 1}
            game["playerByGameStats"][side] = {
                "forwards": [{"playerId": index, "name": {"default": "Example"},
                              "position": "C", "goals": 1, "assists": 0, "points": 1}],
                "defense": [{"playerId": index + 100, "name": {"default": "Another"},
                             "position": "D", "goals": 0, "assists": 0, "points": 0}],
                "goalies": [{"playerId": index + 200, "name": {"default": "Backup"},
                             "position": "G", "toi": "0:00"}],
            }
        board = {"currentDate": str(day), "games": [{"id": game_id, "gameType": 2, "gameState": "OFF"}]}
        with patch.object(update_pool_day, "fetch_json", side_effect=[board, game]):
            captured = foundation.fetch_day(day, update_pool_day)
        ids = {line[0]: line for line in captured["games"][0][1]}
        self.assertEqual(ids[102], [102, "MTL", 0, 0, 1])
        self.assertEqual(ids[202], [202, "MTL", 0, 0, 0])
        self.assertEqual(ids[1][2], 1)

    def test_backfill_reconciles_rolling_calendar_and_fails_on_missing_games(self):
        opener = foundation.OPENER
        last = opener + dt.timedelta(days=10)
        pool = {"start": str(opener), "end": str(last)}
        with patch.object(update_pool_day, "validated_game_ids", return_value=set()), \
                patch.object(update_pool_day, "boxscore_rows", return_value=[]) as rows:
            scoring = foundation.build_scoring(pool, update_pool_day)
            self.assertEqual(len(scoring["days"]), 11)
            self.assertEqual(rows.call_count, 11)
            pool["leagueScoring"] = scoring
            rows.reset_mock()
            self.assertEqual(foundation.build_scoring(pool, update_pool_day), scoring)
            self.assertEqual(rows.call_count, 7)
        with patch.object(update_pool_day, "validated_game_ids", return_value={123}), \
                patch.object(update_pool_day, "boxscore_rows", return_value=[]):
            with self.assertRaisesRegex(ValueError, "no player lines"):
                foundation.fetch_day(last, update_pool_day)

    def test_player_board_legacy_null_week_requires_no_appearance(self):
        date = "2026-09-29"
        contestant = "Poolie"
        stable_id = "pool-01"
        pid = 42
        stats = {
            "days": 1, "end": date,
            "history": [{"date": date, contestant: 0, "Median Pace": 4.5}],
            "contestants": [{"name": contestant, "actualPoints": 0,
                             "players": [{"playerId": pid, "nhlPoints": 0}]}],
            "playerBoard": {"start": date, "end": date, "rows": [
                {"id": pid, "total": 0, "night": None, "playedLastNight": False, "week": None},
            ]},
        }
        result = {
            "days": [{"date": date, "benchmark": 4.5, "cumulative": {stable_id: 0}, "players": []}],
            "playerTotals": {stable_id: {str(pid): {"points": 0}}},
        }
        foundation.verify_legacy(stats, result)
        result["days"][0]["players"].append({"playerId": pid, "points": 0})
        row = stats["playerBoard"]["rows"][0]
        row.update(night=0, playedLastNight=True)
        with self.assertRaisesRegex(ValueError, "week=1"):
            foundation.verify_legacy(stats, result)
        row["week"] = 0
        foundation.verify_legacy(stats, result)

    def test_checkpoint_foundation_fields_are_never_embedded(self):
        demo = public_fixture()
        data = copy.deepcopy(demo)
        data["leagueScoring"] = {"example": "PRIVATE-LEAGUE-CANARY"}
        data["rosterState"] = {"example": "PRIVATE-ROSTER-CANARY"}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "input.json").write_text(json.dumps(data), encoding="utf-8")
            render_chart.render(path / "input.json", path / "output", live=False)
            result = (path / "output/index.html").read_text(encoding="utf-8")
            self.assertNotIn("PRIVATE-LEAGUE-CANARY", result)
            self.assertNotIn("PRIVATE-ROSTER-CANARY", result)
            render_chart.render(ROOT / "data/demo.json", path / "baseline", live=False)
            self.assertEqual(result, (path / "baseline/index.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
