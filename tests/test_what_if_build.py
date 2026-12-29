import copy
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from render_chart import render

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from prepare_roster_batch import prepare_batch, read_changes, write_encrypted_archive


def fixture():
    dates = ["2026-09-29", "2026-09-30", "2026-10-01"]
    names = [f"Fixture {index:02}" for index in range(1, 12)]
    first = [[1, "TOR", 1, 0, 1], [13, "MTL", 1, 0, 1], [250, "TOR", 2, 0, 1], [251, "TOR", 0, 3, 1]]
    last = [[1, "TOR", 0, 0, 1], [13, "MTL", 1, 2, 1], [250, "TOR", 3, 0, 1], [252, "TOR", 0, 0, 1]]
    contestants, draft, board = [], [], []
    for index, name in enumerate(names):
        slots, players = [], []
        for slot in range(1, 13):
            pid = index*12+slot
            total = 1 if pid == 1 else 4 if pid == 13 else 0
            slots.append({"slot": slot, "draftRound": slot, "playerId": pid})
            players.append({"playerId": pid, "nhlPoints": total})
            board.append({"id": pid, "name": f"Fixture player {pid}", "owner": name, "team": "TOR", "pos": "C",
                          "round": slot, "total": total, "night": 0 if pid == 1 else 3 if pid == 13 else None,
                          "playedLastNight": pid in (1, 13), "week": total if total else None, "injury": "",
                          "tonight": False})
        draft.append({"id": f"pool-{index+1:02}", "slots": slots})
        contestants.append({"name": name, "actualPoints": sum(p["nhlPoints"] for p in players), "players": players})
    history = [{"date": day, "Median Pace": 4.5*(index+1), **dict.fromkeys(names, 0)}
               for index, day in enumerate(dates)]
    for entry in history:
        entry[names[0]] = entry[names[1]] = 1
    history[-1][names[1]] = 4
    catalogue = {str(pid): {"name": f"Fixture player {pid}", "position": "C", "lastBoxscoreTeam": "TOR",
                           "rawMarker": "DERIVED ONLY"} for pid in (1, 13, *range(250, 272))}
    return {
        "start": dates[0], "end": dates[-1], "days": len(dates), "benchmarkPointsPerDay": 4.5,
        "discrepancies": [], "history": history, "contestants": contestants,
        "playerBoard": {"start": dates[0], "end": dates[-1], "today": "2026-10-02", "rows": board},
        "rosterState": {"schemaVersion": 1, "originalDraft": draft, "amendments": []},
        "leagueScoring": {"schemaVersion": 1, "season": 20262027, "start": dates[0], "through": dates[-1],
                          "days": [{"date": dates[0], "games": [[100, first]], "profiles": {"detail": "DERIVED ONLY"}},
                                   {"date": dates[1], "games": []}, {"date": dates[2], "games": [[101, last]]}],
                          "catalogue": catalogue},
    }


class WhatIfBuildTest(unittest.TestCase):
    def test_public_render_never_includes_foundation_payload(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "public"
            data = Path(folder) / "fixture.json"
            data.write_text(json.dumps(fixture()))
            render(data, output, live=False)
            self.assertFalse((output / "what-if").exists())
            html = (output / "index.html").read_text()
            self.assertNotIn('"leagueScoring":', html)
            self.assertNotIn('"rosterState":', html)
            self.assertNotIn("DERIVED ONLY", html)
            with self.assertRaises(SystemExit):
                render(data, output, live=False, what_if=True)

    def test_protected_render_contains_only_projected_data_and_matches_fixture(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "private"
            document = fixture()
            names = {row["id"]: f"Private fixture {i}" for i, row in enumerate(document["rosterState"]["originalDraft"])}
            data = Path(folder) / "fixture.json"
            data.write_text(json.dumps(document))
            with patch.dict("os.environ", {"CONTESTANT_NAMES": json.dumps(names)}):
                render(data, output, live=True, what_if=True)
            projected = (output / "what-if/scoring.json").read_text()
            self.assertNotIn("Private fixture", projected)
            self.assertNotIn("DERIVED ONLY", projected)
            subprocess.run(["node", ROOT / "scripts/check_what_if_build.mjs", output], check=True)
            with self.assertRaises(SystemExit):
                render(data, output, live=False)

    def test_official_batch_reports_retroactive_scores_without_mutating_checkpoint(self):
        checkpoint = fixture()
        unchanged = copy.deepcopy(checkpoint)
        changes = read_changes(io.StringIO("contestant_id,remove_player_id,add_player_id\npool-01,1,250\n"))
        report, candidate = prepare_batch(checkpoint, changes, [250], 1)
        self.assertEqual(report["comparison"][0]["points"], [1, 5])
        self.assertEqual(report["changes"][0]["originalSlot"], 1)
        self.assertEqual(candidate["amendment"]["effectiveDate"], checkpoint["start"])
        self.assertEqual(report, prepare_batch(checkpoint, changes, [250], 1)[0])
        self.assertNotEqual(report["reviewDigest"], prepare_batch(checkpoint, changes, [250], 2)[0]["reviewDigest"])
        self.assertEqual(checkpoint, unchanged)
        with self.assertRaisesRegex(ValueError, "eligible"):
            prepare_batch(checkpoint, changes, [13], 1)
        with self.assertRaisesRegex(RuntimeError, "scoring engine"):
            prepare_batch(checkpoint, changes + [{**changes[0], "contestantId": "pool-02", "removePlayerId": 13}], [250], 1)
        self.assertEqual(checkpoint, unchanged)


def verify_encrypted_staging():
    """Use an ephemeral administrator key to verify the staging interoperability."""
    from unittest.mock import patch
    with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {"GNUPGHOME": folder}):
        try:
            subprocess.run(["gpg", "--quiet", "--batch", "--passphrase", "", "--quick-gen-key",
                            "Roster Fixture <fixture@local.invalid>", "default", "default", "1d"],
                           check=True, capture_output=True, timeout=60)
            keys = subprocess.check_output(["gpg", "--batch", "--with-colons", "--list-keys"], text=True)
            fingerprint = next(line.split(":")[9] for line in keys.splitlines() if line.startswith("fpr:"))
            changes = read_changes(io.StringIO("contestant_id,remove_player_id,add_player_id\npool-01,1,250\n"))
            _, archive = prepare_batch(fixture(), changes, [250], 1)
            destination = Path(folder) / "batch.gpg"
            write_encrypted_archive(destination, fingerprint, archive)
            encrypted = destination.read_bytes()
            decoded = subprocess.run(["gpg", "--quiet", "--batch", "--decrypt", destination], check=True,
                                     capture_output=True, timeout=30)
            assert json.loads(decoded.stdout) == archive
            with unittest.TestCase().assertRaisesRegex(ValueError, "already exists"):
                write_encrypted_archive(destination, fingerprint, archive)
            assert destination.read_bytes() == encrypted
        finally:
            subprocess.run(["gpgconf", "--kill", "gpg-agent"], check=False, capture_output=True, timeout=10)
    print("Encrypted staging round-trip and archive retry checks passed.")


if __name__ == "__main__":
    unittest.main()
