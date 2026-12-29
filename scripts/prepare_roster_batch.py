"""Preview or privately stage an approved opening-day substitution batch."""
import argparse
from collections import Counter
import csv
from datetime import date, datetime
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from zoneinfo import ZoneInfo

from scoring_foundation import run_engine

COLUMNS = ("contestant_id", "remove_player_id", "add_player_id")
MAX_NHL_ID = 2**53 - 1
REPOSITORY = Path(__file__).resolve().parents[1]


def digest(value):
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def player_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[1-9][0-9]{0,15}", value):
        raise ValueError("Expected a positive integer NHL player ID")
    result = int(value)
    if result > MAX_NHL_ID:
        raise ValueError("NHL player ID is out of range")
    return result


def read_changes(source):
    changes = []
    reader = csv.reader(source, strict=True)
    if tuple(next(reader, [])) != COLUMNS:
        raise ValueError("Expected CSV columns " + ", ".join(COLUMNS))
    for line in reader:
        number = reader.line_num
        if len(line) != len(COLUMNS):
            raise ValueError(f"CSV line {number} must contain three fields")
        contestant, outgoing, incoming = (value.strip() for value in line)
        if not re.fullmatch(r"pool-[0-9]{2}", contestant):
            raise ValueError(f"CSV line {number} has an invalid contestant ID")
        try:
            changes.append({"contestantId": contestant, "removePlayerId": player_id(outgoing),
                            "addPlayerId": player_id(incoming)})
        except ValueError as error:
            raise ValueError(f"CSV line {number}: {error}") from error
    if not changes:
        raise ValueError("The batch has no substitutions")
    return sorted(changes, key=lambda row: (row["contestantId"], row["removePlayerId"], row["addPlayerId"]))


def prepare_batch(checkpoint, changes, eligible, maximum, approval_date=None):
    scoring = checkpoint["leagueScoring"]
    rosters = checkpoint["rosterState"]
    if scoring["start"] != checkpoint["start"] or scoring["through"] != checkpoint["end"]:
        raise ValueError("The scoring checkpoint is incomplete")
    if type(maximum) is not int or not 1 <= maximum <= 12:
        raise ValueError("Set the pool's confirmed maximum substitutions per contestant (1–12)")
    if not isinstance(eligible, list) or not eligible or any(type(pid) is not int or not 0 < pid <= MAX_NHL_ID for pid in eligible):
        raise ValueError("The eligibility file must contain a nonempty JSON array of NHL player IDs")
    if len(set(eligible)) != len(eligible):
        raise ValueError("The eligibility file contains duplicate IDs")

    counts = Counter(row["contestantId"] for row in changes)
    if max(counts.values()) > maximum:
        raise ValueError("At least one contestant exceeds the confirmed substitution limit")
    eligible_ids = set(eligible)
    for row in changes:
        pid = row["addPlayerId"]
        if pid not in eligible_ids or str(pid) not in scoring["catalogue"]:
            raise ValueError("At least one incoming player is outside the confirmed eligible scoring catalogue")

    original_slots = {(entry["id"], slot["playerId"]): slot["slot"]
                      for entry in rosters["originalDraft"] for slot in entry["slots"]}
    audit_rows = []
    for row in changes:
        owner, outgoing = row["contestantId"], row["removePlayerId"]
        if (owner, outgoing) not in original_slots:
            raise ValueError("An outgoing player is missing from the specified original roster")
        audit_rows.append({**row, "originalSlot": original_slots[owner, outgoing]})

    batch_id = "retro-" + digest([scoring["season"], checkpoint["start"], rosters["originalDraft"], changes])[:24]
    official = rosters["amendments"]
    if official and (len(official) != 1 or official[0]["batchId"] != batch_id or official[0]["changes"] != changes):
        raise ValueError("The checkpoint already has a different official amendment")
    approval = approval_date or date.fromisoformat(checkpoint["end"])
    amendment = {"batchId": batch_id, "approvedDate": approval.isoformat(), "effectiveDate": checkpoint["start"],
                 "changes": changes}

    original = run_engine(scoring, {**rosters, "amendments": []})
    candidate = run_engine(scoring, {**rosters, "amendments": [amendment]})
    final_before, final_after = original["days"][-1], candidate["days"][-1]
    report = {"batchId": batch_id, "status": "already-applied" if official else "validated",
              "effectiveDate": amendment["effectiveDate"], "through": checkpoint["end"], "changes": audit_rows,
              "comparison": []}
    for contestant, before in final_before["cumulative"].items():
        after = final_after["cumulative"][contestant]
        before_games = sum(line["games"] for line in original["playerTotals"][contestant].values())
        after_games = sum(line["games"] for line in candidate["playerTotals"][contestant].values())
        days = len(original["days"])
        report["comparison"].append({"contestantId": contestant, "points": [before, after],
            "pointsChange": after - before, "pointsPercentChange": (after-before)/before*100 if before else None,
            "rank": [final_before["rank"][contestant], final_after["rank"][contestant]],
            "behindThird": [final_before["pointsBehindThird"][contestant], final_after["pointsBehindThird"][contestant]],
            "pointsPerDay": [before/days, after/days],
            "pointsPerPlayerGame": [before/before_games if before_games else None, after/after_games if after_games else None]})
    eligibility_digest = digest(sorted(eligible))
    report["reviewDigest"] = digest([report, maximum, eligibility_digest, scoring["days"]])
    archive = {"schemaVersion": 1, "status": "approved-for-staging", "reviewedThrough": checkpoint["end"],
               "reviewDigest": report["reviewDigest"],
               "originalDraftDigest": digest(rosters["originalDraft"]), "amendment": amendment,
               "originalSlots": audit_rows, "maximumSubstitutions": maximum,
               "eligibilityDigest": eligibility_digest, "comparison": report["comparison"]}
    return report, archive


def write_encrypted_archive(path, recipient, archive):
    if path.exists():
        raise ValueError("The archive already exists and was left intact")
    with tempfile.NamedTemporaryFile(dir=path.parent) as output:
        try:
            subprocess.run(
                ["gpg", "--batch", "--trust-model", "always", "--recipient", recipient, "--encrypt", "--output", "-"],
                input=json.dumps(archive, ensure_ascii=False).encode("utf-8"), stdout=output, check=True,
                stderr=subprocess.PIPE, timeout=30,
            )
        except (OSError, subprocess.SubprocessError):
            raise ValueError("GPG could not encrypt the batch to the supplied recipient") from None
        output.flush()
        os.fsync(output.fileno())
        os.link(output.name, path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path, help="Private copy of the decrypted scoring checkpoint")
    parser.add_argument("csv_file", type=Path, help="Private CSV with the approved player IDs")
    parser.add_argument("--eligible", required=True, type=Path, help="Private JSON array of verified eligible NHL player IDs")
    parser.add_argument("--max-per-contestant", required=True, type=int)
    parser.add_argument("--expect-batch", help="Batch ID from the reviewed dry run")
    parser.add_argument("--expect-review", help="Review digest from the dry run for the approved checkpoint and policy")
    parser.add_argument("--stage-encrypted", type=Path, help="New encrypted archive path outside any checkout or web root")
    parser.add_argument("--recipient", help="Full fingerprint of the authorized administrator's GPG key")
    args = parser.parse_args()
    staging = args.stage_encrypted is not None
    if staging:
        if not args.expect_batch or not re.fullmatch("[0-9a-f]{64}", args.expect_review or "") or not re.fullmatch("[a-fA-F0-9]{40,64}", args.recipient or ""):
            parser.error("Staging requires a reviewed batch ID, review digest, and full GPG key fingerprint")
        if args.stage_encrypted.resolve().is_relative_to(REPOSITORY):
            parser.error("Stage the encrypted batch outside the repository")
    elif args.expect_batch or args.expect_review or args.recipient:
        parser.error("Approval and recipient options require --stage-encrypted")
    try:
        checkpoint = json.loads(args.checkpoint.read_text(encoding="utf-8"))
        eligible = json.loads(args.eligible.read_text(encoding="utf-8"))
        with args.csv_file.open(encoding="utf-8-sig", newline="") as source:
            changes = read_changes(source)
        approval_date = datetime.now(ZoneInfo("America/Toronto")).date() if staging else None
        report, archive = prepare_batch(checkpoint, changes, eligible, args.max_per_contestant, approval_date)
        if staging:
            if report["batchId"] != args.expect_batch or report["reviewDigest"] != args.expect_review:
                raise ValueError("The batch, scoring checkpoint or rules no longer match the reviewed dry run")
            if report["status"] == "already-applied":
                raise ValueError("This batch is already present in the official checkpoint")
            write_encrypted_archive(args.stage_encrypted, args.recipient, archive)
            print("Encrypted batch staged for the official roster cutover.")
        else:
            print(json.dumps(report, indent=2))
    except (csv.Error, KeyError, OSError, RuntimeError, TypeError, ValueError) as error:
        parser.exit(2, f"Batch validation failed. {error}\n")


if __name__ == "__main__":
    main()
