"""Refresh the encrypted scoring checkpoint using only aliases."""

import argparse
from datetime import datetime, timedelta
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zoneinfo import ZoneInfo

from player_board import build, enrich_official
from official_rosters import project
from roster_cutover import write_private
from scoring_foundation import build_scoring, load_nhl_source, prepare_foundation, recent_roster_rows, validate_foundation

ROOT = Path(__file__).resolve().parents[1]


def main(checkpoint, *, foundation=False, validate_only=False, rebuild=False):
    saved = json.loads(checkpoint.read_text(encoding="utf-8"))
    rosters = saved.get("rosterState", {})
    if validate_only:
        rosters, scoring = prepare_foundation(saved, rebuild=rebuild)
        validate_foundation(saved, rosters, scoring)
        return
    if rosters.get("amendments"):
        if not foundation:
            raise ValueError("The official roster requires the scoring foundation")
        source = load_nhl_source()
        today = datetime.now(ZoneInfo("America/Toronto")).date()
        through = min(today - timedelta(days=1), source.REGULAR_SEASON_END)
        if str(through) < saved["end"]:
            raise ValueError("The official scoring checkpoint is ahead of the allowed cutoff")
        scoring = build_scoring({**saved, "end": str(through)}, source, rebuild=rebuild)
        candidate = project(saved, rosters, scoring)
        enrich_official(candidate, saved["playerBoard"], today)
        validate_foundation(candidate, rosters, scoring)
        write_private(checkpoint, candidate)
        return

    with tempfile.TemporaryDirectory(prefix="donniespool-scores-") as directory:
        folder = Path(directory)
        shutil.copyfile(checkpoint, folder / "pool_data.json")
        shutil.copyfile(ROOT / "update_pool_day.py", folder / "update_pool_day.py")
        subprocess.run(
            [sys.executable, folder / "update_pool_day.py"], check=True, timeout=1000,
        )
        updated = json.loads((folder / "pool_data.json").read_text(encoding="utf-8"))
        updated["pool"] = "DonniesPool2027"
        recent = None
        if foundation:
            rosters, scoring = prepare_foundation(updated, rebuild=rebuild)
            recent = recent_roster_rows(scoring, updated)
        updated["playerBoard"] = build(updated, folder, reconcile=True, recent_rows=recent,
                                       catalogue=scoring["catalogue"] if foundation else None)
        if foundation:
            validate_foundation(updated, rosters, scoring)
            updated["rosterState"] = rosters
            updated["leagueScoring"] = scoring
        write_private(checkpoint, updated)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("--foundation", action="store_true", help="Validate and save expanded scoring")
    parser.add_argument("--validate-foundation", action="store_true", help="Check scoring without writing")
    parser.add_argument("--rebuild-foundation", action="store_true", help="Refetch from the season opener")
    args = parser.parse_args()
    if args.rebuild_foundation and not (args.foundation or args.validate_foundation):
        parser.error("--rebuild-foundation requires a foundation scoring mode")
    main(args.checkpoint, foundation=args.foundation, validate_only=args.validate_foundation,
         rebuild=args.rebuild_foundation)
