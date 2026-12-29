#!/usr/bin/env python3
"""Require an actual Cloudflare Access challenge on a public test page."""

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HOST = "https://batspool2027-private.pages.dev/"


def cloudflare(route, method="GET"):
    account = os.environ["CLOUDFLARE_ACCOUNT_ID"]
    request = urllib.request.Request(
        f"https://api.cloudflare.com/client/v4/accounts/{account}{route}",
        headers={"Authorization": f"Bearer {os.environ['CLOUDFLARE_API_TOKEN']}"}, method=method,
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = json.load(response)
    except (OSError, ValueError):
        sys.exit("Cloudflare policy lookup failed; check the deployment token permissions.")
    if not payload.get("success"):
        sys.exit("Cloudflare rejected the policy lookup.")
    return payload["result"]


def verify_policies():
    project = cloudflare("/pages/projects/batspool2027-private")
    if project.get("production_branch") != "main":
        sys.exit("Unexpected Cloudflare production branch.")
    apps = cloudflare("/access/apps?per_page=100")
    hostname = urllib.parse.urlparse(HOST).hostname
    for domain in (hostname, f"*.{hostname}"):
        matches = [app for app in apps if app.get("domain") == domain]
        if len(matches) != 1:
            sys.exit("Expected separate Access applications for production and preview hosts.")
        app_id = matches[0]["id"]
        policies = cloudflare(f"/access/apps/{app_id}/policies?per_page=100")
        allows = [policy for policy in policies if policy.get("decision") == "allow"]
        if not allows or any(policy.get("decision") not in {"allow", "deny"} for policy in policies):
            sys.exit("Access policies do not restrict visitors to the email allowlist.")
        for policy in allows:
            rules = policy.get("include", [])
            if not rules or any(set(rule) != {"email"} or not rule["email"].get("email") for rule in rules):
                sys.exit("Access allow policy must use individual email addresses.")
    print("Verified individual-email Access policies for production and preview.")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def verify_challenge(path):
    opener = urllib.request.build_opener(NoRedirect)
    for attempt in range(18):
        try:
            request = urllib.request.Request(urllib.parse.urljoin(HOST, path), headers={
                "User-Agent": "Mozilla/5.0 (compatible; DonniesPoolAccessCheck/1.0)", "Accept": "*/*",
            })
            response = opener.open(request, timeout=12)
        except urllib.error.HTTPError as error:
            response = error
        except urllib.error.URLError:
            time.sleep(5)
            continue
        with response:
            redirect_host = urllib.parse.urlparse(response.headers.get("Location", "")).hostname or ""
            print(f"Unauthenticated Access check for {path}: HTTP {response.status}", flush=True)
            if response.status == 403 and attempt >= 2:
                sys.exit("Repeated HTTP 403. Login flow not verified; deployment cannot proceed.")
            if response.status in (301, 302, 303, 307, 308) and redirect_host.endswith(".cloudflareaccess.com"):
                print(f"Cloudflare Access intercepts unauthenticated requests for {path}.")
                return
        time.sleep(5)
    sys.exit("No proven Cloudflare Access login barrier. Deployment cannot proceed.")


if __name__ == "__main__":
    verify_policies()
    verify_challenge("/")
    verify_challenge("/what-if/scoring.json")
    verify_challenge("/roster-form/input.json")
