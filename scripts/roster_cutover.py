"""Review and apply one official season roster event against a pinned scoring snapshot."""
import argparse
import csv
from datetime import datetime
import hmac
import io
import json
from pathlib import Path
import tempfile
from zoneinfo import ZoneInfo

from official_rosters import project
from player_board import enrich_official
from prepare_roster_batch import digest, prepare_batch, read_csv
from scoring_foundation import validate_foundation


def write_private(path, value):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf-8") as file:
        temporary = Path(file.name)
        try:
            json.dump(value, file, ensure_ascii=False, separators=(",", ":"))
            file.flush()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def review(pool, csv_text, approval_date=None):
    if not isinstance(csv_text, str) or len(csv_text) > 16000:
        raise ValueError("Expected a CSV with at most 132 substitutions")
    changes, effective = read_csv(io.StringIO(csv_text.removeprefix("\ufeff")), pool["start"])
    report, archive = prepare_batch(pool, changes, approval_date=approval_date, effective_date=effective)
    # A rollback or replacement invalidates any review generated before it,
    # even if no new NHL games have changed the scoring cutoff.
    audit_head = digest(pool.get("rosterAudit", []))
    report["reviewDigest"] = digest([report["reviewDigest"], audit_head])
    archive["reviewDigest"] = report["reviewDigest"]
    return report, archive


def apply(pool, csv_text, reviewed_digest, today):
    report, archive = review(pool, csv_text, today)
    if report["status"] == "already-applied":
        return None
    if not hmac.compare_digest(report["reviewDigest"], reviewed_digest or ""):
        raise ValueError("The approved code does not match this CSV and scoring snapshot. Run a new review")
    roster = {**pool["rosterState"], "amendments": [archive["amendment"]]}
    candidate = project(pool, roster, pool["leagueScoring"])
    candidate["rosterAudit"] = [*pool.get("rosterAudit", ()), {"action": "apply", "archive": archive}]
    return candidate


def rollback(pool, batch_id, today):
    active = pool["rosterState"]["amendments"]
    audit = pool.get("rosterAudit", [])
    if not active and audit and audit[-1]["action"] == "rollback" and audit[-1]["batchId"] == batch_id:
        return None
    if len(active) != 1 or active[0]["batchId"] != batch_id:
        raise ValueError("Rollback requires the exact active batch ID")
    original = {**pool["rosterState"], "amendments": []}
    candidate = project(pool, original, pool["leagueScoring"])
    candidate["rosterAudit"] = [*audit, {"action": "rollback", "batchId": batch_id, "date": str(today)}]
    return candidate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("review", "apply", "rollback"))
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--request", type=Path)
    parser.add_argument("--confirmation", default="")
    parser.add_argument("--expected-through")
    args = parser.parse_args()

    try:
        pool = json.loads(args.checkpoint.read_text(encoding="utf-8"))
        if args.action in ("review", "apply"):
            request = json.loads(args.request.read_text(encoding="utf-8"))
        if args.action == "review":
            report, _ = review(pool, request["csv"])
            write_private(args.output, report)
            return
        if pool["end"] != args.expected_through:
            raise ValueError("Run the dashboard refresh before changing official rosters")
        today = datetime.now(ZoneInfo("America/Toronto")).date()
        candidate = (apply(pool, request["csv"], args.confirmation, today) if args.action == "apply"
                     else rollback(pool, args.confirmation, today))
        if candidate is None:
            print("The requested roster operation is already reflected in the checkpoint.")
            return
        enrich_official(candidate, pool["playerBoard"], today)
        if not candidate["rosterState"]["amendments"]:
            # The restored original roster uses the legacy shape and parity
            # checks, and retains its encrypted audit and approval archive.
            for c in candidate["contestants"]:
                for p in c["players"]:
                    p["difference"] = p["nhlPoints"] - p["pdfPoints"]
        validate_foundation(candidate, candidate["rosterState"], candidate["leagueScoring"])
        write_private(args.output, candidate)
        print("Official roster candidate reconciled with the finalized scoring ledger.")
    except (csv.Error, KeyError, OSError, RuntimeError, TypeError, ValueError) as error:
        # Gate errors contain no plaintext CSV or identifying fields.
        parser.exit(2, f"Roster operation refused. {error}\n")


if __name__ == "__main__":
    main()
