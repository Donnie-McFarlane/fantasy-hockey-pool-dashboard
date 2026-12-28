"""Refresh the encrypted scoring checkpoint using only aliases."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from player_board import build
from scoring_foundation import prepare_foundation, recent_roster_rows, validate_foundation

ROOT = Path(__file__).resolve().parents[1]


def main(checkpoint, *, foundation=False, validate_only=False, rebuild=False):
    with tempfile.TemporaryDirectory(prefix="donniespool-scores-") as directory:
        folder = Path(directory)
        shutil.copyfile(checkpoint, folder / "pool_data.json")
        shutil.copyfile(ROOT / "update_pool_day.py", folder / "update_pool_day.py")
        subprocess.run(
            [sys.executable, folder / "update_pool_day.py"], check=True, timeout=1000,
            stdout=subprocess.DEVNULL if validate_only else None,
            stderr=subprocess.DEVNULL if validate_only else None,
        )
        updated = json.loads((folder / "pool_data.json").read_text(encoding="utf-8"))
        updated["pool"] = "DonniesPool2027"
        recent = None
        if foundation or validate_only:
            rosters, scoring = prepare_foundation(updated, rebuild=rebuild)
            recent = recent_roster_rows(scoring, updated)
        updated["playerBoard"] = build(
            updated, folder, reconcile=True, recent_rows=recent, log_changes=not validate_only,
        )
        if foundation or validate_only:
            validate_foundation(updated, rosters, scoring)
            updated["rosterState"] = rosters
            updated["leagueScoring"] = scoring
        if validate_only:
            return
        # Stage with owner-only permissions on the destination filesystem.
        with tempfile.NamedTemporaryFile(dir=checkpoint.parent, delete=False, mode="w",
                                         encoding="utf-8") as out:
            staged = Path(out.name)
        try:
            staged.write_text(json.dumps(updated, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            staged.replace(checkpoint)
        finally:
            staged.unlink(missing_ok=True)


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
