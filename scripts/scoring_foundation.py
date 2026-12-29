"""Build and verify the encrypted scoring foundation against the current checkpoint."""

from concurrent.futures import ThreadPoolExecutor
import datetime as dt
import importlib.util
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
OPENER = dt.date(2026, 9, 29)
SEASON = 20262027
SCHEMA = 1
ROLLING_DAYS = 7
DAY = dt.timedelta(days=1)


def load_nhl_source():
    spec = importlib.util.spec_from_file_location("update_pool_day", ROOT / "update_pool_day.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def original_rosters(pool, draft):
    if len(pool["contestants"]) != 11:
        raise ValueError("The checkpoint must contain all eleven original rosters")
    contestants = []
    original_members = pool.get("originalRosterPlayers")
    players = ([list(group.values()) for group in original_members] if original_members is not None
               else [contestant["players"] for contestant in pool["contestants"]])
    for index, roster in enumerate(players, 1):
        slots = [
            {"slot": draft[str(p["playerId"])][0],
             "draftRound": draft[str(p["playerId"])][0], "playerId": p["playerId"]}
            for p in roster
        ]
        contestants.append({"id": f"pool-{index:02}", "slots": sorted(slots, key=lambda p: p["slot"])})
    expected = {"schemaVersion": SCHEMA, "originalDraft": contestants, "amendments": []}
    saved = pool.get("rosterState", expected)
    if saved.get("schemaVersion") != SCHEMA or saved.get("originalDraft") != expected["originalDraft"]:
        raise ValueError("Unexpected change to the original draft roster state")
    if saved.get("amendments") and original_members is None:
        raise ValueError("Unexpected change to the roster state without an immutable original player snapshot")
    return saved


def fetch_day(date, source):
    games = source.validated_game_ids(date, league_wide=True)
    rows = source.boxscore_rows(date, None, game_ids=games, log=False)
    lines_by_game = {game_id: [] for game_id in sorted(games)}
    profiles = {}
    for row in rows:
        pid, game_id = row["playerId"], row["gameId"]
        if row["gameDate"] != str(date) or game_id not in lines_by_game:
            raise ValueError("NHL returned a player line outside the verified schedule")
        team = row["team"]
        lines_by_game[game_id].append([pid, team, row["goals"], row["assists"], row["played"]])
        profiles[str(pid)] = {
            "name": row["name"], "position": row["position"], "lastBoxscoreTeam": team,
        }
    if not all(lines_by_game.values()):
        raise ValueError("A finalized NHL game has no player lines")
    return {"date": str(date), "games": list(lines_by_game.items()), "profiles": profiles}


def date_range(first, last):
    for offset in range((last - first).days + 1):
        yield first + dt.timedelta(days=offset)


def build_scoring(pool, source, *, rebuild=False):
    first = dt.date.fromisoformat(pool["start"])
    through = dt.date.fromisoformat(pool["end"])
    if first != OPENER or through < first or through > source.REGULAR_SEASON_END:
        raise ValueError("Checkpoint dates do not match the regular-season scoring bounds")
    previous = pool.get("leagueScoring")
    kept = []
    if previous and not rebuild:
        if (previous["schemaVersion"] != SCHEMA or previous["season"] != SEASON
                or previous["start"] != str(first)):
            raise ValueError("Unsupported league scoring checkpoint")
        old_end = dt.date.fromisoformat(previous["through"])
        old_days = previous["days"]
        if old_end > through or [d["date"] for d in old_days] != [str(d) for d in date_range(first, old_end)]:
            raise ValueError("League scoring checkpoint dates are incomplete")
        refresh_start = max(first, min(old_end + DAY, through - (ROLLING_DAYS - 1) * DAY))
        kept = [day for day in old_days if day["date"] < str(refresh_start)]
    else:
        refresh_start = first

    with ThreadPoolExecutor(max_workers=4) as workers:
        fetched = list(workers.map(lambda date: fetch_day(date, source), date_range(refresh_start, through)))
    days = kept + fetched
    catalogue = {}
    for day in days:
        for pid, fields in day["profiles"].items():
            catalogue[pid] = {**fields, "lastBoxscoreDate": day["date"]}
    return {
        "schemaVersion": SCHEMA, "season": SEASON, "start": str(first), "through": str(through),
        "days": days, "catalogue": catalogue,
    }


def run_engine(scoring, rosters):
    # The workhorse is an ES module with no Node dependencies. Only this
    # command-line adapter reads stdin.
    data = {"scoring": {key: scoring[key] for key in ("schemaVersion", "start", "through", "days")},
            "rosters": rosters}
    data["scoring"]["days"] = [{key: day[key] for key in ("date", "games")} for day in scoring["days"]]
    try:
        result = subprocess.run(
            ["node", ROOT / "scripts/scoring_cli.mjs"], input=json.dumps(data),
            capture_output=True, text=True, check=True, timeout=60,
        )
        return json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        raise RuntimeError("The shared scoring engine failed to validate the foundation") from None


def verify_legacy(pool, computed):
    history = pool["history"]
    days = computed["days"]
    if len(days) != len(history) or len(days) != pool["days"]:
        raise ValueError("Scoring parity failed: history length differs")
    names = {f"pool-{index:02}": c["name"] for index, c in enumerate(pool["contestants"], 1)}
    for saved, day in zip(history, days, strict=True):
        if (day["date"] != saved["date"] or day["benchmark"] != saved["Median Pace"]
                or any(day["cumulative"][pid] != saved[name] for pid, name in names.items())):
            raise ValueError(f"Scoring parity failed for {day['date']}")
    players_by_id = {}
    for contestant_id, contestant in zip(names, pool["contestants"], strict=True):
        totals = computed["playerTotals"][contestant_id]
        if contestant["actualPoints"] != days[-1]["cumulative"][contestant_id]:
            raise ValueError("Scoring parity failed: current contestant total differs")
        for player in contestant["players"]:
            player_id = str(player["playerId"])
            if totals[player_id]["points"] != player["nhlPoints"]:
                raise ValueError("Scoring parity failed: current player total differs")
            players_by_id[player["playerId"]] = totals[player_id]["points"]
    board = pool["playerBoard"]
    if board["end"] != pool["end"] or {r["id"] for r in board["rows"]} != set(players_by_id):
        raise ValueError("Scoring parity failed: player board cutoff or player set differs")
    week = {}
    night = {}
    for day in days:
        if day["date"] < board["start"]:
            continue
        for line in day["players"]:
            pid = line["playerId"]
            week[pid] = week.get(pid, 0) + line["points"]
            if day["date"] == board["end"]:
                night[pid] = night.get(pid, 0) + line["points"]
    mismatches = {"total": 0, "night": 0, "appearance": 0, "week": 0}
    for row in board["rows"]:
        pid = row["id"]
        # Older checkpoints use a null week when a player made no appearances.
        # Keep it distinct from a played week with zero points.
        expected_week = week.get(pid)
        saved_week = row["week"]
        if expected_week is None and saved_week == 0:
            expected_week = 0
        mismatches["total"] += row["total"] != players_by_id[pid]
        mismatches["night"] += row["night"] != night.get(pid)
        mismatches["appearance"] += row["playedLastNight"] != (pid in night)
        mismatches["week"] += saved_week != expected_week
    if any(mismatches.values()):
        counts = ", ".join(f"{field}={count}" for field, count in mismatches.items())
        raise ValueError(f"Scoring parity failed: player board contributions differ ({counts})")


def recent_roster_rows(scoring, pool):
    player_ids = {p["playerId"] for c in pool["contestants"] for p in c["players"]}
    through = dt.date.fromisoformat(scoring["through"])
    days = {str(date): [] for date in date_range(through - (ROLLING_DAYS - 1) * DAY, through)}
    for day in scoring["days"][-ROLLING_DAYS:]:
        days[day["date"]] = [
            {"playerId": pid, "gameId": game_id, "goals": goals,
             "assists": assists, "points": goals + assists}
            for game_id, lines in day["games"]
            for pid, _team, goals, assists, played in lines
            if pid in player_ids and played
        ]
    return days


def prepare_foundation(pool, *, rebuild=False):
    draft = json.loads((ROOT / "scripts/draft.json").read_text(encoding="utf-8"))
    rosters = original_rosters(pool, draft)
    scoring = build_scoring(pool, load_nhl_source(), rebuild=rebuild)
    return rosters, scoring


def validate_foundation(pool, rosters, scoring):
    computed = run_engine(scoring, rosters)
    if rosters["amendments"]:
        from official_rosters import verify_projection
        verify_projection(pool, computed)
    else:
        verify_legacy(pool, computed)
    print(f"Scoring foundation parity verified for {len(computed['days'])} dates through {pool['end']}",
          flush=True)
