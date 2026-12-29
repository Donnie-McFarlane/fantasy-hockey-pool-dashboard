"""Browser smoke test for Tally CSV conversion, encrypted review and roster views."""
from functools import partial
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
from datetime import date

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from browser_what_if import QuietHandler
from render_chart import render
from test_official_rosters import TRADE
from test_what_if_build import fixture
from roster_cutover import apply, review


def main():
    with TemporaryDirectory() as directory:
        root = Path(directory)
        checkpoint = root / "fixture.json"
        source = fixture()
        report, _ = review(source, TRADE)
        official = apply(source, TRADE, report["reviewDigest"], date(2026, 10, 2))
        checkpoint.write_text(json.dumps(official), encoding="utf-8")
        subprocess.run(["node", ROOT / "scripts/roster_packet.mjs", "initialize", checkpoint], check=True)
        names = {f"pool-{i:02}": c["name"] for i, c in enumerate(official["contestants"],1)}
        with patch.dict(os.environ, {"CONTESTANT_NAMES": json.dumps(names)}):
            render(checkpoint, root / "protected", live=True, what_if=True, roster_upload=True)
        handler = partial(QuietHandler,directory=directory)
        with ThreadingHTTPServer(("127.0.0.1",0),handler) as server:
            Thread(target=server.serve_forever,daemon=True).start()
            base = f"http://127.0.0.1:{server.server_port}/protected/"
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch()
                    for width in (1280,390):
                        page = browser.new_page(viewport={"width":width,"height":850})
                        page.set_default_timeout(8000)
                        errors = []
                        page.on("pageerror",lambda error: errors.append(error.stack))
                        page.goto(base)
                        expect(page.locator("#standings tr").first).to_contain_text("Fixture 01")
                        page.get_by_role("button",name="Original draft",exact=True).click()
                        expect(page.locator("#standings tr").first).to_contain_text("Fixture 02")
                        page.get_by_role("button",name="Compare",exact=True).click()
                        expect(page.locator("#rosterComparisonSummary")).to_contain_text("Points/player-game")
                        expect(page.locator("#wiLineKey")).to_contain_text("Original draft")
                        page.get_by_role("button",name="Official rosters",exact=True).click()
                        expect(page.locator("#standings tr").first).to_contain_text("Fixture 01")
                        page.get_by_role("link",name="Roster reference and Tally CSV upload").click()
                        expect(page.get_by_role("heading",name="Roster and NHL player IDs")).to_be_visible()
                        expect(page.locator("#roster-table")).to_contain_text("Fixture player 1")
                        page.get_by_label("Find an NHL player").fill("Fixture player 250")
                        expect(page.locator("#player-results")).to_contain_text("250")
                        tally = ("Submission ID,Effective date,Contestant ID,Outgoing NHL player ID,Incoming NHL player ID,Additional replacements\n"
                                 "fake,2026-09-30,pool-01,1,13,pool-02\n")
                        tally = tally.replace(",pool-02\n",',"pool-02,13,1"\n')
                        page.locator("#csv-file").set_input_files({"name":"tally.csv","mimeType":"text/csv","buffer":tally.encode()})
                        with page.expect_download() as downloaded:
                            page.get_by_role("button",name="Download roster CSV").click()
                        csv = Path(downloaded.value.path()).read_text(encoding="utf-8")
                        assert csv == TRADE
                        page.get_by_role("button",name="Encrypt for upload").click()
                        expect(page.locator("#roster-packet")).to_be_visible()
                        packet = page.locator("#roster-packet").input_value()
                        with page.expect_download() as downloaded:
                            page.get_by_role("button",name="Save private review key").click()
                        key = downloaded.value.path()
                        event = root / f"event-{width}.json"
                        event.write_text(json.dumps({"inputs":{"roster_packet":packet}}),encoding="utf-8")
                        request = root / f"request-{width}.json"
                        subprocess.run(["node",ROOT / "scripts/roster_packet.mjs","open",checkpoint,request],
                                       env={**os.environ,"GITHUB_EVENT_PATH":str(event)},check=True)
                        assert json.loads(request.read_text())["csv"].replace("\r\n","\n") == TRADE
                        plaintext = root / f"report-{width}.json"
                        plaintext.write_text(json.dumps(report))
                        sealed = root / f"sealed-{width}.json"
                        subprocess.run(["node",ROOT / "scripts/roster_packet.mjs","seal-review",request,sealed,plaintext],check=True)
                        page.locator("#review-report").set_input_files(sealed)
                        page.locator("#review-key").set_input_files(key)
                        page.get_by_role("button",name="Open review").click()
                        expect(page.locator("#review-meta")).to_contain_text(report["batchId"])
                        expect(page.locator("#approval-code")).to_have_value(report["reviewDigest"])
                        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                        assert not errors, errors
                        page.close()
                        print(f"Roster review, upload and comparison passed at {width}px.")
                    browser.close()
            finally:
                server.shutdown()


if __name__ == "__main__":
    main()
