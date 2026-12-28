"""Append finalized NHL regular-season game days to DonniesPool2027.

This fetches only the requested *new* day, in five batches of roster IDs,
and refuses to publish a partial game night. Run the renderer afterward.

    python3 update_pool_day.py --through 2026-11-15

With no --through argument, catches up through yesterday in Toronto time.
It is idempotent: dates already present in pool_data.json are never counted twice.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import statistics
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parent
DATA_PATH = ROOT / "pool_data.json"
SEASON = 20262027
REGULAR_SEASON_END = dt.date(2027, 4, 10)
STATS_URL = "https://api.nhle.com/stats/rest/en/skater/summary"


def fetch_json(url: str, params: dict[str, str] | None = None) -> dict:
    command = ["curl", "--fail", "--silent", "--show-error", "--retry", "2", "--max-time", "45"]
    if params:
        command.append("--get")
    command.append(url)
    for key, value in (params or {}).items():
        command.extend(("--data-urlencode", f"{key}={value}"))
    result = subprocess.run(command, check=True, capture_output=True, text=True, timeout=55)
    return json.loads(result.stdout)


def validated_game_ids(date: dt.date, *, league_wide: bool = False) -> set[int]:
    response = fetch_json(f"https://api-web.nhle.com/v1/score/{date.isoformat()}")
    if not isinstance(response.get("games"), list):
        raise RuntimeError(f"NHL scoreboard missing games array for {date}; no update")
    if league_wide and response.get("currentDate") != date.isoformat():
        raise RuntimeError(f"NHL scoreboard returned the wrong date for {date}")
    games = [game for game in response["games"] if game.get("gameType") == 2]
    if league_wide:
        games = [game for game in games if game.get("gameScheduleState") not in ("PPD", "CNCL")]
    unfinished = [(g["id"], g.get("gameState")) for g in games if g.get("gameState") not in ("OFF", "FINAL")]
    if unfinished:
        raise RuntimeError(f"Refusing partial NHL results for {date}: {unfinished}")
    if games and len({g["id"] for g in games}) != len(games):
        raise RuntimeError(f"Duplicate game IDs in NHL schedule for {date}")
    return {g["id"] for g in games}


def player_game_rows(date: dt.date, player_ids: list[int]) -> list[dict]:
    # Final game box scores are more reliable here than the stats REST batches,
    # and require only one request per game rather than a query per player.
    # Use the REST batches only if the box-score transport itself fails.
    try:
        return boxscore_rows(date, set(player_ids))
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as error:
        print(f"NHL box score endpoint failed ({type(error).__name__}: {error}); trying stats REST batches", flush=True)
    batches = [player_ids[i:i + 30] for i in range(0, len(player_ids), 30)]

    def batch_query(ids: list[int]) -> list[dict]:
        expression = (
            f"seasonId={SEASON} and gameTypeId=2 "
            f'and gameDate>="{date.isoformat()}" and gameDate<="{date.isoformat()}" '
            f"and playerId in ({','.join(map(str, ids))})"
        )
        response = fetch_json(STATS_URL, {
            "isAggregate": "false", "isGame": "true", "start": "0", "limit": "-1",
            "cayenneExp": expression,
        })
        if len(response.get("data", [])) != response.get("total"):
            raise RuntimeError(f"NHL stats batch truncated for {date}")
        return response["data"]

    try:
        with ThreadPoolExecutor(max_workers=3) as executor:
            return [record for rows in executor.map(batch_query, batches) for record in rows]
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as error:
        print(f"NHL stats endpoint failed ({type(error).__name__}: {error}); verifying final game box scores instead", flush=True)
        return boxscore_rows(date, set(player_ids))


def boxscore_rows(
    date: dt.date,
    drafted_ids: set[int] | None,
    *,
    game_ids: set[int] | None = None,
    log: bool = True,
) -> list[dict]:
    """Read validated box scores. With no player filter, include league metadata."""
    if game_ids is None:
        game_ids = validated_game_ids(date, league_wide=drafted_ids is None)
    rows = []
    for game_id in sorted(game_ids):
        game = fetch_json(f"https://api-web.nhle.com/v1/gamecenter/{game_id}/boxscore")
        if game.get("id") != game_id or game.get("gameState") not in ("FINAL", "OFF"):
            raise RuntimeError(f"Unfinalized or wrong box score: {game_id}")
        if drafted_ids is None and (game.get("gameType") != 2 or game.get("gameDate") != date.isoformat()):
            raise RuntimeError(f"Box score outside the requested regular-season date: {game_id}")
        # Reconcile discrepancies against official goal events, including goalie goals.
        sides = ("homeTeam", "awayTeam")
        players = {}
        for side in sides:
            group = game["playerByGameStats"][side]
            players[side] = [
                dict(player, group=role)
                for role in ("forwards", "defense", "goalies")
                for player in group.get(role, [])
            ]
            if len({p["playerId"] for p in players[side]}) != len(players[side]):
                raise RuntimeError(f"Duplicate player in box score {game_id}/{side}")
        outcome = game.get("gameOutcome", {}).get("lastPeriodType") or game.get("periodDescriptor", {}).get("periodType")
        expected = {side: game[side]["score"] - int(outcome == "SO" and game[side]["score"] > game["awayTeam" if side == "homeTeam" else "homeTeam"]["score"]) for side in sides}
        if any(sum(p.get("goals", 0) for p in players[side]) != expected[side] for side in sides):
            pbp = fetch_json(f"https://api-web.nhle.com/v1/gamecenter/{game_id}/play-by-play")
            if pbp.get("id") != game_id or pbp.get("gameState") not in ("FINAL", "OFF"):
                raise RuntimeError(f"Wrong or unfinished play-by-play: {game_id}")
            if any(pbp[side]["score"] != game[side]["score"] for side in sides):
                raise RuntimeError(f"Official final scores disagree: {game_id}")
            if not isinstance(pbp.get("plays"), list):
                raise RuntimeError(f"Missing play-by-play events: {game_id}")
            outcome = pbp.get("gameOutcome", {}).get("lastPeriodType") or pbp.get("periodDescriptor", {}).get("periodType") or outcome
            counts = {side: 0 for side in sides}
            totals = {}
            owners = {game[side]["id"]: side for side in sides}
            membership = {p["playerId"]: side for side in sides for p in players[side]}
            seen_events = set()
            for event in pbp["plays"]:
                if event.get("typeDescKey") != "goal" or event.get("periodDescriptor", {}).get("periodType") == "SO":
                    continue
                event_id = event["eventId"]
                if event_id in seen_events:
                    raise RuntimeError(f"Duplicate goal event: {game_id}/{event_id}")
                seen_events.add(event_id)
                details = event["details"]
                side = owners[details["eventOwnerTeamId"]]
                counts[side] += 1
                ids = [details["scoringPlayerId"]] + [details[k] for k in ("assist1PlayerId", "assist2PlayerId") if details.get(k)]
                if len(set(ids)) != len(ids) or any(membership.get(pid) != side for pid in ids):
                    raise RuntimeError(f"Invalid goal attribution: {game_id}/{event_id}")
                for i, pid in enumerate(ids):
                    totals.setdefault(pid, [0, 0])[int(i > 0)] += 1
            expected = {side: game[side]["score"] - int(outcome == "SO" and game[side]["score"] > game["awayTeam" if side == "homeTeam" else "homeTeam"]["score"]) for side in sides}
            if counts != expected:
                raise RuntimeError(f"Play-by-play goal totals disagree with final score: {game_id}: {counts}/{expected}")
            for side in sides:
                for p in players[side]:
                    g, a = totals.get(p["playerId"], (0, 0))
                    if log and (g, a) != (p.get("goals", 0), p.get("assists", 0)):
                        print(f"Official goal-event reconciliation: {game_id}/{p['playerId']}", flush=True)
                    p.update(goals=g, assists=a, points=g+a)
            if log:
                print(f"Verified official play-by-play reconciliation: {game_id}", flush=True)
        for side in sides:
            for p in players[side]:
                g, a = p.get("goals", 0), p.get("assists", 0)
                points = p.get("points", g+a)
                if points != g+a:
                    raise RuntimeError(f"Goal/assist mismatch: {game_id}/{p['playerId']}")
                if drafted_ids is not None and p["playerId"] not in drafted_ids:
                    continue
                row = {"playerId": p["playerId"], "gameId": game_id,
                       "gameDate": date.isoformat(), "goals": g,
                       "assists": a, "points": points}
                if drafted_ids is None:
                    # A dressed backup goalie does not count as a game played.
                    toi = p["toi"] if p["group"] == "goalies" else p.get("toi")
                    row.update(
                        team=game[side]["abbrev"],
                        position=p["position"],
                        name=p["name"]["default"],
                        played=int(p["group"] != "goalies" or toi not in ("0:00", "00:00")),
                    )
                rows.append(row)
        if log:
            print(f"Verified final NHL box score: {game_id}", flush=True)
    return rows


def append_day(pool: dict, date: dt.date) -> tuple[dict, dict]:
    prev_date = dt.date.fromisoformat(pool["end"])
    if date != prev_date + dt.timedelta(days=1):
        raise ValueError(f"New day must be immediately after {prev_date}: got {date}")
    expected_games = validated_game_ids(date)
    ids = sorted({player["playerId"] for c in pool["contestants"] for player in c["players"]})
    rows = player_game_rows(date, ids) if expected_games else []
    allowed = set(ids)
    seen = set()
    points = {player_id: 0 for player_id in ids}
    actual_games = set()
    for row in rows:
        player_id, game_id = row["playerId"], row["gameId"]
        if player_id not in allowed or game_id not in expected_games or row["gameDate"] != date.isoformat():
            raise RuntimeError(f"Unexpected NHL player/game record: {player_id}/{game_id}")
        if (player_id, game_id) in seen:
            raise RuntimeError(f"Duplicate player/game: {player_id}/{game_id}")
        seen.add((player_id, game_id))
        if row["goals"] + row["assists"] != row["points"]:
            raise RuntimeError(f"Goals + assists do not match NHL points for {player_id}/{game_id}")
        points[player_id] += row["points"]
        actual_games.add(game_id)

    # All games must be represented by a roster skater before a day is accepted.
    # Otherwise cross-check their box scores, rather than quietly accepting a
    # possibly incomplete NHL stats response. There can be games with no drafted
    # players, so these are logged for review, not treated as automatic failures.
    uncovered_games = sorted(expected_games - actual_games)
    before = pool["history"][-1]
    daily = {}
    new_row = {"date": date.isoformat()}
    for contestant in pool["contestants"]:
        name = contestant["name"]
        if contestant["actualPoints"] != before[name]:
            raise RuntimeError(f"Latest history and contestant total differ for {name}")
        gained = sum(points[p["playerId"]] for p in contestant["players"])
        contestant["actualPoints"] += gained
        daily[name] = gained
        new_row[name] = contestant["actualPoints"]
        for player in contestant["players"]:
            player["nhlPoints"] += points[player["playerId"]]
            # PDF totals refer to the original Nov. 14 validation snapshot.
            player["difference"] = player["nhlPoints"] - player["pdfPoints"]
        if sum(p["nhlPoints"] for p in contestant["players"]) != contestant["actualPoints"]:
            raise RuntimeError(f"Player sum and contestant total differ for {name}")
    pool["days"] += 1
    pool["end"] = date.isoformat()
    new_row["Median Pace"] = round(pool["days"] * pool["benchmarkPointsPerDay"], 8)
    pool["history"].append(new_row)
    pool["medianPoints"] = statistics.median(c["actualPoints"] for c in pool["contestants"])
    pool["observedMedianPointsPerDay"] = pool["medianPoints"] / pool["days"]
    pool.setdefault("validatedSnapshotDate", "2026-11-14")
    pool.setdefault("updates", []).append({
        "date": date.isoformat(), "scheduledGameCount": len(expected_games),
        "gamesWithoutRosterPlayer": uncovered_games,
        "dailyContestantPoints": daily,
    })
    return daily, {"games": len(expected_games), "statsRows": len(rows), "uncoveredGames": uncovered_games}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--through", help="Last completed calendar date (YYYY-MM-DD); default yesterday Toronto")
    args = parser.parse_args()
    through = (dt.date.fromisoformat(args.through) if args.through else
               dt.datetime.now(ZoneInfo("America/Toronto")).date() - dt.timedelta(days=1))
    if through > REGULAR_SEASON_END:
        through = REGULAR_SEASON_END
    pool = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    date = dt.date.fromisoformat(pool["end"]) + dt.timedelta(days=1)
    if through < date:
        print(f"Already current through {pool['end']}; nothing to append")
        return
    while date <= through:
        daily, details = append_day(pool, date)
        # Each day is committed independently, so a later incomplete day
        # cannot corrupt the last successfully published date.
        DATA_PATH.write_text(json.dumps(pool, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        with (ROOT / "historical_standings.csv").open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=["date", "Median Pace"] + [c["name"] for c in pool["contestants"]])
            writer.writeheader()
            writer.writerows(pool["history"])
        print(f"Appended {date}: {details['games']} final games, {details['statsRows']} drafted-player game lines")
        print("Daily pool points:", ", ".join(f"{c['name']} +{daily[c['name']]}" for c in pool["contestants"]))
        if details["uncoveredGames"]:
            print("Note: games with no drafted skater line:", details["uncoveredGames"])
        date += dt.timedelta(days=1)


if __name__ == "__main__":
    main()
