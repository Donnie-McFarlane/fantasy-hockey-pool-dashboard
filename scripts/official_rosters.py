"""Project an official roster version from the validated all-league scoring ledger."""
from collections import defaultdict
from copy import deepcopy
from datetime import date, timedelta
from statistics import median

DAY = timedelta(days=1)


def roster_players(contestant):
    """All entitlement periods, including players dropped partway through the season."""
    return [*contestant["players"], *contestant.get("historicalPlayers", ())]


def in_roster(player, game_date):
    return (not player.get("ownedFrom") or game_date >= player["ownedFrom"]) and (
        not player.get("ownedUntil") or game_date < player["ownedUntil"])


def current_players(contestant, as_of):
    return [p for p in roster_players(contestant) if in_roster(p, as_of)]


def sum_lines(days):
    points = defaultdict(int)
    for day in days:
        for line in day["players"]:
            points[line["owner"], line["playerId"]] += line["points"]
    return points


def available_players(scoring, ids):
    """Verified appearances for availability audit, across all NHL teams."""
    logs = {pid: [] for pid in ids}
    for day in scoring["days"]:
        for game_id, lines in day["games"]:
            for pid, team, goals, assists, played in lines:
                if played and pid in logs:
                    logs[pid].append({"gameDate": day["date"], "gameId": game_id, "teamAbbrev": team,
                                      "goals": goals, "assists": assists, "points": goals+assists})
    return logs


def project(pool, rosters, scoring, computed=None):
    """Rebuild every point-bearing projection at a single completed cutoff."""
    if len(rosters["amendments"]) > 1:
        raise ValueError("Only one official substitution event can be active")
    effective = rosters["amendments"][0]["effectiveDate"] if rosters["amendments"] else None
    if computed is None:
        from scoring_foundation import run_engine
        computed = run_engine(scoring, rosters)
    days = computed["days"]
    cutoff = date.fromisoformat(scoring["through"])
    week_start = str(cutoff - 6*DAY)
    week = sum_lines(day for day in days if day["date"] >= week_start)
    night = sum_lines(days[-1:])
    version = deepcopy(pool)
    old_board = pool["playerBoard"]
    previous = {row["id"]: row for row in old_board["rows"] if row.get("current", True)}
    prior_profiles = {row["id"]: row for row in old_board["rows"]}
    prior_profiles.update(previous)
    originals = pool.get("originalRosterPlayers")
    if originals is None:
        originals = [{str(p["playerId"]): deepcopy(p) for p in contestant["players"]}
                     for contestant in pool["contestants"]]
    version["originalRosterPlayers"] = originals
    original_profiles = {pid: p for members in originals for pid, p in members.items()}
    names = {original["id"]: c["name"] for original, c in zip(rosters["originalDraft"], pool["contestants"], strict=True)}
    version["history"] = [{"date": day["date"], **{names[ident]: value for ident, value in day["cumulative"].items()},
                           "Median Pace": day["benchmark"]} for day in days]
    games_by_date = {day["date"]: day["games"] for day in scoring["days"]}
    version["updates"] = [
        {"date": day["date"], "scheduledGameCount": len(games_by_date[day["date"]]),
         "gamesWithoutRosterPlayer": sorted({gid for gid, _ in games_by_date[day["date"]]}
                                           - {line["gameId"] for line in day["players"]}),
         "dailyContestantPoints": {names[ident]: value for ident, value in day["daily"].items()}}
        for day in days
    ]
    version["end"] = str(cutoff)
    version["days"] = len(days)
    version["medianPoints"] = median(days[-1]["cumulative"].values())
    version["observedMedianPointsPerDay"] = version["medianPoints"] / len(days)
    version["rosterState"] = rosters
    version["leagueScoring"] = scoring

    board_rows = []
    for index, (contestant, current, original) in enumerate(zip(
            version["contestants"], computed["officialRosters"], rosters["originalDraft"], strict=True)):
        ident = current["id"]
        current_slots = {slot["playerId"]: slot for slot in current["slots"]}
        original_slots = {slot["playerId"]: slot for slot in original["slots"]}
        totals = computed["playerTotals"][ident]
        contestant["actualPoints"] = days[-1]["cumulative"][ident]
        active, historical = [], []
        # Even a dropped player without an appearance remains in draft provenance
        # and in historical views when the effective date is after opening day.
        for pid, slot in [*current_slots.items(), *((key, value) for key, value in original_slots.items() if key not in current_slots)]:
            current_player = pid in current_slots
            key = str(pid)
            if key not in totals:
                continue
            total = totals[key]
            known = original_profiles.get(key, {})
            profile = scoring["catalogue"].get(key, {})
            prior = prior_profiles.get(pid, {})
            name = known.get("name") or profile.get("name") or f"NHL #{pid}"
            team = prior.get("team") or profile.get("lastBoxscoreTeam") or known.get("team", "")
            number = slot["draftRound"]
            entrant = current_player and pid not in original_slots
            player = {**originals[index].get(key, {}),
                      "playerId": pid, "name": name, "nhlName": profile.get("name") or name,
                      "contestant": contestant["name"], "team": team, "draftRound": number, "slot": slot["slot"],
                      "nhlPoints": total["points"], "goals": total["goals"], "assists": total["assists"],
                      "games": total["games"], "ownedFrom": effective if entrant else scoring["start"],
                      "ownedUntil": None if current_player else effective}
            (active if current_player else historical).append(player)
            board_rows.append({
                **prior, "id": pid, "name": name, "owner": contestant["name"], "team": team,
                "pos": prior.get("pos") or profile.get("position") or "—", "slot": slot["slot"],
                "round": number, "total": total["points"], "night": night.get((ident, pid)),
                "playedLastNight": (ident, pid) in night, "week": week.get((ident, pid)),
                "current": current_player, "goals": total["goals"], "assists": total["assists"], "games": total["games"],
                "pointsPerGame": total["points"]/total["games"] if total["games"] else None,
            })
        contestant["players"] = active
        contestant["historicalPlayers"] = historical
    version["playerBoard"] = {**old_board, "end": str(cutoff), "start": week_start, "rows": board_rows}
    verify_projection(version, computed)
    return version


def verify_projection(pool, computed):
    days = computed["days"]
    if len(days) != pool["days"] or days[-1]["date"] != pool["end"]:
        raise ValueError("Official scoring coverage differs from the checkpoint")
    roster_map = {entry["id"]: entry["slots"] for entry in computed["officialRosters"]}
    board = pool["playerBoard"]
    week = sum_lines(day for day in days if day["date"] >= board["start"])
    night = sum_lines(days[-1:])
    rows = {(r["owner"], r["id"]): r for r in board["rows"]}
    expected_rows = set()
    for index, contestant in enumerate(pool["contestants"], 1):
        name = contestant["name"]
        ident = f"pool-{index:02}"
        expected = computed["playerTotals"][ident]
        if [p["playerId"] for p in contestant["players"]] != [r["playerId"] for r in roster_map[ident]]:
            raise ValueError("Official active roster does not match the scored version")
        for saved, day in zip(pool["history"], days, strict=True):
            if saved["date"] != day["date"] or saved[name] != day["cumulative"][ident] or saved["Median Pace"] != day["benchmark"]:
                raise ValueError("Official history disagrees with verified games")
        players = roster_players(contestant)
        if {str(p["playerId"]) for p in players} != set(expected):
            raise ValueError("Official historical roster coverage differs")
        if sum(p["nhlPoints"] for p in players) != contestant["actualPoints"] or contestant["actualPoints"] != days[-1]["cumulative"][ident]:
            raise ValueError("Official player totals do not reconcile")
        for p in players:
            pid = p["playerId"]
            row = rows[name, pid]
            expected_rows.add((name, pid))
            if row["total"] != p["nhlPoints"] or row["total"] != expected[str(pid)]["points"] or (
                row["night"], row["week"], row["playedLastNight"]
            ) != (night.get((ident, pid)), week.get((ident, pid)), (ident, pid) in night):
                raise ValueError("Official player board does not reconcile")
    if expected_rows != set(rows) or len(rows) != len(board["rows"]) or board["end"] != pool["end"]:
        raise ValueError("Official player board coverage differs")
