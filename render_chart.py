"""Render either dashboard from the shared template and its selected dataset."""

import argparse
import json
import os
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parent
POOL_URL = "https://www.pickuphockey.com/hp/hp_viewstats.aspx"
WHAT_IF_MODULES = ("scoring.mjs", "what_if.mjs", "what_if_panel.mjs")


def relabel(value, names):
    if isinstance(value, dict):
        return {names.get(key, key): relabel(item, names) for key, item in value.items()}
    if isinstance(value, list):
        return [relabel(item, names) for item in value]
    return names.get(value, value) if isinstance(value, str) else value


def live_names(stats):
    # The seed order is fixed by the scoring updater. These IDs also stay fixed
    # if display aliases are changed in a future snapshot.
    ids = [f"pool-{i:02}" for i in range(1, len(stats["contestants"]) + 1)]
    try:
        names = json.loads(os.environ["CONTESTANT_NAMES"])
        if set(names) != set(ids):
            raise ValueError
        labels = [names[key] for key in ids]
        if any(not isinstance(name, str) or not name.strip() for name in labels):
            raise ValueError
        reserved = {"date", "Median Pace"}
        if len(set(labels)) != len(labels) or reserved.intersection(labels):
            raise ValueError
    except (KeyError, TypeError, ValueError):
        raise SystemExit("CONTESTANT_NAMES must map all pool IDs to unique display names.") from None
    return {c["name"]: name for c, name in zip(stats["contestants"], labels, strict=True)}


def what_if_data(scoring, roster_state, stats):
    if not scoring or not roster_state or (scoring["start"], scoring["through"]) != (stats["start"], stats["end"]):
        raise SystemExit("The protected What If build requires a complete scoring foundation.")
    scoring_view = {key: scoring[key] for key in ("schemaVersion", "start", "through")}
    scoring_view["days"] = [{"date": day["date"], "games": day["games"]} for day in scoring["days"]]
    catalogue = {pid: {key: profile[key] for key in ("name", "position", "lastBoxscoreTeam")}
                 for pid, profile in scoring["catalogue"].items()}
    amendments = []
    for index, batch in enumerate(roster_state["amendments"], 1):
        # The client needs the scoring chronology and stable player IDs. Use
        # neutral IDs and omit the real approval date and operator audit data.
        effective = batch["effectiveDate"]
        amendments.append({"batchId": f"roster-{index}", "effectiveDate": effective, "approvedDate": effective,
                           "changes": [{key: row[key] for key in ("contestantId", "removePlayerId", "addPlayerId")}
                                       for row in batch["changes"]]})
    original = [{"id": entry["id"], "slots": [{key: slot[key] for key in ("slot", "playerId", "draftRound")}
                                             for slot in entry["slots"]]}
                for entry in roster_state["originalDraft"]]
    expected = [f"pool-{index:02}" for index in range(1, len(stats["contestants"]) + 1)]
    if [entry["id"] for entry in original] != expected:
        raise SystemExit("The protected What If roster order does not match the scoring checkpoint.")
    rosters = {"schemaVersion": roster_state["schemaVersion"], "originalDraft": original, "amendments": amendments}
    return {"scoring": scoring_view, "rosters": rosters, "catalogue": catalogue}


def render(data, output, live, what_if=False):
    stats = json.loads(data.read_text(encoding="utf-8"))
    scoring, roster_state = stats.pop("leagueScoring", None), stats.pop("rosterState", None)
    stats.pop("whatIf", None)
    if what_if and not live:
        raise SystemExit("What If scoring data can only be rendered for the protected site.")
    last = stats["history"][-1]
    assert stats["benchmarkPointsPerDay"] == 4.5
    assert len(stats["contestants"]) == 11 and len(stats["history"]) == stats["days"]
    assert not stats["discrepancies"] and last["date"] == stats["end"]
    assert all(c["actualPoints"] == last[c["name"]] == sum(p["nhlPoints"] for p in c["players"])
               for c in stats["contestants"])
    assert {r["owner"] for r in stats["playerBoard"]["rows"]} == {c["name"] for c in stats["contestants"]}
    stats["pool"] = "DonniesPool2027"
    stats["demo"] = not live
    if live:
        stats = relabel(stats, live_names(stats))
    if what_if:
        # Keep the public artifact entirely independent of protected data.
        payload = what_if_data(scoring, roster_state, stats)
        out = output / "what-if"
        out.mkdir(parents=True, exist_ok=True)
        (out / "scoring.json").write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        for filename in WHAT_IF_MODULES:
            shutil.copyfile(ROOT / "scripts" / filename, out / filename)
        (output / "_headers").write_text("/what-if/*\n  Cache-Control: private, no-store\n  X-Content-Type-Options: nosniff\n", encoding="utf-8")
        stats["whatIf"] = True
    elif (output / "what-if").exists():
        # Guard against accidentally publishing a directory previously used for
        # an authenticated build. Require a separate clean output directory.
        raise SystemExit("Choose a clean output directory for this build.")

    template = (ROOT / "chart_template.html").read_text(encoding="utf-8")
    library = (ROOT / "echarts.min.js").read_text(encoding="utf-8")
    data_json = json.dumps(stats, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    link = f'href="{POOL_URL}" target="_blank" rel="noopener noreferrer"'
    replacements = {
        "__ECHARTS_LIB__": library.replace("</script", "<\\/script"),
        "__DATA_JSON__": data_json,
        "__POOL_SOURCE_LINK__": f'<a class="source-site-link" {link}>Official pool standings ↗</a>' if live else "",
        "__POOL_FOOTER_LINK__": f' Official pool link: <a {link}>PickupHockey.com</a>' if live else "",
    }
    for token, value in replacements.items():
        if template.count(token) != 1:
            raise SystemExit(f"Missing or duplicate template marker {token}")
        template = template.replace(token, value, 1)
    output.mkdir(parents=True, exist_ok=True)
    (output / "index.html").write_text(template, encoding="utf-8")
    shutil.copytree(ROOT / "assets", output / "assets", dirs_exist_ok=True)
    shutil.copytree(ROOT / "logo-preview", output / "assets" / "teams", dirs_exist_ok=True)
    shutil.copytree(ROOT / "licenses", output / "licenses", dirs_exist_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--what-if", action="store_true")
    parser.add_argument("--data", type=Path, default=ROOT / "data/demo.json")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    render(args.data, args.output, args.live, args.what_if)
