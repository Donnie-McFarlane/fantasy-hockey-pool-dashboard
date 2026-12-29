"""Exercise a temporary official trade and its rollback against the protected checkpoint."""
from datetime import date
import json
from pathlib import Path
import sys

from roster_cutover import apply, review, rollback, write_private
from scoring_foundation import run_engine
from official_rosters import verify_projection


def main(source, output):
    pool = json.loads(source.read_text(encoding="utf-8"))
    roster_state = pool["rosterState"]
    if roster_state["amendments"]:
        verify_projection(pool, run_engine(pool["leagueScoring"], roster_state))
        print("Protected checkpoint already has an official roster version. Its dashboard projection reconciles.")
        write_private(output, pool)
        return
    first, second = roster_state["originalDraft"][:2]
    left, right = first["slots"][0]["playerId"], second["slots"][0]["playerId"]
    date_value = pool["end"]
    changes = ("contestant_id,remove_player_id,add_player_id,effective_date\n"
               f"{first['id']},{left},{right},{date_value}\n"
               f"{second['id']},{right},{left},{date_value}\n")
    report, _ = review(pool, changes)
    tested = apply(pool, changes, report["reviewDigest"], date.fromisoformat(date_value))
    assert tested["history"][:-1] == pool["history"][:-1]
    assert tested["contestants"][0]["players"][0]["playerId"] == right
    assert tested["contestants"][1]["players"][0]["playerId"] == left
    restored = rollback(tested, report["batchId"], date.fromisoformat(date_value))
    assert restored["history"] == pool["history"]
    write_private(output, tested)
    print(f"Protected simultaneous trade, effective date and rollback verified over {pool['days']} scoring dates.")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
