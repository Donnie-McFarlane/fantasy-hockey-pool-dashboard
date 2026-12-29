"""Run the What If regression flow in Chromium against an anonymized fixture."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import time
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from render_chart import render
from test_what_if_build import fixture


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def move(row, owner, outgoing, incoming, date=None):
    if date:
        row.get_by_label("Effective date").fill(date)
    row.get_by_label("Contestant", exact=True).select_option(owner)
    row.get_by_label("Outgoing player").select_option(outgoing)
    row.get_by_label("Find an NHL player").fill("Fixture player " + incoming)
    row.get_by_label("Incoming player").select_option(incoming)


def verify_scenario(browser, base, width):
    phone = width <= 400
    page = browser.new_page(viewport={"width": width, "height": 900}, is_mobile=phone, has_touch=phone)
    page.set_default_timeout(8000)
    errors, requests = [], []
    page.on("pageerror", lambda error: errors.append(error.stack or str(error)))
    page.on("request", lambda request: requests.append(request.url))
    page.goto(base + "/protected/")
    expect(page.locator("#standings tr")).to_have_count(11)
    expect(page.locator("#periodLabel")).to_contain_text("3 days")
    assert not page.locator("#what-if details").evaluate("(el) => el.open")
    assert not any("scoring.json" in url for url in requests)
    page.get_by_role("button", name="Open section menu").click()
    page.get_by_role("link", name="What if..?", exact=True).click()
    page.locator("#what-if summary").press("Enter")
    panel = page.locator("#what-if")
    expect(panel.locator("form")).to_be_visible()
    expect(panel.locator(".wi-new")).to_have_text("new")
    expect(panel).to_have_css("background-color", "rgb(237, 245, 253)")
    row = panel.locator("fieldset").nth(0)
    apply = panel.get_by_role("button", name="Apply scenario")
    if phone:
        expect(row.locator(".wi-help")).to_be_hidden()
        layout = row.evaluate("""el => {
          const grid = el.querySelector('.wi-fields').getBoundingClientRect();
          const controls = [...el.querySelectorAll('.wi-fields input, .wi-fields select')];
          const rects = controls.map(control => control.getBoundingClientRect());
          const fits = rects.every(r => r.left >= grid.left - 1 && r.right <= grid.right + 1 && r.height >= 44);
          const shareRow = Math.abs(rects[0].top - rects[1].top) < 1;
          const widePickers = rects.slice(2).every(r => Math.abs(r.width - grid.width) < 1);
          const readableControls = controls.every(control => {
            const style = getComputedStyle(control);
            return parseFloat(style.fontSize) >= 16 && parseInt(style.fontWeight, 10) === 400;
          });
          const touchActions = [...el.closest('form').querySelectorAll('.wi-actions button')]
            .every(button => button.getBoundingClientRect().height >= 44);
          return {fits, shareRow, widePickers, readableControls, touchActions};
        }""")
        assert layout == {"fits": True, "shareRow": width > 360, "widePickers": True,
                          "readableControls": True, "touchActions": True}, layout

    incoming = row.get_by_label("Incoming player")
    undrafted = row.get_by_role("checkbox", name="Undrafted only")
    expect(undrafted).not_to_be_checked()
    expect(incoming.locator("option").nth(1)).to_contain_text("Fixture player 250 · 5 pts")
    expect(incoming.locator("option").nth(2)).to_contain_text("Fixture player 13 · 4 pts")
    expect(incoming.locator("option").nth(3)).to_contain_text("Fixture player 251 · 3 pts")
    expect(incoming.locator("option").nth(5)).to_contain_text("Fixture player 252 · 0 pts")
    incoming.select_option("13")
    undrafted.check()
    expect(incoming).to_have_value("")
    expect(incoming.locator('option[value="13"]')).to_have_count(0)
    expect(incoming.locator('option[value="1"]')).to_have_count(0)
    expect(incoming.locator("option").nth(2)).to_contain_text("Fixture player 251 · 3 pts")
    row.get_by_label("Find an NHL player").fill("Fixture player 13")
    expect(incoming.locator("option")).to_have_count(1)
    expect(row.locator(".wi-help")).to_have_text("No players match.")
    undrafted.uncheck()
    expect(incoming.locator('option[value="13"]')).to_have_count(1)
    row.get_by_label("Find an NHL player").fill("")

    board = page.locator("#player-board")
    group = board.get_by_label("Player group")
    expect(group).to_have_value("pool")
    group.select_option("undrafted")
    expect(board.locator("tbody tr").first).to_contain_text("Fixture player 250")
    expect(board.locator(".pb-nav span")).to_have_text("22 players · 1 / 2")
    expect(board.locator("tbody")).not_to_contain_text("Fixture player 13")
    expect(board.locator("tbody .wi-delta")).to_have_count(0)
    board.get_by_role("button", name="Fixture player 250", exact=True).click()
    expect(board.locator(".pb-detail")).to_contain_text("NHL season · 5 pts · 5 G · 0 A · 2 GP")
    expect(board.locator(".pb-detail")).not_to_contain_text("pool credit")
    board.get_by_role("button", name="Next", exact=True).click()
    expect(board.locator(".pb-nav span")).to_have_text("22 players · 2 / 2")
    board.get_by_role("button", name="Previous", exact=True).click()
    board.get_by_label("Availability").select_option("injured")
    expect(board.locator(".pb-nav span")).to_have_text("1 players · 1 / 1")
    board.get_by_label("Availability").select_option("")
    group.select_option("pool")

    move(row, "pool-01", "1", "13")
    apply.click()
    expect(panel.get_by_role("alert")).to_contain_text("multiple roster slots")
    assert page.evaluate("comparison === null")

    move(row, "pool-01", "1", "250")
    started = time.monotonic()
    apply.click()
    expect(panel.locator(".wi-indicator")).to_be_visible()
    duration = time.monotonic() - started
    expect(page.locator("#standings tr").first).to_contain_text("Fixture 01")
    expect(page.locator("#standings tr").first.locator("td").nth(2)).to_contain_text("+4 pts")
    note = page.locator("#standings tr").first.locator("td").nth(2).locator(".wi-delta")
    expect(note).to_have_css("color", "rgb(35, 95, 147)")
    expect(note).to_have_css("text-decoration-line", "underline")
    expect(page.locator("#dailyScorers")).to_contain_text("Fixture 01")
    expect(page.locator("#dailyScorers")).to_contain_text("+3 pts")
    expect(page.locator("#dailyMoney")).to_contain_text("Fixture 01")
    expect(panel.locator("#wiSummary")).to_contain_text("Points/player-game")
    expect(panel.locator("#wiSummary")).to_contain_text("+2.00 pts/gm")
    expect(page.locator("#puckTable tbody tr").first).to_contain_text("+3 pts")
    expect(page.locator("#ns-grid")).to_contain_text("Fixture player 250")
    expect(page.locator("#ns-grid")).to_contain_text("Official")
    expect(page.locator("#player-board tbody")).to_contain_text("Fixture player 250")
    page.get_by_role("button", name="Fixture player 250", exact=True).click()
    expect(page.locator(".pb-detail")).to_contain_text("5 G · 0 A · 2 GP")
    expect(page.locator(".pb-detail")).to_contain_text("NHL season · 5 pts")
    expect(page.locator(".pb-detail")).to_contain_text("Injury Day-To-Day · Scheduled tonight Yes")
    removed = page.locator("#player-board tr").filter(has_text="Official roster only")
    expect(removed.locator(".pb-selected")).to_have_text("1-1")
    removed.get_by_role("button", name="Fixture player 1", exact=True).click()
    detail = page.locator(".pb-detail")
    expect(detail).to_contain_text("NHL season · 1 pts · 1 G · 0 A · 2 GP · 0.50 pts/gm")
    expect(detail).to_contain_text("Official pool credit · 1 pts · 1 G · 0 A · 2 GP · 0.50 pts/gm")
    expect(detail).to_contain_text("What if..? pool credit · 0 pts")
    group.select_option("undrafted")
    expect(board.locator("tbody")).not_to_contain_text("Fixture player 250")
    expect(board.get_by_role("button", name="Fixture player 1", exact=True)).to_be_visible()
    expect(board.locator("tbody .wi-delta")).to_have_count(0)
    group.select_option("pool")
    chart_state = page.evaluate("""() => ({
      official: chart.getOption().series.filter(s => s.name.includes(' · Official')).map(s => s.lineStyle.type),
      bars: bars.getOption().series[0].data.filter(Boolean).length,
      overflows: document.documentElement.scrollWidth > innerWidth
    })""")
    assert chart_state == {"official": ["dashed"], "bars": 1, "overflows": False}, chart_state

    page.get_by_role("button", name="Points/day", exact=True).click()
    expect(page.locator("#lineTitle")).to_contain_text("pace")
    page.locator("#fromDate").fill("2026-09-30")
    page.locator("#toDate").fill("2026-09-30")
    page.get_by_role("button", name="Apply dates").click()
    expect(panel.locator("#wiSummary")).to_contain_text("2026-09-30 to 2026-09-30")
    assert page.evaluate("bars.getOption().series[0].data.filter(Boolean).length") == 0
    legend = page.locator("#legend button").filter(has_text="Fixture 01")
    legend.click()
    expect(legend).to_have_attribute("aria-pressed", "false")
    expect(panel.locator("#wiSummary")).not_to_contain_text("Fixture 01")
    expect(page.locator("#player-board tbody")).not_to_contain_text("Fixture player 250")
    expect(page.locator("#ns-grid")).not_to_contain_text("Fixture player 250")
    page.get_by_role("button", name="Show everyone").click()

    panel.get_by_role("button", name="Reset to official").click()
    expect(panel.locator(".wi-indicator")).to_be_hidden()
    expect(page.locator("#standings tr").first).to_contain_text("Fixture 02")
    panel.get_by_role("button", name="Undo").click()
    expect(panel.locator(".wi-indicator")).to_be_visible()
    move(panel.locator("fieldset").nth(0), "pool-01", "1", "13", "2026-10-01")
    panel.get_by_role("button", name="Add substitution").click()
    move(panel.locator("fieldset").nth(1), "pool-02", "13", "1", "2026-10-01")
    apply.click()
    expect(panel.locator(".wi-status")).to_contain_text("2 applied")
    assert page.evaluate("view.history.map(x => x['Fixture 01'])") == [1, 1, 4]
    expect(page.locator("#ns-grid")).to_contain_text("Fixture player 13")

    page.reload()
    expect(panel.locator(".wi-indicator")).to_be_hidden()
    assert page.evaluate("comparison === null && !localStorage.length && !sessionStorage.length")
    assert requests.count(base + "/protected/what-if/scoring.json") == 1
    assert all(url.startswith(base) for url in requests)
    assert not errors, errors
    page.close()
    print(f"{width}px browser scenario passed (fixture applied in {duration:.2f}s)")


def main():
    with TemporaryDirectory() as folder:
        root = Path(folder)
        document = fixture()
        document["playerBoard"]["leagueProfiles"] = {"250": {
            "name": "Fixture player 250", "currentTeam": "MTL", "injury": "Day-To-Day", "tonight": True,
        }}
        source = root / "fixture.json"
        source.write_text(json.dumps(document), encoding="utf-8")
        names = {f"pool-{i:02}": contestant["name"] for i, contestant in enumerate(document["contestants"], 1)}
        with patch.dict("os.environ", {"CONTESTANT_NAMES": json.dumps(names)}):
            render(source, root / "protected", live=True, what_if=True)
        render(ROOT / "data" / "demo.json", root / "public", live=False)
        handler = partial(QuietHandler, directory=folder)
        with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{server.server_port}"
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch()
                    for width in (1280, 390, 320):
                        verify_scenario(browser, base, width)
                    page = browser.new_page()
                    errors = []
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    page.goto(base + "/public/")
                    expect(page.locator("#what-if")).to_be_hidden()
                    expect(page.locator("#player-board").get_by_label("Player group")).to_have_count(0)
                    expect(page.locator("#standings tr")).to_have_count(11)
                    assert not errors, errors
                    print("Public demo loaded without What If scoring data.")
                    browser.close()
            finally:
                server.shutdown()


if __name__ == "__main__":
    main()
