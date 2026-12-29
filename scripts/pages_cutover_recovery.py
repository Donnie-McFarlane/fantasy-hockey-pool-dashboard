"""Restore the prior Cloudflare deployment if an official cutover cannot be committed."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from uuid import UUID

from verify_access import cloudflare, verify_challenge

PROJECT = "/pages/projects/batspool2027-private"


def active_deployment():
    deployment = cloudflare(PROJECT)["canonical_deployment"]
    UUID(deployment["id"])
    if deployment.get("environment") != "production":
        raise ValueError("Could not establish the active production deployment")
    return deployment


def previous_commit_published():
    ref = "refs/remotes/origin/live-state-cutover-recovery"
    for _ in range(3):
        try:
            subprocess.run(["git", "fetch", "origin", "refs/heads/live-state:" + ref],
                           timeout=25, check=True, capture_output=True)
            marker = json.loads(subprocess.check_output(["git", "show", ref + ":refresh-status.json"], timeout=10))
        except (subprocess.SubprocessError, ValueError, OSError):
            time.sleep(2)
            continue
        return (str(marker.get("run_id")) == os.environ["GITHUB_RUN_ID"] and
                str(marker.get("run_attempt")) == os.environ["GITHUB_RUN_ATTEMPT"])
    raise RuntimeError("Unable to verify the GitHub checkpoint; automatic rollback stopped")


def restore(path):
    if previous_commit_published():
        print("The new encrypted checkpoint is already in GitHub. Production was left on that version.")
        return
    before = path.read_text(encoding="utf-8").strip()
    UUID(before)
    current = active_deployment()
    if current["id"] == before:
        print("Production is still on its prior deployment.")
        return
    label = f"Official roster publication {os.environ['GITHUB_RUN_ID']}-{os.environ['GITHUB_RUN_ATTEMPT']}"
    metadata = current.get("deployment_trigger", {}).get("metadata", {})
    if metadata.get("commit_message") != label:
        raise RuntimeError("Production changed outside this roster run; no automatic rollback")
    cloudflare(f"{PROJECT}/deployments/{before}/rollback", method="POST")
    for _ in range(6):
        if active_deployment()["id"] == before:
            verify_challenge("/")
            print("Restored the previous protected production deployment after the checkpoint save failed.")
            return
        time.sleep(3)
    raise RuntimeError("The restored Cloudflare deployment could not be confirmed")


if __name__ == "__main__":
    target = Path(sys.argv[2])
    try:
        if sys.argv[1] == "capture":
            target.write_text(active_deployment()["id"], encoding="utf-8")
            print("Recorded the previous production deployment for recovery.")
        else:
            restore(target)
    except (OSError, TypeError, ValueError, RuntimeError) as error:
        sys.exit(str(error))
